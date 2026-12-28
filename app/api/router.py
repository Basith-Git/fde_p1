import asyncio
import json
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from opentelemetry import trace
from pydantic import BaseModel, Field

from app.api.auth import create_stream_token, verify_api_key, verify_stream_token
from app.api.dependencies import get_policy_repository, get_queue_client
from app.api.limiter import (
    RATE_LIMIT_INGEST,
    RATE_LIMIT_LIST,
    RATE_LIMIT_OVERRIDE,
    RATE_LIMIT_STREAM,
    limiter,
)
from app.core.models import ClaimRequest
from app.core.telemetry import CLAIMS_INGESTED_TOTAL, get_logger

logger = get_logger(__name__)
tracer = trace.get_tracer(__name__)

# Mounted with prefix="/api/v1" in app/api/main.py -> /api/v1/claims/*
router = APIRouter(prefix="/claims", tags=["claims"])

VALID_DECISIONS = {"APPROVE", "DENY", "HUMAN_REVIEW"}


class OverrideRequest(BaseModel):
    decision: Literal["APPROVE", "DENY", "HUMAN_REVIEW"]
    justification: str = Field(..., min_length=1, max_length=2000)


@router.post("/stream-token")
@limiter.limit(RATE_LIMIT_STREAM)
async def issue_stream_token(
    request: Request,
    _: str = Depends(verify_api_key),
) -> dict[str, Any]:
    token, expires_at = create_stream_token()
    return {"token": token, "expires_at": expires_at}


@router.post("/ingest", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(RATE_LIMIT_INGEST)
async def ingest_claim(
    request: Request,
    claim: ClaimRequest,
    response: Response,
    _: str = Depends(verify_api_key),
    queue_client: Any = Depends(get_queue_client),
) -> dict[str, str]:
    with tracer.start_as_current_span("fnol.ingest_claim") as span:
        claim_id = (claim.claim_id or "").strip() or f"CLM-{uuid4().hex[:8].upper()}"
        claim_to_publish = claim.model_copy(update={"claim_id": claim_id})

        span.set_attribute("claim.id", claim_id)
        span.set_attribute("tenant.id", claim_to_publish.tenant_id)
        span.set_attribute("policy.id", claim_to_publish.policy_id)

        try:
            published = await queue_client.publish_claim(claim_to_publish)
        except Exception as exc:
            logger.error("claim_enqueue_failed", claim_id=claim_id, error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to enqueue claim for triage processing.",
            ) from exc

        if published is False:
            logger.error("claim_enqueue_returned_false", claim_id=claim_id)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Queue rejected claim payload.",
            )

        CLAIMS_INGESTED_TOTAL.inc()
        response.headers["X-Claim-ID"] = claim_id

        logger.info(
            "claim_ingested",
            claim_id=claim_id,
            tenant_id=claim_to_publish.tenant_id,
            policy_id=claim_to_publish.policy_id,
        )
        return {"status": "accepted", "claim_id": claim_id}


@router.get("")
@limiter.limit(RATE_LIMIT_LIST)
async def list_claims(
    request: Request,
    response: Response,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: str | None = Query(None, alias="status"),
    _: str = Depends(verify_api_key),
    repo: Any = Depends(get_policy_repository),
) -> list[dict[str, Any]]:
    normalized_status: str | None = None
    if status_filter:
        upper = status_filter.strip().upper()
        if upper != "ALL":
            if upper not in VALID_DECISIONS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Invalid status filter '{status_filter}'. "
                        "Use ALL, APPROVE, DENY, or HUMAN_REVIEW."
                    ),
                )
            normalized_status = upper

    rows, total = await repo.get_all_triage_logs(
        limit=limit,
        offset=offset,
        status=normalized_status,
    )
    response.headers["X-Total-Count"] = str(total)
    return rows


@router.get("/stream")
@limiter.limit(RATE_LIMIT_STREAM)
async def stream_claims(
    request: Request,
    _: str = Depends(verify_stream_token),
    repo: Any = Depends(get_policy_repository),
) -> StreamingResponse:
    async def event_generator():
        seen_ids: set[str] = set()
        yield ": connected\n\n"

        try:
            initial_rows, _ = await repo.get_all_triage_logs(limit=50, offset=0)
            for row in initial_rows:
                row_key = str(row.get("id") or row.get("claim_id") or "")
                if row_key:
                    seen_ids.add(row_key)
        except Exception as exc:
            logger.warning("sse_initial_seed_failed", error=str(exc))

        idle_cycles = 0
        while True:
            if await request.is_disconnected():
                break

            try:
                latest_rows, _ = await repo.get_all_triage_logs(limit=50, offset=0)
                new_rows: list[dict[str, Any]] = []
                for row in latest_rows:
                    row_key = str(row.get("id") or row.get("claim_id") or "")
                    if row_key and row_key not in seen_ids:
                        seen_ids.add(row_key)
                        new_rows.append(row)

                if new_rows:
                    for row in reversed(new_rows):
                        yield f"data: {json.dumps(row, default=str)}\n\n"
                    idle_cycles = 0
                else:
                    idle_cycles += 1
                    if idle_cycles >= 6:
                        yield ": keepalive\n\n"
                        idle_cycles = 0
            except Exception as exc:
                logger.warning("sse_poll_failed", error=str(exc))
                yield ": retry\n\n"

            await asyncio.sleep(2.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.patch("/{claim_id}/override")
@limiter.limit(RATE_LIMIT_OVERRIDE)
async def override_claim_decision(
    request: Request,
    claim_id: str,
    payload: OverrideRequest,
    _: str = Depends(verify_api_key),
    repo: Any = Depends(get_policy_repository),
) -> dict[str, Any]:
    justification = payload.justification.strip()
    if not justification:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Justification note cannot be empty.",
        )

    updated = await repo.override_triage_decision(
        claim_id=claim_id,
        decision=payload.decision,
        justification=justification,
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Claim '{claim_id}' not found.",
        )

    logger.info("claim_overridden", claim_id=claim_id, decision=payload.decision)
    return updated
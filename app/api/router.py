# app/api/router.py
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.telemetry import CLAIMS_INGESTED_TOTAL, get_logger
from app.auth import verify_api_key
from app.core.models import ClaimRequest, OverrideRequest
from app.core.ports.queue_client import AbstractQueueClient
from app.api.dependencies import get_queue_client
from app.api.dependencies import get_queue_client, get_policy_repository
import asyncio
import json
from fastapi.responses import StreamingResponse
logger = get_logger("fnol.router")

router = APIRouter(prefix="/api/v1/claims", tags=["FNOL Claims"])

@router.get("")
async def list_claims(repo=Depends(get_policy_repository)):
    return await repo.get_all_triage_logs()

@router.patch("/{claim_id}/override")
async def override_claim(claim_id: str, payload: OverrideRequest, repo=Depends(get_policy_repository)):
    return await repo.override_triage_decision(claim_id, payload.decision, payload.justification)

@router.get("/stream")
async def stream_claims(repo=Depends(get_policy_repository)):
    """Server-Sent Events (SSE) endpoint pushing newly processed triage logs."""
    async def event_generator():
        seen_ids = set()
        # Seed initial IDs so stream only emits new arrivals
        initial = await repo.get_all_triage_logs()
        for row in initial:
            seen_ids.add(row["id"])

        while True:
            rows = await repo.get_all_triage_logs()
            for row in reversed(rows):
                if row["id"] not in seen_ids:
                    seen_ids.add(row["id"])
                    yield f"data: {json.dumps(row)}\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@router.post("/ingest", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(verify_api_key)])
async def ingest_claim(
    claim: ClaimRequest,
    queue_client: AbstractQueueClient = Depends(get_queue_client)
):
    """
    Ingests a new FNOL claim payload and publishes it to the SQS queue 
    for asynchronous agent processing.
    """
    success = await queue_client.publish_claim(claim)

    # Record Prometheus metric & structured JSON log (claim_id is attached automatically)
    CLAIMS_INGESTED_TOTAL.inc()
    logger.info(
        "claim_accepted_for_triage",
        policy_id=claim.policy_id,
        claim_amount=claim.claim_amount,
    )
    
    if not success:
        # If SQS is down, fail fast and notify the client
        raise HTTPException(status_code=500, detail="Failed to enqueue claim.")
        
    return {
        "status": "accepted", 
        "claim_id": claim.claim_id,
        "message": "Claim successfully queued for background triage."
    }
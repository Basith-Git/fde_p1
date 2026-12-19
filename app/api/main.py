import uuid  # ensure this is imported at the top of main.py
from app.core.telemetry import CLAIMS_INGESTED_TOTAL, get_logger
logger = get_logger("fnol.routes")
import json
import time
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

from app.api.router import router
from app.core.telemetry import (
    HTTP_REQUEST_DURATION,
    bind_claim_id,
    clear_claim_id,
    configure_logging,
    configure_tracing,
    get_logger,
)

# 1. Initialize JSON logging & OpenTelemetry tracing at startup
configure_logging(service_name="fnol-api")
configure_tracing(service_name="fnol-api")
logger = get_logger("fnol.api")

app = FastAPI(title="FNOL Claims Triage API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Claim-ID"],
)


# 2. Middleware to bind claim_id & record HTTP metrics for Grafana
@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    clear_claim_id()
    start = time.perf_counter()

    # Check X-Claim-ID header first; otherwise read claim_id from JSON body
    claim_id = request.headers.get("X-Claim-ID")
    if not claim_id and request.method in ("POST", "PATCH"):
        body_bytes = await request.body()
        if body_bytes:
            try:
                payload = json.loads(body_bytes)
                if isinstance(payload, dict):
                    claim_id = payload.get("claim_id")
            except json.JSONDecodeError:
                pass

    if not claim_id and request.url.path != "/metrics":
        claim_id = f"REQ-{uuid.uuid4().hex[:12]}"

    if claim_id:
        bind_claim_id(claim_id)

    response = await call_next(request)
    if claim_id:
        response.headers["X-Claim-ID"] = claim_id

    duration = time.perf_counter() - start
    if request.url.path != "/metrics":
        HTTP_REQUEST_DURATION.labels(
            method=request.method,
            path=request.url.path,
            status=response.status_code,
        ).observe(duration)

        logger.info(
            "http_request_completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round(duration * 1000, 2),
        )

    return response


# 3. Prometheus metrics scrape endpoint
@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# app.include_router(router, prefix="/api/v1")
# Before:
# app.include_router(router, prefix="/api/v1")

# After:
app.include_router(router)

# 4. Auto-instrument FastAPI routes with OpenTelemetry spans
FastAPIInstrumentor.instrument_app(app)
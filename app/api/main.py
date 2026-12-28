import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.auth import get_configured_api_key
from app.api.limiter import limiter
from app.api.router import router
from app.core.telemetry import (
    HTTP_REQUEST_DURATION,
    bind_claim_id,
    clear_claim_id,
    configure_logging,
    configure_tracing,
    get_logger,
)

configure_logging("fnol-api")
configure_tracing("fnol-api")
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if os.getenv("APP_ENV", "").lower() != "test":
        get_configured_api_key()
        logger.info("auth_config_verified")
    yield


app = FastAPI(title="FNOL Claims Triage API", version="1.0.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    start = time.perf_counter()
    incoming_claim_id = request.headers.get("X-Claim-ID")
    if incoming_claim_id:
        bind_claim_id(incoming_claim_id)

    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response_claim_id = response.headers.get("X-Claim-ID")
        if response_claim_id:
            bind_claim_id(response_claim_id)
        return response
    finally:
        duration = time.perf_counter() - start
        HTTP_REQUEST_DURATION.labels(
            method=request.method,
            path=request.url.path,
            status=status_code,
        ).observe(duration)
        clear_claim_id()


# Registered AFTER http middleware so CORS wraps 401/429/500 responses too
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Claim-ID", "X-Total-Count"],
)


@app.get("/health", tags=["System"])
async def health_check() -> dict[str, str]:
    return {"status": "healthy", "service": "fnol-api"}


@app.get("/metrics", tags=["System"])
async def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


app.include_router(router, prefix="/api/v1")

FastAPIInstrumentor.instrument_app(app)
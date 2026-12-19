import logging
import os
import sys
import structlog
from prometheus_client import Counter, Gauge, Histogram
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

# ---------------------------------------------------------------------------
# 1. PROMETHEUS METRICS
# ---------------------------------------------------------------------------
HTTP_REQUEST_DURATION = Histogram(
    "fnol_http_request_duration_seconds",
    "HTTP request latency in seconds (visualizes K6 load tests)",
    ["method", "path", "status"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0],
)

CLAIMS_INGESTED_TOTAL = Counter(
    "fnol_claims_ingested_total",
    "Total FNOL claims accepted by FastAPI",
)

CLAIMS_PROCESSED_TOTAL = Counter(
    "fnol_claims_processed_total",
    "Total FNOL claims triaged by background worker",
    ["decision"],
)

SQS_QUEUE_DEPTH = Gauge(
    "fnol_sqs_queue_depth",
    "Current number of messages waiting in Floci SQS queue",
)

RAG_RETRIEVAL_DURATION = Histogram(
    "fnol_rag_retrieval_duration_seconds",
    "Duration of Supabase pgvector + Ollama embedding retrieval",
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0],
)

LLM_GENERATION_DURATION = Histogram(
    "fnol_llm_generation_duration_seconds",
    "Duration of Gemini LLM claim evaluation",
    buckets=[0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0],
)

# ---------------------------------------------------------------------------
# 2. STRUCTURED JSON LOGGING (structlog)
# ---------------------------------------------------------------------------
def configure_logging(service_name: str) -> None:
    """Configures structlog to output single-line JSON with claim_id context."""
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=logging.INFO)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    structlog.contextvars.bind_contextvars(service=service_name)


def bind_claim_id(claim_id: str) -> None:
    """Attaches claim_id to every log emitted in the current async task."""
    structlog.contextvars.bind_contextvars(claim_id=claim_id)


def clear_claim_id() -> None:
    """Resets claim_id between requests/messages so IDs never bleed across tasks."""
    structlog.contextvars.unbind_contextvars("claim_id")


def get_logger(name: str = __name__):
    return structlog.get_logger(name)


# ---------------------------------------------------------------------------
# 3. OPENTELEMETRY DISTRIBUTED TRACING
# ---------------------------------------------------------------------------
def configure_tracing(service_name: str):
    """Configures OTel OTLP HTTP exporter pointing to Jaeger."""
    otlp_endpoint = os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318/v1/traces"
    )
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=otlp_endpoint)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return trace.get_tracer(service_name)
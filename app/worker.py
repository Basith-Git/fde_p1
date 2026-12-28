# app/worker.py
import asyncio
import json
from dotenv import load_dotenv

# Load environment variables before importing app modules
load_dotenv()

from prometheus_client import start_http_server
from app.core.models import ClaimRequest
from app.api.dependencies import (
    get_legacy_client,
    get_policy_repository,
    get_queue_client,
)
from app.core.agent import evaluate_claim_with_llm
from app.core.telemetry import (
    CLAIMS_PROCESSED_TOTAL,
    SQS_QUEUE_DEPTH,
    bind_claim_id,
    clear_claim_id,
    configure_logging,
    configure_tracing,
    get_logger,
)

# 1. Initialize JSON logging & OpenTelemetry tracer
configure_logging(service_name="fnol-worker")
tracer = configure_tracing(service_name="fnol-worker")
logger = get_logger("fnol.worker")


async def run_worker():
    # Start Prometheus metrics server on port 8001 for scraping
    start_http_server(8001)

    queue = get_queue_client()
    legacy = get_legacy_client()
    repo = get_policy_repository()

    logger.info(
        "worker_started",
        queue_url=getattr(queue, "queue_url", "unknown"),
        metrics_port=8001,
    )

    while True:
        clear_claim_id()

        # 2. Report current Floci SQS backlog depth to Prometheus/Grafana
        if hasattr(queue, "sqs") and hasattr(queue, "queue_url"):
            try:
                attrs = queue.sqs.get_queue_attributes(
                    QueueUrl=queue.queue_url,
                    AttributeNames=["ApproximateNumberOfMessages"],
                )
                depth = int(
                    attrs.get("Attributes", {}).get("ApproximateNumberOfMessages", 0)
                )
                SQS_QUEUE_DEPTH.set(depth)
            except Exception as e:
                logger.warning("sqs_depth_check_failed", error=str(e))

        messages = await queue.receive_messages(max_messages=1)

        for msg in messages:
            try:
                # Extract raw SQS dict fields (matches sqs_client.py)
                receipt_handle = msg["ReceiptHandle"]
                body = msg["Body"]
                msg_attrs = msg.get("MessageAttributes", {})

                # Bind claim_id early from SQS MessageAttributes so even parse errors carry it
                attr_claim_id = msg_attrs.get("claim_id", {}).get("StringValue")
                if attr_claim_id:
                    bind_claim_id(attr_claim_id)

                # 3. Parse incoming payload
                claim_data = json.loads(body)
                claim = ClaimRequest(**claim_data)

                correlated_id = attr_claim_id or claim.claim_id
                bind_claim_id(correlated_id)

                # 4. Parent trace span so RAG & LLM spans nest underneath in Jaeger
                with tracer.start_as_current_span("worker.process_claim") as span:
                    span.set_attribute("claim.id", correlated_id)
                    span.set_attribute("policy.id", claim.policy_id)
                    span.set_attribute("tenant.id", claim.tenant_id)
                    logger.info(
                        "processing_claim_started",
                        policy_id=claim.policy_id,
                        tenant_id=claim.tenant_id,
                    )

                    # 4b. Idempotency check before calling WireMock, RAG, or Gemini
                    if await repo.has_triage_decision(claim.claim_id):
                        span.set_attribute("claim.duplicate_skipped", True)
                        logger.info("duplicate_claim_skipped", claim_id=claim.claim_id)
                        await queue.delete_message(receipt_handle)
                        continue

                    # 5. Call Legacy API (WireMock)
                    is_verified = await legacy.verify_identity(
                        claim.tenant_id, claim.policy_id
                    )
                    span.set_attribute("identity.verified", bool(is_verified))
                    if not is_verified:
                        logger.warning(
                            "identity_verification_failed",
                            policy_id=claim.policy_id,
                            tenant_id=claim.tenant_id,
                        )
                        continue

                    # 6. Retrieve context from DB using RAG (child span: rag.get_policy_context)
                    policy_context = await repo.get_policy_context(
                        policy_id=claim.policy_id,
                        tenant_id=claim.tenant_id,
                        incident_description=claim.incident_description,
                    )

                    # 7. Agentic Evaluation (child span: llm.triage_generation)
                    decision = await evaluate_claim_with_llm(claim, policy_context)
                    span.set_attribute("claim.decision", decision.decision)
                    span.set_attribute("claim.confidence", decision.confidence_score)

                    # 8. Persist the decision to Supabase (do not ACK on DB write failure)
                    saved = await repo.save_triage_decision(decision, claim.policy_id)
                    if not saved:
                        span.set_attribute("db.saved", False)
                        logger.error(
                            "claim_persistence_failed_leaving_in_queue",
                            claim_id=claim.claim_id,
                        )
                        continue

                    span.set_attribute("db.saved", True)

                    # 9. Acknowledge and remove from queue
                    await queue.delete_message(receipt_handle)
                    CLAIMS_PROCESSED_TOTAL.labels(decision=decision.decision).inc()
                    logger.info(
                        "processing_claim_completed",
                        decision=decision.decision,
                        confidence=decision.confidence_score,
                        primary_reason=decision.primary_reason,
                    )

            except Exception as e:
                logger.error(
                    "claim_processing_failed",
                    error=str(e),
                    exc_info=True,
                )
            finally:
                clear_claim_id()

        await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(run_worker())
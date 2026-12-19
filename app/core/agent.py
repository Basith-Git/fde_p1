# app/core/agent.py
# Update these two imports at the top of app/core/agent.py
from openai import AsyncOpenAI, AuthenticationError
from tenacity import (
    retry,
    retry_if_not_exception_type,
    stop_after_attempt,
    wait_exponential,
)
import os
import time
from dotenv import load_dotenv
from openai import AsyncOpenAI
from opentelemetry import trace
from tenacity import retry, stop_after_attempt, wait_exponential
from app.core.models import ClaimRequest, PolicyContext, TriageDecision
from app.core.telemetry import LLM_GENERATION_DURATION, get_logger

load_dotenv()

tracer = trace.get_tracer("fnol.agent")
logger = get_logger("fnol.agent")

llm_base_url = os.getenv(
    "LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/"
)
llm_api_key = os.getenv("GEMINI_API_KEY", "")

client = AsyncOpenAI(
    base_url=llm_base_url,
    api_key=llm_api_key or "missing-gemini-api-key",
)


# Update the @retry decorator above evaluate_claim_with_llm
@retry(
    retry=retry_if_not_exception_type(AuthenticationError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
)
async def evaluate_claim_with_llm(
    claim: ClaimRequest, policy: PolicyContext
) -> TriageDecision:
    """Invokes Gemini to triage the claim and records exact LLM span duration."""
    if not llm_api_key:
        raise ValueError("GEMINI_API_KEY must be set in .env")

    system_prompt = """
    You are an autonomous FNOL claims adjuster. 
    Compare the incident description and amount against the policy limits and clauses.
    - If amount exceeds limits or incident is unrelated to clauses, decision is DENY.
    - If fully covered and under limits, decision is APPROVE.
    - If ambiguous, decision is HUMAN_REVIEW.
    
    You MUST respond in valid JSON matching this exact schema:
    {
      "claim_id": "string",
      "decision": "APPROVE" or "DENY" or "HUMAN_REVIEW",
      "confidence_score": float between 0.0 and 1.0,
      "primary_reason": "string",
      "policy_clauses_cited": ["string"]
    }
    """

    user_prompt = f"""
    Claim Data:
    ID: {claim.claim_id}
    Amount: ${claim.claim_amount}
    Description: {claim.incident_description}
    
    Policy Data (ID: {policy.policy_id}):
    Limit: ${policy.coverage_limit}
    Clauses: {', '.join(policy.active_clauses)}
    """

    with tracer.start_as_current_span("llm.triage_generation") as span:
        span.set_attribute("claim.id", claim.claim_id)
        span.set_attribute("llm.model", "gemini-3.5-flash-lite")
        start = time.perf_counter()
        decision_value = "ERROR"

        try:
            completion = await client.chat.completions.create(
                model="gemini-3.5-flash-lite",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.0,
            )

            raw_json = completion.choices[0].message.content
            decision = TriageDecision.model_validate_json(raw_json)
            decision_value = decision.decision
            return decision
        finally:
            elapsed = time.perf_counter() - start
            LLM_GENERATION_DURATION.observe(elapsed)
            span.set_attribute("llm.decision", decision_value)
            span.set_attribute("llm.duration_ms", round(elapsed * 1000, 2))
            logger.info(
                "llm_generation_completed",
                decision=decision_value,
                duration_ms=round(elapsed * 1000, 2),
            )
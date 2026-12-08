# app/core/agent.py
import os
import json
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential
from app.core.models import ClaimRequest, PolicyContext, TriageDecision

# Reads Docker's http://host.docker.internal:11434 if set; otherwise uses http://localhost:11434
# ollama_base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434") actual ollama
ollama_base = os.getenv("OLLAMA_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")

#environment variable for the API key
llm_base_url = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
llm_api_key = os.getenv("GEMINI_API_KEY", "")

# Point the OpenAI SDK to your local Ollama instance
client = AsyncOpenAI(
    #base_url=ollama_base,
    #api_key="AQ.Ab8RN6Ky2kiz7byjRO80rXDnzPK3mAgmlvi6kqEvdUUQuxx8Fg"  # API key is required by the SDK but ignored by Ollama
    base_url=llm_base_url,
    api_key=llm_api_key,
)

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
async def evaluate_claim_with_llm(claim: ClaimRequest, policy: PolicyContext) -> TriageDecision:
    """Invokes the local LLM to triage the claim based on policy constraints."""
    
    # We must explicitly instruct the open-source model on the JSON structure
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

    # Use standard chat completions with JSON mode enabled
    completion = await client.chat.completions.create(
        model="gemini-3.5-flash-lite",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        response_format={"type": "json_object"},
        temperature=0.0
    )
    
    # Parse the raw JSON string into our Pydantic model
    raw_json = completion.choices[0].message.content
    return TriageDecision.model_validate_json(raw_json)

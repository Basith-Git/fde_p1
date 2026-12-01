# app/worker.py
import asyncio
import json
import os
from dotenv import load_dotenv

# Load the environment variables before importing dependencies
load_dotenv()

from app.core.models import ClaimRequest
from app.api.dependencies import get_queue_client, get_legacy_client, get_policy_repository
from app.core.agent import evaluate_claim_with_llm

async def run_worker():
    print("Starting FNOL Background Worker... Polling Floci SQS.")
    
    # These will now successfully find the credentials in the environment
    queue = get_queue_client()
    legacy = get_legacy_client()
    repo = get_policy_repository()

    while True:
        messages = await queue.receive_messages(max_messages=1)
        
        for receipt_handle, body in messages:
            try:
                # 1. Parse incoming payload
                claim_data = json.loads(body)
                claim = ClaimRequest(**claim_data)
                print(f"\nProcessing Claim: {claim.claim_id}")

                # 2. Call Legacy API (WireMock)
                is_verified = await legacy.verify_identity(claim.tenant_id, claim.policy_id)
                if not is_verified:
                    print(f"[{claim.claim_id}] Identity verification failed! Flagging for review.")
                    continue

                # 3. Retrieve context from DB using RAG
                policy_context = await repo.get_policy_context(
                    policy_id=claim.policy_id, 
                    tenant_id=claim.tenant_id,
                    incident_description=claim.incident_description
                )

                # 4. Agentic Evaluation
                decision = await evaluate_claim_with_llm(claim, policy_context)
                
                print(f"[{decision.claim_id}] Decision: {decision.decision}")
                print(f"Reason: {decision.primary_reason}")
                print(f"Confidence: {decision.confidence_score}")

                # 5. Persist the decision to the database
                await repo.save_triage_decision(decision, claim.policy_id)
                print(f"[{decision.claim_id}] Saved to Supabase successfully.")
                
                # 6. Acknowledge and remove from queue
                await queue.delete_message(receipt_handle)
                
            except Exception as e:
                print(f"Error processing message: {e}")
                
        await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(run_worker())
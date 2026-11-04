# app/data/supabase_repo.py
import os
import httpx
from supabase import create_client, Client
from app.core.models import PolicyContext, TriageDecision
from app.core.ports.policy_repository import AbstractPolicyRepository

class RealSupabaseRepository(AbstractPolicyRepository):
    """Concrete implementation for Supabase using pgvector for RAG."""
    
    def __init__(self):
        url: str = os.getenv("SUPABASE_URL")
        key: str = os.getenv("SUPABASE_KEY")
        if not url or not key:
            raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in .env")
        self.supabase: Client = create_client(url, key)
        self.ollama_url = "http://localhost:11434/api/embeddings"

    async def _get_embedding(self, text: str) -> list[float]:
        """Calls local Ollama to generate a 768-dimensional vector."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                self.ollama_url,
                json={"model": "nomic-embed-text", "prompt": text}
            )
            return response.json().get("embedding", [])

    async def get_policy_context(self, policy_id: str, tenant_id: str, incident_description: str = "") -> PolicyContext:
        """Retrieves policy limits and does a vector search against clauses."""
        
        # 1. Generate embedding for the incoming claim description
        query_embedding = await self._get_embedding(incident_description)

        # 2. Call the pgvector RPC function via Supabase
        # Fallback to a zero-vector if Ollama fails to prevent crashes
        safe_embedding = query_embedding if query_embedding else [0.0] * 768
        
        response = self.supabase.rpc(
            "match_policies",
            {
                "query_embedding": safe_embedding,
                "match_threshold": 0.0, # Kept at 0 for testing
                "match_count": 1,
                "p_tenant_id": tenant_id,
                "p_policy_id": policy_id
            }
        ).execute()

        data = response.data
        if not data:
            # Fallback if no vector match is found
            return PolicyContext(
                policy_id=policy_id, 
                coverage_limit=0.0, 
                active_clauses=["POLICY_NOT_FOUND_OR_NO_MATCH"]
            )

        # 3. Return the exact context retrieved via RAG
        best_match = data[0]
        return PolicyContext(
            policy_id=best_match["policy_id"],
            coverage_limit=best_match["coverage_limit"],
            active_clauses=best_match["active_clauses"]
        )

    async def save_triage_decision(self, decision: TriageDecision) -> bool:
        """Writes the decision to Supabase, triggering a realtime broadcast."""
        data = {
            "claim_id": decision.claim_id,
            "decision": decision.decision,
            "primary_reason": decision.primary_reason,
            "confidence_score": decision.confidence_score
        }
        self.supabase.table("triage_logs").insert(data).execute()
        return True 
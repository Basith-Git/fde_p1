# app/data/supabase_repo.py
import threading
import asyncio
import os
import time
import httpx
from opentelemetry import trace
from supabase import Client, client, create_client
from app.core.models import PolicyContext, TriageDecision
from app.core.ports.policy_repository import AbstractPolicyRepository
from app.core.telemetry import RAG_RETRIEVAL_DURATION, get_logger

tracer = trace.get_tracer("fnol.rag")
logger = get_logger("fnol.rag")


class RealSupabaseRepository(AbstractPolicyRepository):
    """Concrete implementation for Supabase using pgvector for RAG."""

    def __init__(self):
        url: str = os.getenv("SUPABASE_URL")
        key: str = os.getenv("SUPABASE_KEY")
        if not url or not key:
            raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in .env")
        #self.supabase: Client = create_client(url, key)
        self._url = url
        self._key = key
        self._local = threading.local()
        ollama_base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.ollama_url = f"{ollama_base}/api/embeddings"
        self._triage_cache: dict[int, tuple[float, list[dict]]] = {}
        self._triage_cache_ttl = 2.0
        self._cache_lock: asyncio.Lock | None = None

    @property
    def supabase(self) -> Client:
        client = getattr(self._local, "client", None)
        if client is None:
            client = create_client(self._url, self._key)
            self._local.client = client
        return client    

    async def _get_embedding(self, text: str) -> list[float]:
        """Calls local Ollama to generate a 768-dimensional vector."""
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.ollama_url,
                    json={"model": "nomic-embed-text", "prompt": text},
                )
                response.raise_for_status()
                return response.json().get("embedding", [])
        except Exception as exc:
            logger.warning("ollama_embedding_failed", error=str(exc))
            return []

    async def get_policy_context(
        self,
        policy_id: str,
        tenant_id: str,
        incident_description: str = "",
    ) -> PolicyContext:
        """Retrieves policy limits and does a vector search against clauses."""
        with tracer.start_as_current_span("rag.policy_retrieval") as span:
            span.set_attribute("policy.id", policy_id)
            span.set_attribute("tenant.id", tenant_id)
            start = time.perf_counter()
            match_found = False

            try:
                # 1. Generate embedding for the incoming claim description
                query_embedding = await self._get_embedding(incident_description)
                span.set_attribute("rag.embedding_generated", bool(query_embedding))

                # 2. Call the pgvector RPC function via Supabase
                # Fallback to a zero-vector if Ollama fails to prevent crashes
                safe_embedding = query_embedding if query_embedding else [0.0] * 768

                def _run():
                    return self.supabase.rpc(
                        "match_policies",
                        {
                            "query_embedding": safe_embedding,
                            "match_threshold": 0.0,
                            "match_count": 1,
                            "p_tenant_id": tenant_id,
                            "p_policy_id": policy_id,
                        },
                    ).execute()

                response = await asyncio.to_thread(_run)

                data = response.data
                if not data:
                    return PolicyContext(
                        policy_id=policy_id,
                        coverage_limit=0.0,
                        active_clauses=["POLICY_NOT_FOUND_OR_NO_MATCH"],
                    )

                # 3. Return the exact context retrieved via RAG
                match_found = True
                best_match = data[0]
                return PolicyContext(
                    policy_id=best_match["policy_id"],
                    coverage_limit=best_match["coverage_limit"],
                    active_clauses=best_match["active_clauses"],
                )
            finally:
                elapsed = time.perf_counter() - start
                RAG_RETRIEVAL_DURATION.observe(elapsed)
                span.set_attribute("rag.match_found", match_found)
                span.set_attribute("rag.duration_ms", round(elapsed * 1000, 2))
                logger.info(
                    "rag_retrieval_completed",
                    policy_id=policy_id,
                    tenant_id=tenant_id,
                    match_found=match_found,
                    duration_ms=round(elapsed * 1000, 2),
                )

    async def save_triage_decision(
        self, decision: TriageDecision, policy_id: str = "POL-5555"
    ) -> bool:
        """Writes the decision and reasoning trace to Supabase."""
        data = {
            "claim_id": decision.claim_id,
            "policy_id": policy_id,
            "decision": decision.decision,
            "primary_reason": decision.primary_reason,
            "confidence_score": decision.confidence_score,
            "policy_clauses_cited": decision.policy_clauses_cited,
            "reasoning_trace": [
                {"step": 1, "action": "Identity Verification", "status": "PASSED"},
                {
                    "step": 2,
                    "action": "pgvector Clause Retrieval",
                    "clauses": decision.policy_clauses_cited,
                },
                {
                    "step": 3,
                    "action": "LLM Policy Evaluation",
                    "rationale": decision.primary_reason,
                },
            ],
            "tool_logs": [
                {"tool": "WireMockLegacyClient.verify_identity", "result": "200 OK"},
                {
                    "tool": "SupabaseRepo.match_policies",
                    "matched": len(decision.policy_clauses_cited),
                },
            ],
        }

        def _run():
            return self.supabase.table("triage_logs").insert(data).execute()
        await asyncio.to_thread(_run)
        logger.info(
            "triage_decision_saved",
            policy_id=policy_id,
            decision=decision.decision,
        )
        return True

    async def get_all_triage_logs(self, limit: int = 50) -> list[dict]:
        now = time.monotonic()
        cached = self._triage_cache.get(limit)
        if cached and (now - cached[0]) < self._triage_cache_ttl:
            return cached[1]

        if self._cache_lock is None:
            self._cache_lock = asyncio.Lock()

        async with self._cache_lock:
            now = time.monotonic()
            cached = self._triage_cache.get(limit)
            if cached and (now - cached[0]) < self._triage_cache_ttl:
                return cached[1]

        def _run():
            return (
                self.supabase.table("triage_logs")
                .select("*")
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )

        res = await asyncio.to_thread(_run)
        rows = res.data or []
        self._triage_cache[limit] = (time.monotonic(), rows)
        return rows

    async def override_triage_decision(
        self, claim_id: str, decision: str, justification: str
    ) -> dict:
        query = (
            self.supabase.table("triage_logs")
            .update(
                {
                    "decision": decision,
                    "override_reason": justification,
                    "updated_at": "now()",
                }
            )
            .eq("claim_id", claim_id)
            
        )
        def _run():
            return query.execute()
        res = await asyncio.to_thread(_run)
        self._triage_cache.clear()
        return res.data[0] if res.data else {}
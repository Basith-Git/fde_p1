import asyncio
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

import httpx
from opentelemetry import trace
from supabase import Client, create_client

from app.core.models import PolicyContext, TriageDecision
from app.core.ports.policy_repository import AbstractPolicyRepository
from app.core.telemetry import RAG_RETRIEVAL_DURATION, get_logger

logger = get_logger(__name__)
tracer = trace.get_tracer(__name__)


class RealSupabaseRepository(AbstractPolicyRepository):
    def __init__(self) -> None:
        self._url = os.getenv("SUPABASE_URL", "").strip()
        self._key = os.getenv("SUPABASE_KEY", "").strip()
        self._ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        self._embed_model = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
        self._local = threading.local()

        # 2-second TTL cache keyed by (limit, offset, status_key)
        self._triage_cache: dict[tuple[int, int, str], tuple[float, list[dict[str, Any]], int]] = {}
        self._triage_cache_ttl = 2.0
        self._cache_lock: asyncio.Lock | None = None

    def _get_client(self) -> Client:
        client: Client | None = getattr(self._local, "supabase", None)
        if client is None:
            if not self._url or not self._key:
                raise RuntimeError("SUPABASE_URL and SUPABASE_KEY environment variables must be set.")
            client = create_client(self._url, self._key)
            self._local.supabase = client
        return client

    async def _embed_text(self, text: str) -> list[float]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self._ollama_url}/api/embeddings",
                json={"model": self._embed_model, "prompt": text},
            )
            resp.raise_for_status()
            data = resp.json()
            return data["embedding"]

    async def get_policy_context(
        self,
        policy_id: str,
        tenant_id: str,
        incident_description: str = "",
    ) -> PolicyContext:
        start = time.perf_counter()
        with tracer.start_as_current_span("rag.get_policy_context") as span:
            span.set_attribute("policy.id", policy_id)
            span.set_attribute("tenant.id", tenant_id)

            active_clauses: list[str] = []
            coverage_limit: float = 0.0

            try:
                if incident_description.strip():
                    embedding = await self._embed_text(incident_description)

                    def _rpc_match():
                        return (
                            self._get_client()
                            .rpc(
                                "match_policies",
                                {
                                    "query_embedding": embedding,
                                    "match_threshold": 0.3,
                                    "match_count": 5,
                                    "p_tenant_id": tenant_id,
                                    "p_policy_id": policy_id,
                                },
                            )
                            .execute()
                        )

                    rpc_res = await asyncio.to_thread(_rpc_match)
                    for row in rpc_res.data or []:
                        clause_text = (
                            row.get("content")
                            or row.get("clause_text")
                            or row.get("text")
                        )
                        if clause_text:
                            active_clauses.append(str(clause_text))
                        if not coverage_limit and row.get("coverage_limit") is not None:
                            coverage_limit = float(row["coverage_limit"])

                # Fallback lookup in policies table if RPC returned no rows or coverage_limit
                if not active_clauses or coverage_limit == 0.0:
                    def _fetch_policy():
                        return (
                            self._get_client()
                            .table("policies")
                            .select("*")
                            .eq("policy_id", policy_id)
                            .eq("tenant_id", tenant_id)
                            .limit(5)
                            .execute()
                        )

                    policy_res = await asyncio.to_thread(_fetch_policy)
                    for row in policy_res.data or []:
                        if not coverage_limit and row.get("coverage_limit") is not None:
                            coverage_limit = float(row["coverage_limit"])
                        if not active_clauses:
                            clause_text = (
                                row.get("content")
                                or row.get("clause_text")
                                or row.get("active_clauses")
                            )
                            if isinstance(clause_text, list):
                                active_clauses.extend(str(c) for c in clause_text)
                            elif clause_text:
                                active_clauses.append(str(clause_text))
            except Exception as exc:
                logger.error(
                    "rag_policy_context_failed",
                    policy_id=policy_id,
                    tenant_id=tenant_id,
                    error=str(exc),
                )
                raise
            finally:
                RAG_RETRIEVAL_DURATION.observe(time.perf_counter() - start)

            return PolicyContext(
                policy_id=policy_id,
                coverage_limit=coverage_limit,
                active_clauses=active_clauses,
            )

    async def has_triage_decision(self, claim_id: str) -> bool:
        """Returns True if claim_id already exists in triage_logs (idempotency check)."""
        def _exists():
            return (
                self._get_client()
                .table("triage_logs")
                .select("claim_id")
                .eq("claim_id", claim_id)
                .limit(1)
                .execute()
            )

        res = await asyncio.to_thread(_exists)
        return bool(res.data)

    async def save_triage_decision(
        self,
        decision: TriageDecision,
        policy_id: str = "POL-5555",
    ) -> bool:
        raw_decision = getattr(decision.decision, "value", decision.decision)
        payload: dict[str, Any] = {
            "claim_id": decision.claim_id,
            "policy_id": getattr(decision, "policy_id", None) or policy_id,
            "decision": str(raw_decision),
            "primary_reason": decision.primary_reason,
            "confidence_score": float(decision.confidence_score),
            "policy_clauses_cited": decision.policy_clauses_cited or [],
            "reasoning_trace": getattr(decision, "reasoning_trace", None),
            "tool_logs": getattr(decision, "tool_logs", None),
        }

        try:
            def _upsert():
                return (
                    self._get_client()
                    .table("triage_logs")
                    .upsert(payload, on_conflict="claim_id", ignore_duplicates=True)
                    .execute()
                )

            res = await asyncio.to_thread(_upsert)
            if res.data:
                self._triage_cache.clear()
            else:
                logger.info(
                    "save_triage_decision_duplicate_ignored",
                    claim_id=decision.claim_id,
                )
            return True
        except Exception as exc:
            logger.error("save_triage_decision_failed", claim_id=decision.claim_id, error=str(exc))
            return False

    async def get_all_triage_logs(
        self,
        limit: int = 50,
        offset: int = 0,
        status: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        status_key = (status or "ALL").upper()
        cache_key = (limit, offset, status_key)
        now = time.monotonic()
        cached = self._triage_cache.get(cache_key)
        if cached and (now - cached[0]) < self._triage_cache_ttl:
            return cached[1], cached[2]

        if self._cache_lock is None:
            self._cache_lock = asyncio.Lock()

        async with self._cache_lock:
            now = time.monotonic()
            cached = self._triage_cache.get(cache_key)
            if cached and (now - cached[0]) < self._triage_cache_ttl:
                return cached[1], cached[2]

            def _query():
                query = self._get_client().table("triage_logs").select("*", count="exact")
                if status_key != "ALL":
                    query = query.eq("decision", status_key)
                return (
                    query.order("created_at", desc=True)
                    .order("claim_id", desc=True)
                    .range(offset, offset + limit - 1)
                    .execute()
                )

            res = await asyncio.to_thread(_query)
            rows = res.data or []
            total = res.count if res.count is not None else len(rows)
            self._triage_cache[cache_key] = (time.monotonic(), rows, total)
            return rows, total

    async def override_triage_decision(
        self,
        claim_id: str,
        decision: str,
        justification: str,
    ) -> dict[str, Any] | None:
        update_payload = {
            "decision": decision,
            "override_reason": justification,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

        def _update():
            return (
                self._get_client()
                .table("triage_logs")
                .update(update_payload)
                .eq("claim_id", claim_id)
                .execute()
            )

        res = await asyncio.to_thread(_update)
        self._triage_cache.clear()
        if not res.data:
            return None
        return res.data[0]
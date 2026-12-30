import os
from typing import Any
from unittest.mock import AsyncMock

# Set test environment BEFORE importing app modules (fail-closed auth + quiet tracing)
os.environ["APP_ENV"] = "test"
os.environ["API_KEY"] = "test-api-key-for-pytest"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_policy_repository, get_queue_client
from app.api.limiter import limiter
from app.api.main import app
from app.core.models import ClaimRequest, PolicyContext, TriageDecision


class FakeQueueClient:
    def __init__(self) -> None:
        self.published: list[ClaimRequest] = []
        self.should_succeed = True
        self.should_raise: Exception | None = None

    async def publish_claim(self, claim: ClaimRequest) -> bool:
        if self.should_raise is not None:
            raise self.should_raise
        if not self.should_succeed:
            return False
        self.published.append(claim)
        return True

    async def receive_messages(self, max_messages: int = 1) -> list[dict[str, Any]]:
        return []

    async def delete_message(self, receipt_handle: str) -> bool:
        return True


class FakePolicyRepository:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = [
            {
                "id": "uuid-1",
                "claim_id": "CLM-1001",
                "policy_id": "POL-5555",
                "decision": "APPROVE",
                "primary_reason": "Covered under WATER_DAMAGE_COVERED.",
                "confidence_score": 0.96,
                "policy_clauses_cited": ["WATER_DAMAGE_COVERED"],
                "reasoning_trace": None,
                "tool_logs": None,
                "override_reason": None,
                "created_at": "2026-12-28T01:00:00+00:00",
                "updated_at": None,
            },
            {
                "id": "uuid-2",
                "claim_id": "CLM-1002",
                "policy_id": "POL-5555",
                "decision": "HUMAN_REVIEW",
                "primary_reason": "Ambiguous structural loss.",
                "confidence_score": 0.61,
                "policy_clauses_cited": ["WIND_DAMAGE_COVERED"],
                "reasoning_trace": None,
                "tool_logs": None,
                "override_reason": None,
                "created_at": "2026-12-28T01:05:00+00:00",
                "updated_at": None,
            },
        ]

    async def get_policy_context(
        self,
        policy_id: str,
        tenant_id: str,
        incident_description: str = "",
    ) -> PolicyContext:
        return PolicyContext(
            policy_id=policy_id,
            coverage_limit=5000.0,
            active_clauses=["WATER_DAMAGE_COVERED", "FIRE_COVERED"],
        )

    async def has_triage_decision(self, claim_id: str) -> bool:
        return any(row["claim_id"] == claim_id for row in self.rows)

    async def save_triage_decision(
        self,
        decision: TriageDecision,
        policy_id: str = "POL-5555",
    ) -> bool:
        if await self.has_triage_decision(decision.claim_id):
            return True
        self.rows.insert(
            0,
            {
                "id": f"uuid-{len(self.rows) + 1}",
                "claim_id": decision.claim_id,
                "policy_id": policy_id,
                "decision": decision.decision,
                "primary_reason": decision.primary_reason,
                "confidence_score": decision.confidence_score,
                "policy_clauses_cited": decision.policy_clauses_cited,
                "reasoning_trace": None,
                "tool_logs": None,
                "override_reason": None,
                "created_at": "2026-12-28T02:00:00+00:00",
                "updated_at": None,
            },
        )
        return True

    async def get_all_triage_logs(
        self,
        limit: int = 50,
        offset: int = 0,
        status: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        filtered = (
            [r for r in self.rows if r["decision"] == status]
            if status
            else list(self.rows)
        )
        return filtered[offset : offset + limit], len(filtered)

    async def override_triage_decision(
        self,
        claim_id: str,
        decision: str,
        justification: str,
    ) -> dict[str, Any] | None:
        for row in self.rows:
            if row["claim_id"] == claim_id:
                row["decision"] = decision
                row["override_reason"] = justification
                row["updated_at"] = "2026-12-28T03:00:00+00:00"
                return dict(row)
        return None


@pytest.fixture
def api_headers() -> dict[str, str]:
    return {"X-API-Key": os.environ["API_KEY"]}


@pytest.fixture
def fake_queue() -> FakeQueueClient:
    return FakeQueueClient()


@pytest.fixture
def fake_repo() -> FakePolicyRepository:
    return FakePolicyRepository()


@pytest.fixture
def client(fake_queue: FakeQueueClient, fake_repo: FakePolicyRepository):
    # Disable rate limiter for functional API tests; dedicated test re-enables it
    prev_enabled = limiter.enabled
    limiter.enabled = False

    app.dependency_overrides[get_queue_client] = lambda: fake_queue
    app.dependency_overrides[get_policy_repository] = lambda: fake_repo

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled


@pytest.fixture
def sample_claim() -> ClaimRequest:
    return ClaimRequest(
        claim_id="CLM-TEST-001",
        tenant_id="TNT-100",
        policy_id="POL-5555",
        claim_amount=1500.0,
        incident_description="Kitchen pipe burst causing cabinet water damage.",
    )


@pytest.fixture
def sample_policy() -> PolicyContext:
    return PolicyContext(
        policy_id="POL-5555",
        coverage_limit=5000.0,
        active_clauses=["WATER_DAMAGE_COVERED", "FIRE_COVERED"],
    )


@pytest.fixture
def mock_legacy_client() -> AsyncMock:
    legacy = AsyncMock()
    legacy.verify_identity.return_value = True
    return legacy
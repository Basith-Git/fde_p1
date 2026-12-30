import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_policy_repository, get_queue_client
from app.api.limiter import limiter
from app.api.main import app


def test_health_is_public(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "healthy", "service": "fnol-api"}


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("GET", "/api/v1/claims?limit=10&offset=0", {}),
        ("GET", "/api/v1/claims/stream", {}),
        ("POST", "/api/v1/claims/stream-token", {}),
        (
            "POST",
            "/api/v1/claims/ingest",
            {
                "json": {
                    "claim_id": "CLM-AUTH-1",
                    "tenant_id": "TNT-100",
                    "policy_id": "POL-5555",
                    "claim_amount": 500,
                    "incident_description": "Water leak from kitchen pipe.",
                }
            },
        ),
        (
            "PATCH",
            "/api/v1/claims/CLM-1001/override",
            {"json": {"decision": "DENY", "justification": "test"}},
        ),
    ],
)
def test_protected_routes_return_401_without_api_key(
    client: TestClient, method: str, path: str, kwargs: dict
) -> None:
    res = client.request(method, path, **kwargs)
    assert res.status_code == 401


def test_stream_token_endpoint_returns_token(
    client: TestClient, api_headers: dict[str, str]
) -> None:
    res = client.post("/api/v1/claims/stream-token", headers=api_headers)
    assert res.status_code == 200
    body = res.json()
    assert "." in body["token"]
    assert isinstance(body["expires_at"], int)


def test_ingest_accepts_valid_claim_and_sets_header(
    client: TestClient, api_headers: dict[str, str], fake_queue
) -> None:
    payload = {
        "claim_id": "CLM-ING-001",
        "tenant_id": "TNT-100",
        "policy_id": "POL-5555",
        "claim_amount": 1250.5,
        "incident_description": "Burst pipe damaged hardwood floor.",
    }
    res = client.post("/api/v1/claims/ingest", headers=api_headers, json=payload)
    assert res.status_code == 202
    assert res.json() == {"status": "accepted", "claim_id": "CLM-ING-001"}
    assert res.headers["X-Claim-ID"] == "CLM-ING-001"
    assert len(fake_queue.published) == 1


def test_ingest_generates_claim_id_when_blank(
    client: TestClient, api_headers: dict[str, str], fake_queue
) -> None:
    payload = {
        "claim_id": "   ",
        "tenant_id": "TNT-100",
        "policy_id": "POL-5555",
        "claim_amount": 250.0,
        "incident_description": "Small fire damaged kitchen toaster and wall.",
    }
    res = client.post("/api/v1/claims/ingest", headers=api_headers, json=payload)
    assert res.status_code == 202
    claim_id = res.json()["claim_id"]
    assert claim_id.startswith("CLM-")
    assert fake_queue.published[0].claim_id == claim_id


@pytest.mark.parametrize("bad_amount", [0, -100.0])
def test_ingest_rejects_non_positive_claim_amount(
    client: TestClient, api_headers: dict[str, str], bad_amount: float
) -> None:
    payload = {
        "claim_id": "CLM-BAD-AMT",
        "tenant_id": "TNT-100",
        "policy_id": "POL-5555",
        "claim_amount": bad_amount,
        "incident_description": "Water damage inside hallway closet.",
    }
    res = client.post("/api/v1/claims/ingest", headers=api_headers, json=payload)
    assert res.status_code == 422


def test_ingest_returns_502_when_queue_rejects_or_raises(
    client: TestClient, api_headers: dict[str, str], fake_queue
) -> None:
    payload = {
        "claim_id": "CLM-SQS-FAIL",
        "tenant_id": "TNT-100",
        "policy_id": "POL-5555",
        "claim_amount": 300.0,
        "incident_description": "Minor smoke damage near stovetop.",
    }
    fake_queue.should_succeed = False
    res_false = client.post("/api/v1/claims/ingest", headers=api_headers, json=payload)
    assert res_false.status_code == 502

    fake_queue.should_succeed = True
    fake_queue.should_raise = RuntimeError("SQS unavailable")
    res_err = client.post("/api/v1/claims/ingest", headers=api_headers, json=payload)
    assert res_err.status_code == 502


def test_list_claims_pagination_filter_and_total_header(
    client: TestClient, api_headers: dict[str, str]
) -> None:
    res_all = client.get("/api/v1/claims?limit=1&offset=0", headers=api_headers)
    assert res_all.status_code == 200
    assert res_all.headers["X-Total-Count"] == "2"
    assert len(res_all.json()) == 1

    res_filtered = client.get(
        "/api/v1/claims?limit=10&offset=0&status=HUMAN_REVIEW", headers=api_headers
    )
    assert res_filtered.status_code == 200
    assert res_filtered.headers["X-Total-Count"] == "1"
    assert res_filtered.json()[0]["claim_id"] == "CLM-1002"

    res_bad = client.get("/api/v1/claims?status=INVALID", headers=api_headers)
    assert res_bad.status_code == 400


def test_override_updates_claim_and_handles_edge_cases(
    client: TestClient, api_headers: dict[str, str]
) -> None:
    res_ok = client.patch(
        "/api/v1/claims/CLM-1002/override",
        headers=api_headers,
        json={"decision": "APPROVE", "justification": "Verified plumber invoice."},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["decision"] == "APPROVE"
    assert res_ok.json()["override_reason"] == "Verified plumber invoice."

    res_blank = client.patch(
        "/api/v1/claims/CLM-1002/override",
        headers=api_headers,
        json={"decision": "DENY", "justification": "   "},
    )
    assert res_blank.status_code == 400

    res_404 = client.patch(
        "/api/v1/claims/CLM-DOES-NOT-EXIST/override",
        headers=api_headers,
        json={"decision": "DENY", "justification": "Not found check."},
    )
    assert res_404.status_code == 404


def test_rate_limit_returns_429_on_ingest_burst(
    api_headers: dict[str, str], fake_queue, fake_repo
) -> None:
    prev_enabled = limiter.enabled
    limiter.enabled = True
    if hasattr(limiter, "reset"):
        limiter.reset()
    elif hasattr(limiter, "_storage") and hasattr(limiter._storage, "reset"):
        limiter._storage.reset()

    app.dependency_overrides[get_queue_client] = lambda: fake_queue
    app.dependency_overrides[get_policy_repository] = lambda: fake_repo

    try:
        with TestClient(app) as tc:
            payload = {
                "claim_id": "CLM-RL-1",
                "tenant_id": "TNT-100",
                "policy_id": "POL-5555",
                "claim_amount": 100.0,
                "incident_description": "Rate limit verification claim.",
            }
            statuses = [
                tc.post("/api/v1/claims/ingest", headers=api_headers, json=payload).status_code
                for _ in range(35)
            ]
        assert 202 in statuses
        assert 429 in statuses
    finally:
        app.dependency_overrides.clear()
        limiter.enabled = prev_enabled
        if hasattr(limiter, "reset"):
            limiter.reset()
        elif hasattr(limiter, "_storage") and hasattr(limiter._storage, "reset"):
            limiter._storage.reset()
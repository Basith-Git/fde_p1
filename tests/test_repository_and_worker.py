import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app import worker
from app.core.models import ClaimRequest, PolicyContext, TriageDecision
from app.data.supabase_repo import RealSupabaseRepository


def _build_chain_mock(data, count=None):
    chain = MagicMock()
    for method in ("select", "eq", "limit", "order", "range", "insert", "upsert", "update"):
        getattr(chain, method).return_value = chain
    chain.execute.return_value = SimpleNamespace(data=data, count=count)
    return chain


def _make_fake_queue(messages: list[dict]) -> SimpleNamespace:
    return SimpleNamespace(
        receive_messages=AsyncMock(return_value=messages),
        delete_message=AsyncMock(return_value=True),
    )


async def test_repo_has_triage_decision(monkeypatch) -> None:
    repo = RealSupabaseRepository()
    mock_client = MagicMock()
    mock_client.table.return_value = _build_chain_mock([{"claim_id": "CLM-1"}])
    monkeypatch.setattr(repo, "_get_client", lambda: mock_client)

    assert await repo.has_triage_decision("CLM-1") is True

    mock_client.table.return_value = _build_chain_mock([])
    assert await repo.has_triage_decision("CLM-MISSING") is False


async def test_repo_save_triage_decision_upserts_and_manages_cache(monkeypatch) -> None:
    repo = RealSupabaseRepository()
    repo._triage_cache[(20, 0, "ALL")] = (999999.0, [{"claim_id": "OLD"}], 1)

    # Duplicate ignored -> res.data is empty -> cache stays untouched
    dup_chain = _build_chain_mock([])
    mock_client = MagicMock()
    mock_client.table.return_value = dup_chain
    monkeypatch.setattr(repo, "_get_client", lambda: mock_client)

    decision = TriageDecision(
        claim_id="CLM-DUP-1",
        decision="APPROVE",
        confidence_score=0.9,
        primary_reason="Covered.",
        policy_clauses_cited=["WATER_DAMAGE_COVERED"],
    )
    assert await repo.save_triage_decision(decision, "POL-5555") is True
    dup_chain.upsert.assert_called_once()
    assert dup_chain.upsert.call_args.kwargs == {
        "on_conflict": "claim_id",
        "ignore_duplicates": True,
    }
    assert (20, 0, "ALL") in repo._triage_cache

    # New insert -> res.data non-empty -> cache cleared
    ins_chain = _build_chain_mock([{"claim_id": "CLM-NEW-1"}])
    mock_client.table.return_value = ins_chain
    assert await repo.save_triage_decision(decision, "POL-5555") is True
    assert repo._triage_cache == {}


async def test_repo_save_triage_decision_returns_false_on_error(monkeypatch) -> None:
    repo = RealSupabaseRepository()
    mock_client = MagicMock()
    mock_client.table.side_effect = RuntimeError("DB offline")
    monkeypatch.setattr(repo, "_get_client", lambda: mock_client)

    decision = TriageDecision(
        claim_id="CLM-ERR-1",
        decision="DENY",
        confidence_score=0.8,
        primary_reason="Excluded.",
        policy_clauses_cited=[],
    )
    assert await repo.save_triage_decision(decision, "POL-5555") is False


async def test_repo_get_policy_context_fallback_when_rpc_empty(monkeypatch) -> None:
    repo = RealSupabaseRepository()
    monkeypatch.setattr(repo, "_embed_text", AsyncMock(return_value=[0.1, 0.2, 0.3]))

    mock_client = MagicMock()
    rpc_chain = MagicMock()
    rpc_chain.execute.return_value = SimpleNamespace(data=[])
    mock_client.rpc.return_value = rpc_chain
    mock_client.table.return_value = _build_chain_mock(
        [{"coverage_limit": 5000, "active_clauses": ["WATER_DAMAGE_COVERED"]}]
    )
    monkeypatch.setattr(repo, "_get_client", lambda: mock_client)

    ctx = await repo.get_policy_context("POL-5555", "TNT-100", "Pipe burst in kitchen")
    assert ctx.coverage_limit == 5000.0
    assert ctx.active_clauses == ["WATER_DAMAGE_COVERED"]
    mock_client.table.assert_called_once_with("policies")


async def test_repo_cache_hit_and_invalidation_on_override(monkeypatch) -> None:
    repo = RealSupabaseRepository()
    chain = _build_chain_mock([{"claim_id": "CLM-1", "decision": "DENY"}], count=1)
    mock_client = MagicMock()
    mock_client.table.return_value = chain
    monkeypatch.setattr(repo, "_get_client", lambda: mock_client)

    rows1, total1 = await repo.get_all_triage_logs(limit=20, offset=0)
    rows2, total2 = await repo.get_all_triage_logs(limit=20, offset=0)
    assert rows1 == rows2
    assert total1 == total2 == 1
    assert chain.execute.call_count == 1

    await repo.override_triage_decision("CLM-1", "APPROVE", "Manual review passed.")
    assert repo._triage_cache == {}


async def _run_single_worker_poll(monkeypatch, queue, legacy, repo) -> None:
    monkeypatch.setattr(worker, "start_http_server", lambda port: None)
    monkeypatch.setattr(worker, "get_queue_client", lambda: queue)
    monkeypatch.setattr(worker, "get_legacy_client", lambda: legacy)
    monkeypatch.setattr(worker, "get_policy_repository", lambda: repo)

    async def _stop_after_one_tick(_delay: float) -> None:
        raise asyncio.CancelledError()

    monkeypatch.setattr(worker.asyncio, "sleep", _stop_after_one_tick)

    with pytest.raises(asyncio.CancelledError):
        await worker.run_worker()


def _make_sqs_msg(claim_id: str, receipt: str = "rh-1") -> dict:
    payload = ClaimRequest(
        claim_id=claim_id,
        tenant_id="TNT-100",
        policy_id="POL-5555",
        claim_amount=1000.0,
        incident_description="Kitchen pipe burst damaged cabinetry.",
    )
    return {
        "ReceiptHandle": receipt,
        "Body": json.dumps(payload.model_dump()),
        "MessageAttributes": {"claim_id": {"StringValue": claim_id}},
    }


async def test_worker_skips_duplicate_and_deletes_sqs_message(
    monkeypatch, mock_legacy_client
) -> None:
    queue = _make_fake_queue([_make_sqs_msg("CLM-DUP-1", "rh-dup")])
    repo = AsyncMock()
    repo.has_triage_decision.return_value = True
    mock_eval = AsyncMock()
    monkeypatch.setattr(worker, "evaluate_claim_with_llm", mock_eval)

    await _run_single_worker_poll(monkeypatch, queue, mock_legacy_client, repo)

    mock_legacy_client.verify_identity.assert_not_awaited()
    repo.get_policy_context.assert_not_awaited()
    mock_eval.assert_not_awaited()
    queue.delete_message.assert_awaited_once_with("rh-dup")


async def test_worker_does_not_ack_message_when_db_save_fails(
    monkeypatch, mock_legacy_client
) -> None:
    queue = _make_fake_queue([_make_sqs_msg("CLM-DBFAIL-1", "rh-fail")])
    repo = AsyncMock()
    repo.has_triage_decision.return_value = False
    repo.get_policy_context.return_value = PolicyContext(
        policy_id="POL-5555",
        coverage_limit=5000.0,
        active_clauses=["WATER_DAMAGE_COVERED"],
    )
    repo.save_triage_decision.return_value = False
    monkeypatch.setattr(
        worker,
        "evaluate_claim_with_llm",
        AsyncMock(
            return_value=TriageDecision(
                claim_id="CLM-DBFAIL-1",
                decision="APPROVE",
                confidence_score=0.9,
                primary_reason="Covered.",
                policy_clauses_cited=["WATER_DAMAGE_COVERED"],
            )
        ),
    )

    await _run_single_worker_poll(monkeypatch, queue, mock_legacy_client, repo)

    repo.save_triage_decision.assert_awaited_once()
    queue.delete_message.assert_not_awaited()


async def test_worker_happy_path_persists_and_acks_message(
    monkeypatch, mock_legacy_client
) -> None:
    queue = _make_fake_queue([_make_sqs_msg("CLM-OK-1", "rh-ok")])
    repo = AsyncMock()
    repo.has_triage_decision.return_value = False
    repo.get_policy_context.return_value = PolicyContext(
        policy_id="POL-5555",
        coverage_limit=5000.0,
        active_clauses=["WATER_DAMAGE_COVERED"],
    )
    repo.save_triage_decision.return_value = True
    monkeypatch.setattr(
        worker,
        "evaluate_claim_with_llm",
        AsyncMock(
            return_value=TriageDecision(
                claim_id="CLM-OK-1",
                decision="APPROVE",
                confidence_score=0.94,
                primary_reason="Covered under policy limit.",
                policy_clauses_cited=["WATER_DAMAGE_COVERED"],
            )
        ),
    )

    await _run_single_worker_poll(monkeypatch, queue, mock_legacy_client, repo)

    repo.save_triage_decision.assert_awaited_once()
    queue.delete_message.assert_awaited_once_with("rh-ok")
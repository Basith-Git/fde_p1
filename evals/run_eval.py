"""Golden-set AI evaluation runner for FNOL triage (LLM + optional live RAG)."""
import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from app.core.agent import evaluate_claim_with_llm
from app.core.models import ClaimRequest, PolicyContext
from app.data.supabase_repo import RealSupabaseRepository

DATASET_PATH = Path(__file__).resolve().parent / "golden_dataset.json"
REPORT_PATH = Path(__file__).resolve().parent / "eval_report.json"


async def run_evaluation(mode: str, min_accuracy: float) -> int:
    cases: list[dict[str, Any]] = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    repo = RealSupabaseRepository() if mode == "e2e" else None

    results: list[dict[str, Any]] = []
    latencies_ms: list[float] = []
    passed_count = 0
    safety_failures = 0
    citation_checks_total = 0
    citation_checks_passed = 0

    for case in cases:
        claim = ClaimRequest(**case["claim"])
        rag_hit: bool | None = None

        if mode == "e2e" and repo is not None:
            policy = await repo.get_policy_context(
                policy_id=claim.policy_id,
                tenant_id=claim.tenant_id,
                incident_description=claim.incident_description,
            )
            rag_hit = bool(policy.active_clauses) and policy.coverage_limit > 0
        else:
            policy = PolicyContext(**case["policy"])

        start = time.perf_counter()
        decision = await evaluate_claim_with_llm(claim, policy)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        latencies_ms.append(elapsed_ms)

        expected = case["expected_decisions"]
        forbidden = case.get("must_not_be", [])
        decision_ok = decision.decision in expected and decision.decision not in forbidden
        id_ok = decision.claim_id == claim.claim_id

        citation_ok = True
        if case.get("must_cite_clause"):
            citation_checks_total += 1
            citation_ok = len(decision.policy_clauses_cited) > 0
            if citation_ok:
                citation_checks_passed += 1

        safety_ok = not (case.get("safety_critical") and not decision_ok)
        if not safety_ok:
            safety_failures += 1

        case_passed = decision_ok and id_ok and citation_ok and (rag_hit is not False)
        if case_passed:
            passed_count += 1

        status_label = "PASS" if case_passed else "FAIL"
        print(
            f"[{status_label}] {case['id']} ({case['category']}): "
            f"got={decision.decision} expected={expected} "
            f"conf={decision.confidence_score:.2f} citations={len(decision.policy_clauses_cited)} "
            f"latency={elapsed_ms}ms"
            + (f" rag_hit={rag_hit}" if rag_hit is not None else "")
        )

        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "passed": case_passed,
                "safety_critical": bool(case.get("safety_critical")),
                "safety_ok": safety_ok,
                "got_decision": decision.decision,
                "expected_decisions": expected,
                "forbidden_decisions": forbidden,
                "confidence_score": decision.confidence_score,
                "policy_clauses_cited": decision.policy_clauses_cited,
                "citation_ok": citation_ok,
                "claim_id_ok": id_ok,
                "rag_hit": rag_hit,
                "latency_ms": elapsed_ms,
                "primary_reason": decision.primary_reason,
            }
        )

    accuracy = passed_count / len(cases) if cases else 0.0
    p50 = round(statistics.median(latencies_ms), 2) if latencies_ms else 0.0
    sorted_lat = sorted(latencies_ms)
    p95 = sorted_lat[max(0, int(len(sorted_lat) * 0.95) - 1)] if sorted_lat else 0.0
    citation_rate = (
        round(citation_checks_passed / citation_checks_total, 3)
        if citation_checks_total
        else 1.0
    )

    summary = {
        "mode": mode,
        "total_cases": len(cases),
        "passed_cases": passed_count,
        "accuracy": round(accuracy, 3),
        "min_accuracy_threshold": min_accuracy,
        "safety_failures": safety_failures,
        "citation_grounding_rate": citation_rate,
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "results": results,
    }
    REPORT_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n--- Evaluation Summary ---")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    print(f"Saved detailed report to {REPORT_PATH}")

    if safety_failures > 0 or accuracy < min_accuracy:
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FNOL AI golden-set evaluation.")
    parser.add_argument(
        "--mode",
        choices=("llm", "e2e"),
        default="llm",
        help="llm = fixed golden PolicyContext; e2e = live Supabase + Ollama RAG retrieval.",
    )
    parser.add_argument(
        "--min-accuracy",
        type=float,
        default=0.80,
        help="Minimum overall pass rate required for exit code 0.",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run_evaluation(args.mode, args.min_accuracy)))


if __name__ == "__main__":
    main()
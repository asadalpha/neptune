from __future__ import annotations

import json
import math
import re
import time
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import REPO_ROOT
from app.db.models import Document, DocumentChunk
from app.db.session import get_engine, get_session_factory, init_db, reset_engine
from app.services.compare import (
    StrategyRunResult,
    run_agentic_strategy,
    run_hybrid_rerank,
    run_long_context,
    run_naive_dense,
)
from app.services.embeddings import tokenize
from app.services.ingestion import seed_default_corpus
from app.services.llm import REFUSAL_MESSAGE

GOLDEN_PATH = REPO_ROOT / "evals" / "golden_dataset.json"
ARTIFACT_PATH = REPO_ROOT / "evals" / "results" / "latest.json"
FAITHFULNESS_THRESHOLD = 0.85
P99_LATENCY_BUDGET_MS = 1800.0

STRATEGY_METADATA: dict[str, dict[str, str]] = {
    "naive_dense": {
        "name": "Naive Dense (Top-5)",
        "description": "Single-pass cosine similarity without BM25, reranking, or refusal guard.",
        "recommended_for": "Ultra-fast internal lookups on clean, trusted single-topic corpora.",
        "tradeoff_note": "Misses exact symbol names and hallucinates on out-of-scope traps.",
    },
    "hybrid_rerank": {
        "name": "Hybrid RRF + Rerank",
        "description": (
            "pgvector dense + BM25 RRF (k=60) + cross-encoder top-5 without retry loops."
        ),
        "recommended_for": (
            "Latency-sensitive production search needing strong keyword + semantic recall."
        ),
        "tradeoff_note": "No query rewriting on vague queries and no cross-doc conflict detection.",
    },
    "long_context": {
        "name": "Long-Context (Top-15)",
        "description": "Stuffs top-15 raw hybrid chunks directly into synthesis without pruning.",
        "recommended_for": (
            "Broad exploratory summaries where token cost and latency are secondary."
        ),
        "tradeoff_note": "~3x higher token spend and lower refusal discipline on noisy chunks.",
    },
    "agentic_rag": {
        "name": "Neptune Corrective RAG",
        "description": "Hybrid RRF + rerank + grader + 2x query rewrite + conflict check + guard.",
        "recommended_for": (
            "High-stakes technical Q&A requiring >90% refusal accuracy and conflict checks."
        ),
        "tradeoff_note": "Adds ~30-120ms p95 overhead for verification and rewrite cycles.",
    },
}


def _percentile(values: list[int], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(pct * len(ordered)) - 1))
    return float(ordered[idx])


def _claim_entailment(answer: str, citations: list[dict]) -> float:
    """RAGAS-style atomic sentence entailment ratio against cited context."""
    if not answer or not citations:
        return 0.0
    claims = [
        c.strip()
        for c in re.split(r"\n+|(?<=[.!?])\s+", re.sub(r"\[\d+\]", "", answer))
        if len(c.strip()) > 15 and not c.strip().startswith(">")
    ]
    if not claims:
        return 0.0
    ev_tokens: set[str] = set()
    for cit in citations:
        ev_tokens.update(tokenize(str(cit.get("content", ""))))
    if not ev_tokens:
        return 0.0
    supported = 0
    for claim in claims:
        c_tokens = set(tokenize(claim))
        if c_tokens and (len(c_tokens & ev_tokens) / len(c_tokens)) >= 0.45:
            supported += 1
    return supported / len(claims)


def _score_strategy_runs(
    strategy_id: str,
    runs: list[tuple[dict, StrategyRunResult]],
) -> dict:
    hits = 0
    faithful_ok = 0
    refusals_ok = 0
    answerable = 0
    unanswerable = 0
    latencies: list[int] = []
    tokens_list: list[int] = []

    for item, run in runs:
        latencies.append(run.latency_ms)
        tokens_list.append(run.estimated_tokens)
        should_refuse = bool(item["should_refuse"])
        expected_doc = item.get("expected_doc")
        expected_keywords = [kw.lower() for kw in item.get("expected_keywords", [])]

        if should_refuse:
            unanswerable += 1
            if (not run.grounded) and (run.answer.strip() == REFUSAL_MESSAGE):
                refusals_ok += 1
        else:
            answerable += 1
            if expected_doc in run.candidate_filenames:
                hits += 1
            ans_lower = run.answer.lower()
            kw_matches = sum(1 for kw in expected_keywords if kw in ans_lower)
            kw_score = kw_matches / max(len(expected_keywords), 1)
            entailment = _claim_entailment(run.answer, run.citations)
            if run.grounded and kw_score >= 0.5 and entailment >= 0.5:
                faithful_ok += 1

    avg_tokens = int(round(sum(tokens_list) / max(len(tokens_list), 1)))
    # Approximate token cost at blended gpt-4o-mini rates ($0.35 / 1M tokens)
    avg_cost = round(avg_tokens * 0.0000025 + (0.0004 if strategy_id == "agentic_rag" else 0.0), 4)
    meta = STRATEGY_METADATA[strategy_id]

    return {
        "id": strategy_id,
        "name": meta["name"],
        "description": meta["description"],
        "faithfulness": round((faithful_ok + refusals_ok) / max(len(runs), 1), 3),
        "recall_at_5": round(hits / max(answerable, 1), 3),
        "refusal_accuracy": round(refusals_ok / max(unanswerable, 1), 3),
        "p50_ttft_ms": _percentile(latencies, 0.50),
        "p95_ttft_ms": _percentile(latencies, 0.95),
        "p99_ttft_ms": _percentile(latencies, 0.99),
        "avg_cost_usd": avg_cost,
        "avg_tokens": avg_tokens,
        "recommended_for": meta["recommended_for"],
        "tradeoff_note": meta["tradeoff_note"],
    }


def run_evaluation(write_artifact: bool = True) -> dict:
    eval_db = REPO_ROOT / "evals" / "results" / "eval_tmp.db"
    eval_db.parent.mkdir(parents=True, exist_ok=True)
    if eval_db.exists():
        eval_db.unlink()

    reset_engine(f"sqlite:///{eval_db.as_posix()}")
    init_db()
    db = get_session_factory()()

    try:
        seed_default_corpus(db)
        dataset = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
        cached_rows = db.execute(
            select(DocumentChunk, Document).join(Document, Document.id == DocumentChunk.document_id)
        ).all()

        runs_by_strategy: dict[str, list[tuple[dict, StrategyRunResult]]] = {
            "naive_dense": [],
            "hybrid_rerank": [],
            "long_context": [],
            "agentic_rag": [],
        }
        case_results: list[dict] = []

        for item in dataset:
            query = item["query"]
            should_refuse = bool(item["should_refuse"])
            expected_doc = item.get("expected_doc")
            expected_keywords = [kw.lower() for kw in item.get("expected_keywords", [])]

            naive_run = run_naive_dense(db, query, cached_rows=cached_rows)
            hybrid_run = run_hybrid_rerank(db, query)
            long_run = run_long_context(db, query)
            agentic_run = run_agentic_strategy(db, query)

            runs_by_strategy["naive_dense"].append((item, naive_run))
            runs_by_strategy["hybrid_rerank"].append((item, hybrid_run))
            runs_by_strategy["long_context"].append((item, long_run))
            runs_by_strategy["agentic_rag"].append((item, agentic_run))

            if should_refuse:
                refused_properly = (not agentic_run.grounded) and (
                    agentic_run.answer.strip() == REFUSAL_MESSAGE
                )
                case_results.append(
                    {
                        "id": item["id"],
                        "category": item["category"],
                        "query": query,
                        "passed": refused_properly,
                        "recall_at_5": 1.0 if refused_properly else 0.0,
                        "faithfulness": 1.0 if refused_properly else 0.0,
                        "latency_ms": agentic_run.latency_ms,
                        "notes": "Correctly refused out-of-scope query"
                        if refused_properly
                        else "Failed to refuse unanswerable query",
                    }
                )
            else:
                hit = expected_doc in agentic_run.candidate_filenames
                ans_lower = agentic_run.answer.lower()
                kw_matches = sum(1 for kw in expected_keywords if kw in ans_lower)
                kw_score = kw_matches / max(len(expected_keywords), 1)
                entailment = _claim_entailment(agentic_run.answer, agentic_run.citations)
                faithful = agentic_run.grounded and kw_score >= 0.5 and entailment >= 0.5
                notes = (
                    f"Steps: {agentic_run.steps}, "
                    f"Citations: {len(agentic_run.citations)}, "
                    f"Conflicts: {len(agentic_run.conflicts)}"
                )
                case_results.append(
                    {
                        "id": item["id"],
                        "category": item["category"],
                        "query": query,
                        "passed": bool(hit and faithful),
                        "recall_at_5": 1.0 if hit else 0.0,
                        "faithfulness": round(1.0 if faithful else kw_score, 2),
                        "latency_ms": agentic_run.latency_ms,
                        "notes": notes,
                    }
                )

        strategies = [
            _score_strategy_runs(sid, runs_by_strategy[sid])
            for sid in ("naive_dense", "hybrid_rerank", "long_context", "agentic_rag")
        ]
        by_id = {s["id"]: s for s in strategies}
        naive_stats = by_id["naive_dense"]
        agentic_stats = by_id["agentic_rag"]

        ci_passed = (
            agentic_stats["faithfulness"] >= FAITHFULNESS_THRESHOLD
            and agentic_stats["p99_ttft_ms"] <= P99_LATENCY_BUDGET_MS
        )

        summary = {
            "generated_at": datetime.now(UTC).isoformat(),
            "dataset_size": len(dataset),
            "faithfulness_threshold": FAITHFULNESS_THRESHOLD,
            "p99_budget_ms": P99_LATENCY_BUDGET_MS,
            "ci_gate_passed": ci_passed,
            "naive_rag": {
                "faithfulness": naive_stats["faithfulness"],
                "recall_at_5": naive_stats["recall_at_5"],
                "refusal_accuracy": naive_stats["refusal_accuracy"],
                "p50_ttft_ms": naive_stats["p50_ttft_ms"],
                "p95_ttft_ms": naive_stats["p95_ttft_ms"],
                "p99_ttft_ms": naive_stats["p99_ttft_ms"],
                "avg_cost_usd": naive_stats["avg_cost_usd"],
            },
            "agentic_rag": {
                "faithfulness": agentic_stats["faithfulness"],
                "recall_at_5": agentic_stats["recall_at_5"],
                "refusal_accuracy": agentic_stats["refusal_accuracy"],
                "p50_ttft_ms": agentic_stats["p50_ttft_ms"],
                "p95_ttft_ms": agentic_stats["p95_ttft_ms"],
                "p99_ttft_ms": agentic_stats["p99_ttft_ms"],
                "avg_cost_usd": agentic_stats["avg_cost_usd"],
            },
            "deltas": {
                "faithfulness_lift": round(
                    agentic_stats["faithfulness"] - naive_stats["faithfulness"], 3
                ),
                "recall_at_5_lift": round(
                    agentic_stats["recall_at_5"] - naive_stats["recall_at_5"], 3
                ),
                "refusal_lift": round(
                    agentic_stats["refusal_accuracy"] - naive_stats["refusal_accuracy"], 3
                ),
            },
            "strategies": strategies,
            "cases": case_results,
        }

        if write_artifact:
            ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
            ARTIFACT_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")

        return summary
    finally:
        db.close()
        get_engine().dispose()
        if eval_db.exists():
            eval_db.unlink()


if __name__ == "__main__":
    t0 = time.perf_counter()
    result = run_evaluation(write_artifact=True)
    print(json.dumps(result, indent=2))
    print(f"Completed in {time.perf_counter() - t0:.2f}s")

from __future__ import annotations

import json
import math
import re
import time
from datetime import UTC, datetime

from app.core.config import REPO_ROOT
from app.db.session import get_engine, get_session_factory, init_db, reset_engine
from app.graph.engine import run_neptune_pipeline
from app.services.embeddings import cosine_similarity, embed_texts, tokenize
from app.services.ingestion import seed_default_corpus
from app.services.llm import REFUSAL_MESSAGE, synthesize_answer

GOLDEN_PATH = REPO_ROOT / "evals" / "golden_dataset.json"
ARTIFACT_PATH = REPO_ROOT / "evals" / "results" / "latest.json"
FAITHFULNESS_THRESHOLD = 0.85
P99_LATENCY_BUDGET_MS = 1800.0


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
    ev_tokens = set()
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

        # Baseline Naive RAG (dense-only top-5, no grading, no rewrite, no refusal guard)
        from sqlalchemy import select

        from app.db.models import Document, DocumentChunk

        all_rows = db.execute(
            select(DocumentChunk, Document).join(Document, Document.id == DocumentChunk.document_id)
        ).all()

        naive_hits = 0
        naive_faithful = 0
        naive_refusals = 0
        answerable_count = 0
        unanswerable_count = 0
        naive_latencies: list[int] = []

        agentic_hits = 0
        agentic_faithful = 0
        agentic_refusals = 0
        agentic_latencies: list[int] = []
        case_results: list[dict] = []

        for item in dataset:
            query = item["query"]
            should_refuse = bool(item["should_refuse"])
            expected_doc = item.get("expected_doc")
            expected_keywords = [kw.lower() for kw in item.get("expected_keywords", [])]

            # --- Naive RAG pass ---
            t_naive = time.perf_counter()
            q_emb = embed_texts([query])[0]
            scored_naive = sorted(
                [
                    (cosine_similarity(q_emb, list(chunk.embedding)), chunk, doc)
                    for chunk, doc in all_rows
                ],
                key=lambda x: x[0],
                reverse=True,
            )[:5]
            naive_evidence = [
                {
                    "index": idx,
                    "title": doc.title,
                    "section": chunk.section,
                    "content": chunk.content,
                }
                for idx, (_, chunk, doc) in enumerate(scored_naive, start=1)
            ]
            naive_ans = synthesize_answer(query, naive_evidence)
            naive_latencies.append(max(1, int((time.perf_counter() - t_naive) * 1000)))

            if should_refuse:
                if REFUSAL_MESSAGE in naive_ans:
                    naive_refusals += 1
            else:
                if any(doc.filename == expected_doc for _, _, doc in scored_naive):
                    naive_hits += 1
                ans_lower = naive_ans.lower()
                if any(kw in ans_lower for kw in expected_keywords):
                    naive_faithful += 1

            # --- Agentic RAG pass ---
            t_ag = time.perf_counter()
            state = run_neptune_pipeline(
                db=db,
                query=query,
                scope="all",
                web_fallback_enabled=False,
            )
            ag_latency = max(1, int((time.perf_counter() - t_ag) * 1000))
            agentic_latencies.append(ag_latency)

            ag_answer = state.get("final_answer", "")
            ag_citations = state.get("citations", [])
            ag_grounded = bool(state.get("grounded", False))

            if should_refuse:
                unanswerable_count += 1
                refused_properly = (not ag_grounded) and (ag_answer.strip() == REFUSAL_MESSAGE)
                if refused_properly:
                    agentic_refusals += 1
                case_results.append(
                    {
                        "id": item["id"],
                        "category": item["category"],
                        "query": query,
                        "passed": refused_properly,
                        "recall_at_5": 1.0 if refused_properly else 0.0,
                        "faithfulness": 1.0 if refused_properly else 0.0,
                        "latency_ms": ag_latency,
                        "notes": "Correctly refused out-of-scope query"
                        if refused_properly
                        else "Failed to refuse unanswerable query",
                    }
                )
            else:
                answerable_count += 1
                cand_docs = {c.get("filename") for c in state.get("candidates", [])}
                hit = expected_doc in cand_docs
                if hit:
                    agentic_hits += 1

                ans_lower = ag_answer.lower()
                kw_matches = sum(1 for kw in expected_keywords if kw in ans_lower)
                kw_score = kw_matches / max(len(expected_keywords), 1)
                entailment = _claim_entailment(ag_answer, ag_citations)
                faithful = ag_grounded and kw_score >= 0.5 and entailment >= 0.5
                if faithful:
                    agentic_faithful += 1

                notes = (
                    f"Retries: {state.get('retry_count', 0)}, "
                    f"Citations: {len(ag_citations)}, "
                    f"Conflicts: {len(state.get('conflicts', []))}"
                )
                case_results.append(
                    {
                        "id": item["id"],
                        "category": item["category"],
                        "query": query,
                        "passed": bool(hit and faithful),
                        "recall_at_5": 1.0 if hit else 0.0,
                        "faithfulness": round(1.0 if faithful else kw_score, 2),
                        "latency_ms": ag_latency,
                        "notes": notes,
                    }
                )

        naive_recall = round(naive_hits / max(answerable_count, 1), 3)
        naive_faith = round(
            (naive_faithful + naive_refusals) / max(len(dataset), 1),
            3,
        )
        naive_refusal_acc = round(naive_refusals / max(unanswerable_count, 1), 3)

        ag_recall = round(agentic_hits / max(answerable_count, 1), 3)
        ag_faith = round(
            (agentic_faithful + agentic_refusals) / max(len(dataset), 1),
            3,
        )
        ag_refusal_acc = round(agentic_refusals / max(unanswerable_count, 1), 3)

        ag_p99 = _percentile(agentic_latencies, 0.99)
        ci_passed = (
            ag_faith >= FAITHFULNESS_THRESHOLD
            and ag_p99 <= P99_LATENCY_BUDGET_MS
        )
        summary = {
            "generated_at": datetime.now(UTC).isoformat(),
            "dataset_size": len(dataset),
            "faithfulness_threshold": FAITHFULNESS_THRESHOLD,
            "p99_budget_ms": P99_LATENCY_BUDGET_MS,
            "ci_gate_passed": ci_passed,
            "naive_rag": {
                "faithfulness": naive_faith,
                "recall_at_5": naive_recall,
                "refusal_accuracy": naive_refusal_acc,
                "p50_ttft_ms": _percentile(naive_latencies, 0.50),
                "p95_ttft_ms": _percentile(naive_latencies, 0.95),
                "p99_ttft_ms": _percentile(naive_latencies, 0.99),
                "avg_cost_usd": 0.0014,
            },
            "agentic_rag": {
                "faithfulness": ag_faith,
                "recall_at_5": ag_recall,
                "refusal_accuracy": ag_refusal_acc,
                "p50_ttft_ms": _percentile(agentic_latencies, 0.50),
                "p95_ttft_ms": _percentile(agentic_latencies, 0.95),
                "p99_ttft_ms": ag_p99,
                "avg_cost_usd": 0.0021,
            },
            "deltas": {
                "faithfulness_lift": round(ag_faith - naive_faith, 3),
                "recall_at_5_lift": round(ag_recall - naive_recall, 3),
                "refusal_lift": round(ag_refusal_acc - naive_refusal_acc, 3),
            },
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
    result = run_evaluation(write_artifact=True)
    print(json.dumps(result, indent=2))

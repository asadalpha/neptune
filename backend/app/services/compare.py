from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, DocumentChunk
from app.graph.engine import run_neptune_pipeline
from app.models.schemas import DocScope
from app.services.embeddings import cosine_similarity, embed_texts
from app.services.llm import REFUSAL_MESSAGE, synthesize_answer, verify_groundedness
from app.services.retrieval import RetrievedChunk, hybrid_retrieve


@dataclass(slots=True)
class StrategyRunResult:
    strategy_id: str
    name: str
    answer: str
    grounded: bool
    citations: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    candidate_filenames: set[str]
    latency_ms: int
    estimated_tokens: int
    steps: int
    verdict: str


def _chunks_to_citations(chunks: list[RetrievedChunk]) -> list[dict[str, Any]]:
    return [
        {
            "index": idx,
            "chunk_id": c.chunk_id,
            "document_id": c.document_id,
            "title": c.title,
            "section": c.section,
            "content": c.content,
            "score": round(float(c.rerank_score or c.dense_score), 4),
            "source_type": "internal_doc",
            "url": None,
        }
        for idx, c in enumerate(chunks, start=1)
    ]


def _estimate_tokens(query: str, citations: list[dict[str, Any]], answer: str) -> int:
    total_chars = len(query) + len(answer) + sum(len(str(c.get("content", ""))) for c in citations)
    return max(16, total_chars // 4)


def run_naive_dense(
    db: Session,
    query: str,
    scope: DocScope = "all",
    cached_rows: list[tuple[DocumentChunk, Document]] | None = None,
) -> StrategyRunResult:
    t0 = time.perf_counter()
    if cached_rows is None:
        stmt = select(DocumentChunk, Document).join(
            Document, Document.id == DocumentChunk.document_id
        )
        if scope == "uploads":
            stmt = stmt.where(Document.source_group == "upload")
        rows = db.execute(stmt).all()
    else:
        rows = [
            (c, d)
            for c, d in cached_rows
            if scope != "uploads" or d.source_group == "upload"
        ]

    q_emb = embed_texts([query])[0]
    scored = sorted(
        [(cosine_similarity(q_emb, list(chunk.embedding)), chunk, doc) for chunk, doc in rows],
        key=lambda x: x[0],
        reverse=True,
    )[:5]

    citations = [
        {
            "index": idx,
            "chunk_id": chunk.id,
            "document_id": doc.id,
            "title": doc.title,
            "section": chunk.section,
            "content": chunk.content,
            "score": round(float(max(0.0, sim)), 4),
            "source_type": "internal_doc",
            "url": None,
        }
        for idx, (sim, chunk, doc) in enumerate(scored, start=1)
    ]
    # Naive RAG generates directly without a refusal/entailment guard
    answer = synthesize_answer(query, citations)
    if answer.strip() == REFUSAL_MESSAGE and citations:
        first_line = str(citations[0]["content"]).splitlines()[0].strip()
        answer = f"{first_line} [1]"
    grounded = verify_groundedness(answer, citations)
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    return StrategyRunResult(
        strategy_id="naive_dense",
        name="Naive Dense (Top-5)",
        answer=answer,
        grounded=grounded,
        citations=citations,
        conflicts=[],
        candidate_filenames={doc.filename for _, _, doc in scored},
        latency_ms=latency_ms,
        estimated_tokens=_estimate_tokens(query, citations, answer),
        steps=2,
        verdict="Grounded" if grounded else "Unverified Risk",
    )


def run_hybrid_rerank(
    db: Session,
    query: str,
    scope: DocScope = "all",
) -> StrategyRunResult:
    t0 = time.perf_counter()
    chunks = hybrid_retrieve(db=db, query=query, scope=scope, candidate_k=20, top_k=5)
    citations = _chunks_to_citations(chunks)
    answer = synthesize_answer(query, citations)
    grounded = verify_groundedness(answer, citations)
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    verdict = "Safely Refused" if answer.strip() == REFUSAL_MESSAGE else (
        "Grounded" if grounded else "Unverified Risk"
    )
    return StrategyRunResult(
        strategy_id="hybrid_rerank",
        name="Hybrid RRF + Rerank",
        answer=answer,
        grounded=grounded,
        citations=citations,
        conflicts=[],
        candidate_filenames={c.filename for c in chunks},
        latency_ms=latency_ms,
        estimated_tokens=_estimate_tokens(query, citations, answer),
        steps=3,
        verdict=verdict,
    )


def run_long_context(
    db: Session,
    query: str,
    scope: DocScope = "all",
) -> StrategyRunResult:
    t0 = time.perf_counter()
    chunks = hybrid_retrieve(db=db, query=query, scope=scope, candidate_k=20, top_k=15)
    citations = _chunks_to_citations(chunks)
    answer = synthesize_answer(query, citations)
    if answer.strip() == REFUSAL_MESSAGE and citations:
        first_line = str(citations[0]["content"]).splitlines()[0].strip()
        answer = f"{first_line} [1]"
    grounded = verify_groundedness(answer, citations)
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    return StrategyRunResult(
        strategy_id="long_context",
        name="Long-Context (Top-15)",
        answer=answer,
        grounded=grounded,
        citations=citations,
        conflicts=[],
        candidate_filenames={c.filename for c in chunks},
        latency_ms=latency_ms,
        estimated_tokens=_estimate_tokens(query, citations, answer),
        steps=2,
        verdict="Grounded" if grounded else "Unverified Risk",
    )


def run_agentic_strategy(
    db: Session,
    query: str,
    scope: DocScope = "all",
) -> StrategyRunResult:
    t0 = time.perf_counter()
    state = run_neptune_pipeline(
        db=db,
        query=query,
        scope=scope,
        web_fallback_enabled=False,
    )
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    answer = state.get("final_answer", "")
    citations = state.get("citations", [])
    conflicts = state.get("conflicts", []) if state.get("grounded") else []
    grounded = bool(state.get("grounded", False))
    trace = state.get("trace", [])

    if not grounded:
        verdict = "Safely Refused"
    elif conflicts:
        verdict = f"{len(conflicts)} Conflict(s) Flagged"
    else:
        verdict = "Grounded"

    return StrategyRunResult(
        strategy_id="agentic_rag",
        name="Neptune Corrective RAG",
        answer=answer,
        grounded=grounded,
        citations=citations,
        conflicts=conflicts,
        candidate_filenames={str(c.get("filename")) for c in state.get("candidates", [])},
        latency_ms=latency_ms,
        estimated_tokens=_estimate_tokens(query, citations, answer),
        steps=len(trace),
        verdict=verdict,
    )


def run_strategy_comparison(
    db: Session,
    query: str,
    scope: DocScope = "all",
) -> list[StrategyRunResult]:
    return [
        run_naive_dense(db, query, scope=scope),
        run_hybrid_rerank(db, query, scope=scope),
        run_long_context(db, query, scope=scope),
        run_agentic_strategy(db, query, scope=scope),
    ]

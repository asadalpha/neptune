from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.graph.state import AgentState
from app.models.schemas import DocScope
from app.services.llm import (
    REFUSAL_MESSAGE,
    classify_route,
    contextualize_query,
    detect_conflicts,
    grade_chunks,
    rewrite_query,
    search_web_tavily,
    synthesize_answer,
    verify_groundedness,
)
from app.services.retrieval import RetrievedChunk, hybrid_retrieve, retrieve_document_overview

EventSink = Callable[[str, dict[str, Any]], None]


def _emit(config: RunnableConfig, event_type: str, payload: dict[str, Any]) -> None:
    sink: EventSink | None = config.get("configurable", {}).get("event_sink")
    if sink is not None:
        sink(event_type, payload)


def _chunk_to_dict(chunk: RetrievedChunk) -> dict[str, Any]:
    return {
        "chunk_id": chunk.chunk_id,
        "document_id": chunk.document_id,
        "title": chunk.title,
        "filename": chunk.filename,
        "section": chunk.section,
        "content": chunk.content,
        "dense_score": chunk.dense_score,
        "sparse_score": chunk.sparse_score,
        "rrf_score": chunk.rrf_score,
        "rerank_score": chunk.rerank_score,
    }


def _dict_to_chunk(data: dict[str, Any]) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=str(data["chunk_id"]),
        document_id=str(data["document_id"]),
        title=str(data["title"]),
        filename=str(data["filename"]),
        section=str(data["section"]),
        content=str(data["content"]),
        dense_score=float(data.get("dense_score", 0.0)),
        sparse_score=float(data.get("sparse_score", 0.0)),
        rrf_score=float(data.get("rrf_score", 0.0)),
        rerank_score=float(data.get("rerank_score", 0.0)),
    )


def _router_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    t0 = time.perf_counter()
    _emit(config, "node_start", {"node": "router", "label": "Routing query..."})

    chat_history = state.get("chat_history", [])
    resolved_query = contextualize_query(state["query"], chat_history)
    route = classify_route(
        resolved_query,
        state.get("web_fallback_enabled", True),
        document_id=state.get("document_id"),
    )
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    step = {
        "node": "router",
        "label": f"Routed to {route.replace('_', ' ')}",
        "status": "completed",
        "latency_ms": latency_ms,
        "detail": {
            "route": route,
            "contextualized_query": resolved_query if resolved_query != state["query"] else None,
        },
    }
    _emit(config, "node_end", step)

    trace = list(state.get("trace", []))
    trace.append(step)
    return {"route": route, "active_query": resolved_query, "trace": trace}


def _retrieve_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    t0 = time.perf_counter()
    retry_count = state.get("retry_count", 0)
    route = state.get("route", "internal_rag")
    document_id = state.get("document_id")

    if route == "explain_doc" and document_id:
        label = "Reading document sections..."
    elif retry_count == 0:
        label = "Searching internal docs..."
    else:
        label = f"Re-searching docs (attempt {retry_count + 1})..."
    _emit(config, "node_start", {"node": "retrieve", "label": label})

    db: Session = config["configurable"]["db"]
    scope: DocScope = state.get("scope", "all")  # type: ignore[assignment]
    active_query = state.get("active_query", state["query"])

    if route == "explain_doc" and document_id:
        results = retrieve_document_overview(db=db, document_id=document_id)
    else:
        results = hybrid_retrieve(
            db=db,
            query=active_query,
            scope=scope,
            document_id=document_id,
        )
    serialized = [_chunk_to_dict(c) for c in results]
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))

    step = {
        "node": "retrieve",
        "label": (
            f"Loaded {len(serialized)} document sections"
            if route == "explain_doc"
            else f"Retrieved {len(serialized)} reranked chunks"
        ),
        "status": "completed",
        "latency_ms": latency_ms,
        "detail": {
            "query": active_query,
            "candidate_count": len(serialized),
            "scope": scope,
            "document_id": document_id,
        },
    }
    _emit(config, "node_end", step)

    trace = list(state.get("trace", []))
    trace.append(step)
    return {"candidates": serialized, "trace": trace}


def _grader_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    t0 = time.perf_counter()
    _emit(config, "node_start", {"node": "grader", "label": "Grading chunk relevance..."})

    candidates = [_dict_to_chunk(c) for c in state.get("candidates", [])]
    if state.get("route") == "explain_doc" and candidates:
        passed, total = candidates, len(candidates)
    else:
        eval_query = state.get("active_query") or state["query"]
        passed, total = grade_chunks(eval_query, candidates)
    serialized_passed = [_chunk_to_dict(c) for c in passed]
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))

    passed_count = len(serialized_passed)
    label = (
        f"Relevance verified ({passed_count}/{total} chunks)"
        if passed_count >= 2 or (total <= 2 and passed_count == total and total > 0)
        else f"Low relevance detected ({passed_count}/{total} chunks)"
    )

    step = {
        "node": "grader",
        "label": label,
        "status": "completed",
        "latency_ms": latency_ms,
        "detail": {"passed": passed_count, "total": total},
    }
    _emit(config, "node_end", step)

    trace = list(state.get("trace", []))
    trace.append(step)
    return {
        "graded_chunks": serialized_passed,
        "grade_passed_count": passed_count,
        "grade_total_count": total,
        "trace": trace,
    }


def _rewrite_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    t0 = time.perf_counter()
    next_attempt = state.get("retry_count", 0) + 1
    passed = state.get("grade_passed_count", 0)
    total = state.get("grade_total_count", 0)
    _emit(
        config,
        "node_start",
        {
            "node": "rewrite",
            "label": f"Low relevance ({passed}/{total} chunks) — rewriting query...",
        },
    )

    rewritten = rewrite_query(state.get("active_query") or state["query"], attempt=next_attempt)
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    history = list(state.get("rewritten_queries", []))
    history.append(rewritten)

    step = {
        "node": "rewrite",
        "label": f"Rewrote query (retry {next_attempt}/{get_settings().max_rewrite_retries})",
        "status": "completed",
        "latency_ms": latency_ms,
        "detail": {"rewritten_query": rewritten, "attempt": next_attempt},
    }
    _emit(config, "node_end", step)

    trace = list(state.get("trace", []))
    trace.append(step)
    return {
        "active_query": rewritten,
        "rewritten_queries": history,
        "retry_count": next_attempt,
        "trace": trace,
    }


def _web_search_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    t0 = time.perf_counter()
    _emit(config, "node_start", {"node": "web_search", "label": "Falling back to web search..."})

    results = search_web_tavily(state.get("active_query", state["query"]))
    citations = [
        {
            "index": idx,
            "chunk_id": f"web-{idx}",
            "document_id": None,
            "title": r.title,
            "section": r.url,
            "content": r.content,
            "score": round(r.score, 4),
            "source_type": "web_search",
            "url": r.url,
        }
        for idx, r in enumerate(results, start=1)
    ]
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))

    step = {
        "node": "web_search",
        "label": f"Web search returned {len(citations)} sources",
        "status": "completed",
        "latency_ms": latency_ms,
        "detail": {"result_count": len(citations)},
    }
    _emit(config, "node_end", step)

    trace = list(state.get("trace", []))
    trace.append(step)
    return {"citations": citations, "trace": trace}


def _conflict_check_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    t0 = time.perf_counter()
    _emit(
        config,
        "node_start",
        {"node": "conflict_check", "label": "Checking cross-doc consistency..."},
    )

    graded = state.get("graded_chunks", [])
    evidence = [
        {
            "index": idx,
            "chunk_id": item["chunk_id"],
            "document_id": item["document_id"],
            "title": item["title"],
            "section": item["section"],
            "content": item["content"],
            "score": round(float(item["rerank_score"]), 4),
            "source_type": "internal_doc",
            "url": None,
        }
        for idx, item in enumerate(graded, start=1)
    ]
    conflicts = detect_conflicts(state.get("active_query") or state["query"], evidence)
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    label = (
        f"Detected {len(conflicts)} cross-doc conflict(s)"
        if conflicts
        else "No cross-doc conflicts found"
    )
    step = {
        "node": "conflict_check",
        "label": label,
        "status": "completed",
        "latency_ms": latency_ms,
        "detail": {"conflict_count": len(conflicts)},
    }
    _emit(config, "node_end", step)

    trace = list(state.get("trace", []))
    trace.append(step)
    return {"citations": evidence, "conflicts": conflicts, "trace": trace}


def _generate_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    t0 = time.perf_counter()
    _emit(config, "node_start", {"node": "generate", "label": "Synthesizing cited answer..."})

    route = state.get("route", "internal_rag")
    if route == "direct_chat":
        answer = (
            "Hello — I'm Neptune, a self-correcting technical research assistant. "
            "Ask me about indexed engineering docs or upload your own Markdown, PDF, or TXT files."
        )
        citations: list[dict[str, Any]] = []
    else:
        citations = list(state.get("citations", []))
        if not citations:
            graded = state.get("graded_chunks", [])
            citations = [
                {
                    "index": idx,
                    "chunk_id": item["chunk_id"],
                    "document_id": item["document_id"],
                    "title": item["title"],
                    "section": item["section"],
                    "content": item["content"],
                    "score": round(float(item["rerank_score"]), 4),
                    "source_type": "internal_doc",
                    "url": None,
                }
                for idx, item in enumerate(graded, start=1)
            ]
        answer = synthesize_answer(
            state.get("active_query") or state["query"],
            citations,
            explain_mode=(route == "explain_doc"),
            chat_history=state.get("chat_history"),
        )
        conflicts = state.get("conflicts", [])
        if conflicts and answer.strip() != REFUSAL_MESSAGE:
            conflict_lines = []
            for c in conflicts:
                val_a = c["claim_a"].split(" (", 1)[0]
                val_b = c["claim_b"].split(" (", 1)[0]
                conflict_lines.append(
                    f"- **{c['topic']} conflict:** [{c['source_a']}] states "
                    f"`{val_a}` vs. [{c['source_b']}] states `{val_b}`."
                )
            answer = (
                f"{answer}\n\n"
                "> **Cross-Document Conflict Detected:** Sources disagree on values below.\n\n"
                + "\n".join(conflict_lines)
            )

    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    step = {
        "node": "generate",
        "label": f"Drafted response with {len(citations)} citations",
        "status": "completed",
        "latency_ms": latency_ms,
        "detail": {"citation_count": len(citations)},
    }
    _emit(config, "node_end", step)

    trace = list(state.get("trace", []))
    trace.append(step)
    return {"citations": citations, "draft_answer": answer, "trace": trace}


def _guard_node(state: AgentState, config: RunnableConfig) -> dict[str, Any]:
    t0 = time.perf_counter()
    _emit(config, "node_start", {"node": "guard", "label": "Verifying citations..."})

    route = state.get("route", "internal_rag")
    citations = list(state.get("citations", []))
    draft = state.get("draft_answer", "")

    if route == "direct_chat":
        grounded = True
        final_answer = draft
    elif not citations:
        grounded = False
        final_answer = REFUSAL_MESSAGE
    else:
        grounded = verify_groundedness(draft, citations)
        final_answer = draft if grounded else REFUSAL_MESSAGE

    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    step = {
        "node": "guard",
        "label": "Groundedness verified" if grounded else "Insufficient evidence — refused cleanly",
        "status": "completed",
        "latency_ms": latency_ms,
        "detail": {"grounded": grounded},
    }
    _emit(config, "node_end", step)

    trace = list(state.get("trace", []))
    trace.append(step)
    return {
        "final_answer": final_answer,
        "grounded": grounded,
        "citations": citations if grounded else [],
        "trace": trace,
    }


def _route_after_router(state: AgentState) -> str:
    route = state.get("route", "internal_rag")
    if route == "direct_chat":
        return "generate"
    if route == "web_search":
        return "web_search"
    return "retrieve"


def _route_after_grader(state: AgentState) -> str:
    settings = get_settings()
    passed_chunks = state.get("graded_chunks", [])
    passed = state.get("grade_passed_count", 0)
    total = state.get("grade_total_count", 0)
    ratio = passed / max(total, 1)
    top_score = max((float(c.get("rerank_score", 0.0)) for c in passed_chunks), default=0.0)

    has_enough = (
        passed >= 2
        or (total > 0 and ratio >= settings.relevance_pass_threshold)
        or (passed >= 1 and top_score >= 0.46)
    )
    if has_enough:
        return "conflict_check"

    if state.get("retry_count", 0) < settings.max_rewrite_retries:
        return "rewrite"

    # After exhausting retries, synthesize if we recovered at least 1 graded chunk
    if passed >= 1:
        return "conflict_check"

    if state.get("web_fallback_enabled", True):
        return "web_search"
    return "guard"


def build_neptune_graph():
    builder = StateGraph(AgentState)
    builder.add_node("router", _router_node)
    builder.add_node("retrieve", _retrieve_node)
    builder.add_node("grader", _grader_node)
    builder.add_node("rewrite", _rewrite_node)
    builder.add_node("conflict_check", _conflict_check_node)
    builder.add_node("web_search", _web_search_node)
    builder.add_node("generate", _generate_node)
    builder.add_node("guard", _guard_node)

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        _route_after_router,
        {"generate": "generate", "web_search": "web_search", "retrieve": "retrieve"},
    )
    builder.add_edge("retrieve", "grader")
    builder.add_conditional_edges(
        "grader",
        _route_after_grader,
        {
            "conflict_check": "conflict_check",
            "rewrite": "rewrite",
            "web_search": "web_search",
            "guard": "guard",
        },
    )
    builder.add_edge("rewrite", "retrieve")
    builder.add_edge("conflict_check", "generate")
    builder.add_edge("web_search", "generate")
    builder.add_edge("generate", "guard")
    builder.add_edge("guard", END)

    return builder.compile()


neptune_graph = build_neptune_graph()


def run_neptune_pipeline(
    db: Session,
    query: str,
    scope: DocScope = "all",
    document_id: str | None = None,
    chat_history: list[dict[str, str]] | None = None,
    web_fallback_enabled: bool = True,
    event_sink: EventSink | None = None,
) -> AgentState:
    initial_state: AgentState = {
        "query": query,
        "active_query": query,
        "chat_history": chat_history or [],
        "rewritten_queries": [],
        "scope": scope,
        "document_id": document_id,
        "web_fallback_enabled": web_fallback_enabled,
        "retry_count": 0,
        "candidates": [],
        "graded_chunks": [],
        "citations": [],
        "conflicts": [],
        "trace": [],
    }
    config: RunnableConfig = {
        "configurable": {
            "db": db,
            "event_sink": event_sink,
        }
    }
    return neptune_graph.invoke(initial_state, config=config)

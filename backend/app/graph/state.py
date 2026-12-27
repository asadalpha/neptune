from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    query: str
    active_query: str
    chat_history: list[dict[str, str]]
    rewritten_queries: list[str]
    scope: str
    document_id: str | None
    web_fallback_enabled: bool
    route: str
    retry_count: int
    candidates: list[dict[str, Any]]
    graded_chunks: list[dict[str, Any]]
    grade_passed_count: int
    grade_total_count: int
    citations: list[dict[str, Any]]
    conflicts: list[dict[str, Any]]
    draft_answer: str
    final_answer: str
    grounded: bool
    trace: list[dict[str, Any]]

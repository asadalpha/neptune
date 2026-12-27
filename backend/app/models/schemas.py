from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

DocScope = Literal["all", "uploads"]
SourceType = Literal["internal_doc", "web_search"]


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    thread_id: str | None = None
    document_id: str | None = None
    web_fallback_enabled: bool = True
    scope: DocScope = "all"


class CitationItem(BaseModel):
    index: int
    chunk_id: str
    document_id: str | None = None
    title: str
    section: str
    content: str
    score: float
    source_type: SourceType = "internal_doc"
    url: str | None = None


class TraceStep(BaseModel):
    node: str
    label: str
    status: Literal["running", "completed", "skipped"] = "completed"
    latency_ms: int = 0
    detail: dict[str, Any] = Field(default_factory=dict)


class DocumentOut(BaseModel):
    id: str
    filename: str
    title: str
    source_group: Literal["corpus", "upload"]
    mime_type: str
    chunk_count: int
    char_count: int
    created_at: datetime


class ConflictItem(BaseModel):
    topic: str
    source_a: int
    title_a: str
    claim_a: str
    source_b: int
    title_b: str
    claim_b: str


class MessageOut(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[CitationItem] = Field(default_factory=list)
    conflicts: list[ConflictItem] = Field(default_factory=list)
    trace: list[TraceStep] = Field(default_factory=list)
    grounded: bool = True
    total_latency_ms: int = 0
    created_at: datetime


class ThreadSummaryOut(BaseModel):
    id: str
    title: str
    document_id: str | None = None
    updated_at: datetime
    message_count: int


class ThreadDetailOut(BaseModel):
    id: str
    title: str
    document_id: str | None = None
    created_at: datetime
    updated_at: datetime
    messages: list[MessageOut]


class BenchmarkTestCase(BaseModel):
    id: str
    category: str
    query: str
    passed: bool
    recall_at_5: float
    faithfulness: float
    latency_ms: int
    notes: str = ""


class StrategyBenchmark(BaseModel):
    id: str
    name: str
    description: str
    faithfulness: float
    recall_at_5: float
    refusal_accuracy: float
    p50_ttft_ms: float
    p95_ttft_ms: float
    p99_ttft_ms: float
    avg_cost_usd: float
    avg_tokens: int
    recommended_for: str
    tradeoff_note: str


class BenchmarkSummary(BaseModel):
    generated_at: str
    dataset_size: int
    naive_rag: dict[str, float]
    agentic_rag: dict[str, float]
    deltas: dict[str, float]
    ci_gate_passed: bool
    faithfulness_threshold: float
    p99_budget_ms: float = 1800.0
    strategies: list[StrategyBenchmark] = Field(default_factory=list)
    cases: list[BenchmarkTestCase] = Field(default_factory=list)


class CompareRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=2000)
    scope: DocScope = "all"


class CompareStrategyResult(BaseModel):
    strategy_id: str
    name: str
    answer: str
    grounded: bool
    citations: list[CitationItem] = Field(default_factory=list)
    conflicts: list[ConflictItem] = Field(default_factory=list)
    latency_ms: int
    estimated_tokens: int
    steps: int
    verdict: str


class CompareResponse(BaseModel):
    query: str
    results: list[CompareStrategyResult]


class EvalCaptureRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=1000)
    category: Literal["direct_lookup", "multi_hop", "ambiguous", "unanswerable"] = "direct_lookup"
    expected_doc: str | None = None
    expected_keywords: list[str] = Field(default_factory=list)
    should_refuse: bool = False


class EvalCaptureOut(BaseModel):
    id: str
    dataset_size: int
    added: bool

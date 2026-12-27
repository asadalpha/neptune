export type DocScope = "all" | "uploads";
export type SourceType = "internal_doc" | "web_search";

export interface CitationItem {
  index: number;
  chunk_id: string;
  document_id?: string | null;
  title: string;
  section: string;
  content: string;
  score: number;
  source_type: SourceType;
  url?: string | null;
}

export interface TraceStep {
  node: string;
  label: string;
  status: "running" | "completed" | "skipped";
  latency_ms: number;
  detail: Record<string, unknown>;
}

export interface ConflictItem {
  topic: string;
  source_a: number;
  title_a: string;
  claim_a: string;
  source_b: number;
  title_b: string;
  claim_b: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: CitationItem[];
  conflicts?: ConflictItem[];
  trace: TraceStep[];
  grounded: boolean;
  total_latency_ms: number;
  isStreaming?: boolean;
  liveStatusLabel?: string;
}

export interface ThreadSummary {
  id: string;
  title: string;
  document_id?: string | null;
  updated_at: string;
  message_count: number;
}

export interface ThreadDetail {
  id: string;
  title: string;
  document_id?: string | null;
  created_at: string;
  updated_at: string;
  messages: Array<{
    id: string;
    role: "user" | "assistant";
    content: string;
    citations: CitationItem[];
    conflicts?: ConflictItem[];
    trace: TraceStep[];
    grounded: boolean;
    total_latency_ms: number;
    created_at: string;
  }>;
}

export interface DocumentItem {
  id: string;
  filename: string;
  title: string;
  source_group: "corpus" | "upload";
  mime_type: string;
  chunk_count: number;
  char_count: number;
  created_at: string;
}

export interface BenchmarkTestCase {
  id: string;
  category: string;
  query: string;
  passed: boolean;
  recall_at_5: number;
  faithfulness: number;
  latency_ms: number;
  notes: string;
}

export interface StrategyBenchmark {
  id: string;
  name: string;
  description: string;
  faithfulness: number;
  recall_at_5: number;
  refusal_accuracy: number;
  p50_ttft_ms: number;
  p95_ttft_ms: number;
  p99_ttft_ms: number;
  avg_cost_usd: number;
  avg_tokens: number;
  recommended_for: string;
  tradeoff_note: string;
}

export interface BenchmarkSummary {
  generated_at: string;
  dataset_size: number;
  faithfulness_threshold: number;
  p99_budget_ms?: number;
  ci_gate_passed: boolean;
  naive_rag: {
    faithfulness: number;
    recall_at_5: number;
    refusal_accuracy: number;
    p50_ttft_ms?: number;
    p95_ttft_ms: number;
    p99_ttft_ms?: number;
    avg_cost_usd: number;
  };
  agentic_rag: {
    faithfulness: number;
    recall_at_5: number;
    refusal_accuracy: number;
    p50_ttft_ms?: number;
    p95_ttft_ms: number;
    p99_ttft_ms?: number;
    avg_cost_usd: number;
  };
  deltas: {
    faithfulness_lift: number;
    recall_at_5_lift: number;
    refusal_lift: number;
  };
  strategies?: StrategyBenchmark[];
  cases: BenchmarkTestCase[];
}

export interface CompareStrategyResult {
  strategy_id: string;
  name: string;
  answer: string;
  grounded: boolean;
  citations: CitationItem[];
  conflicts: ConflictItem[];
  latency_ms: number;
  estimated_tokens: number;
  steps: number;
  verdict: string;
}

export interface CompareResponse {
  query: string;
  results: CompareStrategyResult[];
}

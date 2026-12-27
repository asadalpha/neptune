"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Loader2, ShieldCheck, XCircle, Zap } from "lucide-react";
import { compareRagStrategies, fetchBenchmarks } from "@/lib/api";
import type { BenchmarkSummary, CompareStrategyResult } from "@/lib/types";
import { cn } from "@/lib/utils";

function formatPct(val: number): string {
  return `${(val * 100).toFixed(1)}%`;
}

type AdvisorGoal = "accuracy" | "balanced" | "latency" | "cost";

const ADVISOR_GOALS: Array<{ id: AdvisorGoal; label: string; winnerId: string }> = [
  { id: "accuracy", label: "Max Safety & Refusal", winnerId: "agentic_rag" },
  { id: "balanced", label: "Balanced Production SLA", winnerId: "hybrid_rerank" },
  { id: "latency", label: "Lowest p99 Latency", winnerId: "naive_dense" },
  { id: "cost", label: "Broad Unpruned Recall", winnerId: "long_context" },
];

const COMPARE_PRESETS = [
  {
    label: "Hallucination Trap",
    query: "What was the Q3 revenue of Acme Quantum Rockets in 1998?",
  },
  {
    label: "Runbook Conflict",
    query: "What is the edge cache TTL and database failover timeout in the runbook?",
  },
  {
    label: "Self-Correction",
    query: "Why does Neptune cap retries and how does it prevent hallucinations?",
  },
];

export function BenchmarksView() {
  const [data, setData] = useState<BenchmarkSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [advisorGoal, setAdvisorGoal] = useState<AdvisorGoal>("accuracy");

  const [labQuery, setLabQuery] = useState(COMPARE_PRESETS[0].query);
  const [labLoading, setLabLoading] = useState(false);
  const [labResults, setLabResults] = useState<CompareStrategyResult[] | null>(null);
  const [labError, setLabError] = useState<string | null>(null);

  useEffect(() => {
    fetchBenchmarks()
      .then(setData)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load benchmarks")
      );
  }, []);

  const runLiveCompare = async (q?: string) => {
    const target = (q ?? labQuery).trim();
    if (!target || labLoading) return;
    if (q) setLabQuery(q);
    setLabLoading(true);
    setLabError(null);
    try {
      const resp = await compareRagStrategies(target, "all");
      setLabResults(resp.results);
    } catch (err) {
      setLabError(err instanceof Error ? err.message : "Comparison failed");
    } finally {
      setLabLoading(false);
    }
  };

  if (error) {
    return (
      <div className="h-full rounded-[20px] border border-white/[0.07] bg-[#161616] p-8">
        <div className="rounded-2xl border border-white/[0.08] bg-[#121212] p-6">
          <h2 className="text-sm font-medium text-zinc-100">
            Evaluation Benchmarks Unavailable
          </h2>
          <p className="mt-1 text-xs text-zinc-400">{error}</p>
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="flex h-full items-center justify-center rounded-[20px] border border-white/[0.07] bg-[#161616] text-sm text-zinc-500">
        Loading latest evaluation artifact...
      </div>
    );
  }

  const categories = ["all", ...Array.from(new Set(data.cases.map((c) => c.category)))];
  const visibleCases =
    categoryFilter === "all"
      ? data.cases
      : data.cases.filter((c) => c.category === categoryFilter);
  const strategies = data.strategies ?? [];
  const recommendedWinnerId =
    ADVISOR_GOALS.find((g) => g.id === advisorGoal)?.winnerId ?? "agentic_rag";

  return (
    <div className="h-full overflow-y-auto rounded-[20px] border border-white/[0.07] bg-[#161616] px-7 py-8">
      <div className="mx-auto w-full max-w-[920px] space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[#FF3D00]">
              ARCHITECTURE &amp; EVAL WORKBENCH
            </span>
            <h1 className="mt-1 font-serif text-4xl tracking-tight text-white">
              System Benchmarks
            </h1>
            <p className="mt-1.5 text-sm text-zinc-400">
              {data.dataset_size}-case ablation comparing Naive Dense, Hybrid+Rerank, Long-Context, and Neptune Corrective RAG.
            </p>
          </div>
          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-medium",
              data.ci_gate_passed
                ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                : "border-[#FF3D00]/40 bg-[#FF3D00]/10 text-[#FF7A50]"
            )}
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            CI Gate {data.ci_gate_passed ? "Passed" : "Failed"} (&ge;{" "}
            {formatPct(data.faithfulness_threshold)})
          </span>
        </div>

        {/* Top KPI Bento */}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="rounded-2xl border border-white/[0.08] bg-[#121212] p-5">
            <span className="text-xs font-medium text-zinc-400">
              Groundedness Score
            </span>
            <div className="mt-2 flex items-baseline gap-2.5">
              <span className="font-sans text-[34px] font-semibold tracking-tight tabular-nums text-white">
                {formatPct(data.agentic_rag.faithfulness)}
              </span>
              {data.deltas.faithfulness_lift > 0 && (
                <span className="text-xs font-medium tabular-nums text-emerald-400">
                  +{formatPct(data.deltas.faithfulness_lift)}
                </span>
              )}
            </div>
            <div className="mt-3 flex items-center justify-between text-xs text-zinc-500">
              <span>Naive RAG baseline</span>
              <span className="tabular-nums text-zinc-300">
                {formatPct(data.naive_rag.faithfulness)}
              </span>
            </div>
            <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
              <div
                className="h-full rounded-full bg-emerald-400"
                style={{ width: `${Math.min(100, data.agentic_rag.faithfulness * 100)}%` }}
              />
            </div>
          </div>

          <div className="rounded-2xl border border-white/[0.08] bg-[#121212] p-5">
            <span className="text-xs font-medium text-zinc-400">
              Retrieval Recall@5
            </span>
            <div className="mt-2 flex items-baseline gap-2.5">
              <span className="font-sans text-[34px] font-semibold tracking-tight tabular-nums text-white">
                {formatPct(data.agentic_rag.recall_at_5)}
              </span>
              <span className="text-xs font-medium tabular-nums text-zinc-400">
                +{formatPct(Math.max(0, data.deltas.recall_at_5_lift))} lift
              </span>
            </div>
            <div className="mt-3 flex items-center justify-between text-xs text-zinc-500">
              <span>Hybrid RRF + Rerank</span>
              <span className="tabular-nums text-zinc-300">
                {formatPct(data.naive_rag.recall_at_5)} dense
              </span>
            </div>
            <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
              <div
                className="h-full rounded-full bg-[#FF3D00]"
                style={{ width: `${Math.min(100, data.agentic_rag.recall_at_5 * 100)}%` }}
              />
            </div>
          </div>

          <div className="rounded-2xl border border-white/[0.08] bg-[#121212] p-5">
            <span className="text-xs font-medium text-zinc-400">
              Unanswerable Refusal
            </span>
            <div className="mt-2 flex items-baseline gap-2.5">
              <span className="font-sans text-[34px] font-semibold tracking-tight tabular-nums text-white">
                {formatPct(data.agentic_rag.refusal_accuracy)}
              </span>
              <span className="text-xs font-medium tabular-nums text-emerald-400">
                vs. {formatPct(data.naive_rag.refusal_accuracy)} naive
              </span>
            </div>
            <div className="mt-3 space-y-1 text-xs text-zinc-400">
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">p50 / p95 / p99</span>
                <span className="font-medium tabular-nums text-zinc-200">
                  {(data.agentic_rag.p50_ttft_ms ?? data.agentic_rag.p95_ttft_ms).toFixed(0)} /{" "}
                  {data.agentic_rag.p95_ttft_ms.toFixed(0)} /{" "}
                  {(data.agentic_rag.p99_ttft_ms ?? data.agentic_rag.p95_ttft_ms).toFixed(0)} ms
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-zinc-500">Avg cost / query</span>
                <span className="font-medium tabular-nums text-zinc-200">
                  ${data.agentic_rag.avg_cost_usd.toFixed(4)}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* 4-Way RAG Architecture Decision Matrix */}
        {strategies.length > 0 && (
          <section className="rounded-2xl border border-white/[0.08] bg-[#121212] p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-medium text-zinc-100">
                  4-Way RAG Architecture Matrix
                </h2>
                <p className="mt-0.5 text-xs text-zinc-500">
                  Select your workload priority to highlight the best-fit architecture.
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {ADVISOR_GOALS.map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => setAdvisorGoal(g.id)}
                    className={cn(
                      "rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer",
                      advisorGoal === g.id
                        ? "border-[#FF3D00]/60 bg-[#FF3D00]/15 text-white"
                        : "border-white/[0.08] text-zinc-400 hover:text-zinc-200"
                    )}
                  >
                    {g.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {strategies.map((s) => {
                const isWinner = s.id === recommendedWinnerId;
                return (
                  <div
                    key={s.id}
                    className={cn(
                      "flex flex-col justify-between rounded-xl border p-4 transition-colors",
                      isWinner
                        ? "border-[#FF3D00]/50 bg-[#191311]"
                        : "border-white/[0.07] bg-[#151515]"
                    )}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <h3 className="text-sm font-semibold text-white">{s.name}</h3>
                        {isWinner && (
                          <span className="rounded-full bg-[#FF3D00] px-2 py-0.5 font-mono text-[9.5px] font-semibold uppercase tracking-wider text-white">
                            Recommended
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-zinc-400">
                        {s.description}
                      </p>

                      <div className="mt-3 grid grid-cols-4 gap-2 rounded-lg border border-white/[0.06] bg-black/30 p-2.5 text-center tabular-nums">
                        <div>
                          <div className="text-[10px] text-zinc-500">Faith</div>
                          <div className="text-xs font-semibold text-zinc-100">
                            {formatPct(s.faithfulness)}
                          </div>
                        </div>
                        <div>
                          <div className="text-[10px] text-zinc-500">Refusal</div>
                          <div className="text-xs font-semibold text-zinc-100">
                            {formatPct(s.refusal_accuracy)}
                          </div>
                        </div>
                        <div>
                          <div className="text-[10px] text-zinc-500">p99</div>
                          <div className="text-xs font-semibold text-zinc-100">
                            {s.p99_ttft_ms.toFixed(0)}ms
                          </div>
                        </div>
                        <div>
                          <div className="text-[10px] text-zinc-500">Tokens</div>
                          <div className="text-xs font-semibold text-zinc-100">
                            {s.avg_tokens}
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="mt-3 space-y-1 border-t border-white/[0.06] pt-2.5 text-[11.5px]">
                      <p className="text-zinc-300">
                        <span className="font-medium text-emerald-400">Best for:</span>{" "}
                        {s.recommended_for}
                      </p>
                      <p className="text-zinc-500">
                        <span className="font-medium text-zinc-400">Tradeoff:</span>{" "}
                        {s.tradeoff_note}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {/* Live Side-by-Side Architecture Comparison Lab */}
        <section className="rounded-2xl border border-white/[0.08] bg-[#121212] p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-medium text-zinc-100">
                Live Side-by-Side Architecture Lab
              </h2>
              <p className="mt-0.5 text-xs text-zinc-500">
                Run any question across all 4 RAG pipelines simultaneously to observe groundedness vs. hallucination risk.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {COMPARE_PRESETS.map((preset) => (
                <button
                  key={preset.label}
                  type="button"
                  onClick={() => void runLiveCompare(preset.query)}
                  className="rounded-full border border-white/10 px-2.5 py-1 text-[11px] text-zinc-300 transition-colors hover:border-[#FF3D00]/50 hover:text-white cursor-pointer"
                >
                  {preset.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <input
              value={labQuery}
              onChange={(e) => setLabQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void runLiveCompare();
              }}
              placeholder="Enter a question or trap query to compare architectures..."
              className="flex-1 rounded-xl border border-white/10 bg-[#0D0D0D] px-3.5 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-[#FF3D00]/50 focus:outline-none"
            />
            <button
              type="button"
              disabled={labLoading || !labQuery.trim()}
              onClick={() => void runLiveCompare()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#FF3D00] px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-[#FF511A] disabled:opacity-50 cursor-pointer"
            >
              {labLoading ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Zap className="h-3.5 w-3.5 fill-white" />
              )}
              <span>Compare All 4</span>
            </button>
          </div>

          {labError && <p className="mt-2 text-xs text-[#FF7A50]">{labError}</p>}

          {labResults && (
            <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
              {labResults.map((res) => (
                <div
                  key={res.strategy_id}
                  className={cn(
                    "flex flex-col justify-between rounded-xl border p-3.5",
                    res.strategy_id === "agentic_rag"
                      ? "border-emerald-500/35 bg-[#111714]"
                      : "border-white/[0.07] bg-[#151515]"
                  )}
                >
                  <div>
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-white">{res.name}</span>
                      <span
                        className={cn(
                          "rounded-full px-2 py-0.5 font-mono text-[10px] font-medium",
                          res.verdict === "Unverified Risk"
                            ? "bg-[#FF3D00]/20 text-[#FF7A50]"
                            : res.verdict.includes("Conflict")
                              ? "bg-amber-500/20 text-amber-300"
                              : "bg-emerald-500/15 text-emerald-300"
                        )}
                      >
                        {res.verdict}
                      </span>
                    </div>
                    <p className="max-h-[140px] overflow-y-auto whitespace-pre-wrap text-xs leading-relaxed text-zinc-300">
                      {res.answer}
                    </p>
                  </div>
                  <div className="mt-3 flex items-center justify-between border-t border-white/[0.06] pt-2 text-[11px] tabular-nums text-zinc-500">
                    <span>{res.latency_ms} ms</span>
                    <span>~{res.estimated_tokens} tokens</span>
                    <span>{res.citations.length} citations</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Golden Dataset Breakdown */}
        <section className="rounded-2xl border border-white/[0.08] bg-[#121212] p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-sm font-medium text-zinc-100">
              Golden Dataset ({visibleCases.length} of {data.dataset_size})
            </h2>
            <div className="flex flex-wrap gap-1.5">
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setCategoryFilter(cat)}
                  className={cn(
                    "rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer",
                    categoryFilter === cat
                      ? "border-white/25 bg-white/[0.08] text-white"
                      : "border-white/[0.07] text-zinc-400 hover:text-zinc-200"
                  )}
                >
                  {cat.replace("_", " ")}
                </button>
              ))}
            </div>
          </div>

          <div className="divide-y divide-white/[0.06]">
            {visibleCases.map((tc) => (
              <div
                key={tc.id}
                className="flex flex-col gap-2 py-3.5 first:pt-1 last:pb-0 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    {tc.passed ? (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5 shrink-0 text-[#FF3D00]" />
                    )}
                    <span className="font-mono text-[11px] text-zinc-400">{tc.id}</span>
                    <span className="rounded-full border border-white/10 px-2.5 py-0.5 text-[10.5px] font-medium text-zinc-400">
                      {tc.category.replace("_", " ")}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[13.5px] text-zinc-100">{tc.query}</p>
                  {tc.notes && (
                    <p className="mt-0.5 text-xs text-zinc-500">{tc.notes}</p>
                  )}
                </div>

                <div className="flex shrink-0 items-center gap-4 text-xs tabular-nums">
                  <span
                    className={cn(
                      "font-medium",
                      tc.faithfulness >= 0.85 ? "text-emerald-300" : "text-[#FF7A50]"
                    )}
                  >
                    {formatPct(tc.faithfulness)} faith
                  </span>
                  <span className="text-zinc-500">{tc.latency_ms} ms</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}

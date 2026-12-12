"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, ShieldCheck, XCircle } from "lucide-react";
import { fetchBenchmarks } from "@/lib/api";
import type { BenchmarkSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

function formatPct(val: number): string {
  return `${(val * 100).toFixed(1)}%`;
}

export function BenchmarksView() {
  const [data, setData] = useState<BenchmarkSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<string>("all");

  useEffect(() => {
    fetchBenchmarks()
      .then(setData)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load benchmarks")
      );
  }, []);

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

  return (
    <div className="h-full overflow-y-auto rounded-[20px] border border-white/[0.07] bg-[#161616] px-7 py-8">
      <div className="mx-auto w-full max-w-[880px]">
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[#FF3D00]">
              EVALUATION HARNESS
            </span>
            <h1 className="mt-1 font-serif text-4xl tracking-tight text-white">
              System Benchmarks
            </h1>
            <p className="mt-1.5 text-sm text-zinc-400">
              Verified against {data.dataset_size} curated golden cases comparing Naive RAG vs. Agentic RAG.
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

        {/* Bento Metrics Grid — Editorial Sans Tabular Figures */}
        <div className="mb-5 grid grid-cols-1 gap-3 md:grid-cols-3">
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

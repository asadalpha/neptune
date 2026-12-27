"use client";

import React from "react";
import {
  AlertTriangle,
  ArrowRight,
  ExternalLink,
  FileText,
  Globe,
  RotateCcw,
} from "lucide-react";
import { ScrollArea } from "@/components/ui/scroll-area";
import type { CitationItem, ConflictItem, TraceStep } from "@/lib/types";
import { cn } from "@/lib/utils";

export const STARTER_PROMPTS = [
  {
    id: "standard",
    tag: "RETRIEVAL",
    prompt: "How does Reciprocal Rank Fusion combine dense and sparse search?",
    orbStyle: "from-zinc-200 via-zinc-500 to-zinc-800",
  },
  {
    id: "conflict",
    tag: "CONFLICT CHECK",
    prompt: "What is the edge cache TTL and database failover timeout in the runbook?",
    orbStyle: "from-[#FF3D00]/80 via-amber-500/60 to-zinc-900",
  },
  {
    id: "refusal",
    tag: "REFUSAL GUARD",
    prompt: "What was the exact Q3 revenue of Acme Quantum Rockets in 1998?",
    orbStyle: "from-sky-200/80 via-slate-500 to-zinc-900",
  },
];

export type RightRailTab = "sources" | "prompts";

interface RightRailProps {
  activeTab: RightRailTab;
  onTabChange: (tab: RightRailTab) => void;
  onSelectPrompt: (prompt: string) => void;
  selectedCitation: CitationItem | null;
  allCitations: CitationItem[];
  onSelectCitation: (citation: CitationItem) => void;
  conflicts: ConflictItem[];
  latestTrace: TraceStep[];
}

export function RightRail({
  activeTab,
  onTabChange,
  onSelectPrompt,
  selectedCitation,
  allCitations,
  onSelectCitation,
  conflicts,
  latestTrace,
}: RightRailProps) {
  return (
    <aside className="hidden h-full w-[304px] shrink-0 flex-col rounded-[20px] border border-white/[0.07] bg-[#161616] p-3 lg:flex">
      {/* Top Segmented Pill Header */}
      <div className="mb-3 grid grid-cols-2 gap-1.5 rounded-full border border-white/[0.07] bg-[#101010] p-1">
        <button
          type="button"
          onClick={() => onTabChange("sources")}
          className={cn(
            "flex items-center justify-center gap-1.5 rounded-full py-2 font-mono text-[11px] font-medium uppercase tracking-[0.08em] transition-all cursor-pointer",
            activeTab === "sources"
              ? "border border-white/20 bg-gradient-to-br from-zinc-600/40 via-zinc-800/80 to-zinc-900 text-white shadow-inner"
              : "text-zinc-500 hover:text-zinc-300"
          )}
        >
          <RotateCcw className="h-3 w-3" />
          <span>SOURCES</span>
        </button>

        <button
          type="button"
          onClick={() => onTabChange("prompts")}
          className={cn(
            "flex items-center justify-center gap-1.5 rounded-full py-2 font-mono text-[11px] font-medium uppercase tracking-[0.08em] transition-all cursor-pointer",
            activeTab === "prompts"
              ? "border border-white/25 bg-[radial-gradient(ellipse_at_top,rgba(148,163,184,0.35),rgba(30,41,59,0.55),rgba(15,15,18,0.95))] text-white shadow-inner"
              : "text-zinc-500 hover:text-zinc-300"
          )}
        >
          <span>PROMPTS</span>
          <ArrowRight className="h-3 w-3" />
        </button>
      </div>

      {activeTab === "prompts" ? (
        <div className="flex min-h-0 flex-1 flex-col gap-2.5">
          {/* Top Full-Width Bento Prompt Card */}
          <button
            type="button"
            onClick={() => onSelectPrompt(STARTER_PROMPTS[0].prompt)}
            className="group flex flex-[1.2] flex-col justify-between rounded-2xl border border-white/[0.08] bg-[#121212] p-4 text-left transition-all hover:border-white/20 hover:bg-[#191919] cursor-pointer"
          >
            <div
              className={cn(
                "h-3.5 w-3.5 rounded-full bg-gradient-to-br opacity-85",
                STARTER_PROMPTS[0].orbStyle
              )}
            />
            <p className="text-[13.5px] leading-[1.45] text-zinc-200 group-hover:text-white">
              {STARTER_PROMPTS[0].prompt}
            </p>
            <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.12em] text-[#FF3D00]">
              {STARTER_PROMPTS[0].tag}
            </span>
          </button>

          {/* Bottom Two-Column Bento Cards */}
          <div className="grid min-h-0 flex-1 grid-cols-2 gap-2.5">
            {STARTER_PROMPTS.slice(1).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectPrompt(item.prompt)}
                className="group flex flex-col justify-between rounded-2xl border border-white/[0.08] bg-[#121212] p-3.5 text-left transition-all hover:border-white/20 hover:bg-[#191919] cursor-pointer"
              >
                <div
                  className={cn(
                    "h-3.5 w-3.5 rounded-full bg-gradient-to-br opacity-85",
                    item.orbStyle
                  )}
                />
                <p className="text-[12.5px] leading-[1.4] text-zinc-300 group-hover:text-white">
                  {item.prompt}
                </p>
                <span className="font-mono text-[9.5px] font-semibold uppercase tracking-[0.1em] text-[#FF3D00]">
                  {item.tag}
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col">
          {conflicts.length > 0 && (
            <div className="mb-2.5 rounded-2xl border border-[#FF3D00]/35 bg-[#1B1210] p-3">
              <div className="mb-1.5 flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-[0.1em] text-[#FF3D00]">
                <AlertTriangle className="h-3 w-3" />
                <span>{conflicts.length} Conflict(s) Detected</span>
              </div>
              <div className="space-y-1.5">
                {conflicts.slice(0, 2).map((cf, i) => (
                  <div
                    key={`${cf.topic}-${i}`}
                    className="rounded-lg border border-white/[0.06] bg-black/35 p-2 text-[11px] leading-snug text-zinc-300"
                  >
                    <span className="font-mono text-[10px] text-[#FF7A50]">
                      {cf.topic}
                    </span>
                    <div className="mt-0.5 text-zinc-200">
                      [{cf.source_a}] {cf.claim_a.split(" (", 1)[0]} vs [{cf.source_b}]{" "}
                      {cf.claim_b.split(" (", 1)[0]}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
          {selectedCitation ? (
            <>
              <div className="rounded-2xl border border-white/[0.08] bg-[#121212] p-4">
                <div className="mb-2.5 flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-[0.1em] text-[#FF3D00]">
                    {selectedCitation.source_type === "web_search" ? (
                      <Globe className="h-3 w-3" />
                    ) : (
                      <FileText className="h-3 w-3" />
                    )}
                    {selectedCitation.source_type === "web_search"
                      ? "WEB SOURCE"
                      : "INTERNAL DOC"}
                  </span>
                  <span className="font-mono text-[11px] text-emerald-400">
                    {(selectedCitation.score * 100).toFixed(1)}% match
                  </span>
                </div>

                <h3 className="text-[13.5px] font-medium leading-snug text-zinc-100">
                  {selectedCitation.title}
                </h3>
                <p className="mt-1 font-mono text-[11px] text-zinc-500">
                  {selectedCitation.section}
                </p>
              </div>

              <ScrollArea className="my-2.5 flex-1 rounded-2xl border border-white/[0.07] bg-[#101010] p-4">
                <p className="whitespace-pre-wrap text-[12.5px] leading-[1.65] text-zinc-200">
                  {selectedCitation.content}
                </p>
                {selectedCitation.url && (
                  <a
                    href={selectedCitation.url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-3 inline-flex items-center gap-1 font-mono text-[11px] text-[#FF3D00] hover:underline"
                  >
                    Open URL <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </ScrollArea>

              {allCitations.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {allCitations.map((c) => (
                    <button
                      key={c.chunk_id}
                      type="button"
                      onClick={() => onSelectCitation(c)}
                      className={cn(
                        "rounded-full border px-2.5 py-1 font-mono text-[11px] transition-colors cursor-pointer",
                        c.index === selectedCitation.index
                          ? "border-[#FF3D00]/60 bg-[#FF3D00]/15 text-white"
                          : "border-white/10 bg-[#121212] text-zinc-400 hover:text-zinc-100"
                      )}
                    >
                      [{c.index}]
                    </button>
                  ))}
                </div>
              )}
            </>
          ) : (
            <ScrollArea className="flex-1">
              {allCitations.length > 0 ? (
                <div className="space-y-2">
                  {allCitations.map((c) => (
                    <button
                      key={c.chunk_id}
                      type="button"
                      onClick={() => onSelectCitation(c)}
                      className="flex w-full flex-col gap-1.5 rounded-2xl border border-white/[0.08] bg-[#121212] p-3.5 text-left transition-colors hover:border-white/20 cursor-pointer"
                    >
                      <div className="flex items-center justify-between font-mono text-[10px]">
                        <span className="text-[#FF3D00]">CITATION [{c.index}]</span>
                        <span className="text-emerald-400">
                          {(c.score * 100).toFixed(0)}%
                        </span>
                      </div>
                      <p className="text-xs font-medium text-zinc-200">{c.title}</p>
                      <p className="line-clamp-2 text-[11.5px] text-zinc-400">
                        {c.content}
                      </p>
                    </button>
                  ))}
                </div>
              ) : latestTrace.length > 0 ? (
                <div className="space-y-2">
                  {latestTrace.map((s, idx) => (
                    <div
                      key={`${s.node}-${idx}`}
                      className="rounded-xl border border-white/[0.07] bg-[#121212] p-3"
                    >
                      <div className="flex items-center justify-between font-mono text-[10px]">
                        <span className="uppercase text-[#FF3D00]">{s.node}</span>
                        <span className="text-zinc-500">{s.latency_ms}ms</span>
                      </div>
                      <p className="mt-1 text-xs text-zinc-300">{s.label}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="flex h-full min-h-[240px] flex-col justify-between rounded-2xl border border-white/[0.07] bg-[#121212] p-4">
                  <div className="h-3.5 w-3.5 rounded-full bg-zinc-700" />
                  <p className="text-[12.5px] leading-relaxed text-zinc-400">
                    Click any inline citation badge <span className="font-mono text-zinc-200">[1]</span> inside an answer to verify its source paragraph and relevance score here.
                  </p>
                  <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#FF3D00]">
                    INSPECTOR
                  </span>
                </div>
              )}
            </ScrollArea>
          )}
        </div>
      )}
    </aside>
  );
}

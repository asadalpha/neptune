"use client";

import React, { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Loader2,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import type { TraceStep } from "@/lib/types";
import { cn } from "@/lib/utils";

interface ExecutionTracePillProps {
  trace: TraceStep[];
  isStreaming?: boolean;
  liveStatusLabel?: string;
  grounded: boolean;
  totalLatencyMs: number;
  conflictCount?: number;
}

export function ExecutionTracePill({
  trace,
  isStreaming = false,
  liveStatusLabel,
  grounded,
  totalLatencyMs,
  conflictCount = 0,
}: ExecutionTracePillProps) {
  const [open, setOpen] = useState(false);

  const hasRewrite = trace.some((step) => step.node === "rewrite");
  const totalSeconds = (totalLatencyMs / 1000).toFixed(2);

  let summaryText = liveStatusLabel || "Initializing Neptune...";
  if (!isStreaming) {
    if (!grounded) {
      summaryText = `Refused • ${trace.length} steps • ${totalSeconds}s`;
    } else if (conflictCount > 0) {
      summaryText = `Verified with ${conflictCount} conflict(s) • ${totalSeconds}s`;
    } else if (hasRewrite) {
      summaryText = `Self-corrected in ${totalSeconds}s • ${trace.length} steps • Grounded`;
    } else {
      summaryText = `Verified in ${totalSeconds}s • ${trace.length} steps • Grounded`;
    }
  }

  return (
    <Collapsible open={open} onOpenChange={setOpen} className="mb-3">
      <CollapsibleTrigger asChild>
        <motion.button
          layout
          type="button"
          className={cn(
            "inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs transition-colors cursor-pointer",
            isStreaming
              ? "border-[#FF3D00]/40 bg-[#FF3D00]/10 text-zinc-100"
              : grounded
                ? "border-white/[0.1] bg-[#101010] text-zinc-300 hover:border-white/25 hover:text-white"
                : "border-[#FF3D00]/30 bg-[#141010] text-zinc-200 hover:border-[#FF3D00]/50"
          )}
        >
          {isStreaming ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-[#FF3D00]" />
          ) : !grounded ? (
            <ShieldAlert className="h-3.5 w-3.5 text-[#FF3D00]" />
          ) : hasRewrite ? (
            <RefreshCw className="h-3.5 w-3.5 text-[#FF3D00]" />
          ) : (
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
          )}

          <span className="font-mono text-[11px] tracking-tight">{summaryText}</span>

          <ChevronDown
            className={cn(
              "h-3.5 w-3.5 text-zinc-500 transition-transform duration-200",
              open && "rotate-180"
            )}
          />
        </motion.button>
      </CollapsibleTrigger>

      <CollapsibleContent>
        <AnimatePresence initial={false}>
          {open && (
            <motion.div
              initial={{ opacity: 0, y: -4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.16 }}
              className="mt-2 rounded-2xl border border-white/[0.08] bg-[#101010] p-3.5"
            >
              <div className="mb-2.5 flex items-center justify-between font-mono text-[10px] uppercase tracking-[0.12em] text-zinc-500">
                <span className="text-[#FF3D00]">LangGraph Trace</span>
                <span>{trace.length} nodes</span>
              </div>

              <div className="relative space-y-2 border-l border-white/[0.08] pl-3">
                {trace.map((step, i) => {
                  const rewrittenQuery =
                    typeof step.detail?.rewritten_query === "string"
                      ? step.detail.rewritten_query
                      : null;
                  const passed = step.detail?.passed;
                  const total = step.detail?.total;

                  return (
                    <div
                      key={`${step.node}-${i}`}
                      className="relative flex flex-col gap-1 rounded-xl border border-white/[0.06] bg-[#151515] px-3 py-2"
                    >
                      <span
                        className={cn(
                          "absolute -left-[16.5px] top-3 h-2 w-2 rounded-full border border-[#101010]",
                          step.node === "rewrite" ? "bg-[#FF3D00]" : "bg-zinc-400"
                        )}
                      />
                      <div className="flex items-center justify-between gap-3">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#FF3D00]">
                            {step.node}
                          </span>
                          <span className="text-xs text-zinc-200">{step.label}</span>
                        </div>
                        <div className="flex items-center gap-2 font-mono text-[11px] text-zinc-500">
                          {typeof passed === "number" && typeof total === "number" && (
                            <span
                              className={cn(
                                "rounded-full px-2 py-0.5 text-[10px]",
                                passed >= 2
                                  ? "bg-emerald-500/10 text-emerald-300"
                                  : "bg-[#FF3D00]/15 text-[#FF7A50]"
                              )}
                            >
                              {passed}/{total} passed
                            </span>
                          )}
                          <span>{step.latency_ms}ms</span>
                        </div>
                      </div>
                      {rewrittenQuery && (
                        <div className="flex items-start gap-1.5 pt-0.5 text-[11px] text-zinc-400">
                          <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0 text-[#FF3D00]" />
                          <span className="font-mono">
                            Rewritten: &ldquo;{rewrittenQuery}&rdquo;
                          </span>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </CollapsibleContent>
    </Collapsible>
  );
}

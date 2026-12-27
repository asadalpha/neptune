"use client";

import React, { useEffect, useRef, useState } from "react";
import { BookmarkPlus, Check, Copy, FileText, Globe, Layers, Plus, X, Zap } from "lucide-react";
import { CitationDrawer } from "@/components/citation-drawer";
import { ExecutionTracePill } from "@/components/execution-trace-pill";
import { MarkdownAnswer } from "@/components/markdown-answer";
import { STARTER_PROMPTS } from "@/components/right-rail";
import type { ChatMessage, CitationItem, DocScope } from "@/lib/types";
import { cn } from "@/lib/utils";

interface ActiveDocumentContext {
  id: string;
  title: string;
  filename: string;
}

interface ChatWorkspaceProps {
  messages: ChatMessage[];
  isStreaming: boolean;
  scope: DocScope;
  onScopeChange: (scope: DocScope) => void;
  webFallbackEnabled: boolean;
  onWebFallbackChange: (enabled: boolean) => void;
  activeDocument: ActiveDocumentContext | null;
  onClearActiveDocument: () => void;
  onSendQuery: (query: string) => void;
  onUploadFile: (file: File) => Promise<void>;
  onInspectCitation: (citation: CitationItem, all: CitationItem[]) => void;
  onCaptureEval?: (msgIndex: number, assistantMsg: ChatMessage) => Promise<void>;
}

export function ChatWorkspace({
  messages,
  isStreaming,
  scope,
  onScopeChange,
  webFallbackEnabled,
  onWebFallbackChange,
  activeDocument,
  onClearActiveDocument,
  onSendQuery,
  onUploadFile,
  onInspectCitation,
  onCaptureEval,
}: ChatWorkspaceProps) {
  const [input, setInput] = useState("");
  const [focused, setFocused] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [savedEvalIds, setSavedEvalIds] = useState<Set<string>>(new Set());
  const [mobileCitation, setMobileCitation] = useState<{
    item: CitationItem;
    all: CitationItem[];
  } | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const lastMessageContent = messages[messages.length - 1]?.content;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, lastMessageContent]);

  const submit = () => {
    const trimmed = input.trim();
    if (!trimmed || isStreaming) return;
    setInput("");
    onSendQuery(trimmed);
  };

  const handleCitationClick = (item: CitationItem, all: CitationItem[]) => {
    onInspectCitation(item, all);
    if (typeof window !== "undefined" && window.innerWidth < 1024) {
      setMobileCitation({ item, all });
    }
  };

  const handleCopyAnswer = async (msgId: string, content: string) => {
    await navigator.clipboard.writeText(content);
    setCopiedId(msgId);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const isEmpty = messages.length === 0;

  return (
    <div
      className="relative flex h-full flex-col overflow-hidden rounded-[20px] border border-white/[0.07] bg-[#161616]"
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setDragging(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        const file = e.dataTransfer.files?.[0];
        if (file) void onUploadFile(file);
      }}
    >
      {dragging && (
        <div className="pointer-events-none absolute inset-3 z-40 flex items-center justify-center rounded-2xl border border-dashed border-[#FF3D00]/60 bg-[#0D0D0D]/90 backdrop-blur-sm">
          <div className="text-center">
            <p className="font-serif text-3xl text-white">Drop to open &amp; explain</p>
            <p className="mt-1 font-mono text-[11px] uppercase tracking-wider text-[#FF3D00]">
              PDF • MARKDOWN • TXT
            </p>
          </div>
        </div>
      )}

      {/* Main Message Area */}
      <div className="flex-1 overflow-y-auto px-6 pt-6 pb-4">
        {isEmpty ? (
          <div className="flex h-full flex-col justify-between">
            <div />
            <div className="mb-4 grid grid-cols-1 gap-2 lg:hidden">
              {STARTER_PROMPTS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSendQuery(item.prompt)}
                  className="rounded-xl border border-white/[0.08] bg-[#111111] p-3 text-left transition-colors hover:border-white/20 cursor-pointer"
                >
                  <span className="block font-mono text-[9.5px] uppercase tracking-[0.12em] text-[#FF3D00]">
                    {item.tag}
                  </span>
                  <span className="mt-1 block text-xs text-zinc-200">{item.prompt}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto w-full max-w-[740px] space-y-7 pb-4">
            {messages.map((msg, msgIdx) => (
              <div key={msg.id}>
                {msg.role === "user" ? (
                  <div className="flex justify-end">
                    <div className="max-w-[82%] rounded-2xl border border-white/[0.09] bg-[#0D0D0D] px-4 py-2.5 text-[14px] leading-relaxed text-zinc-100">
                      {msg.content}
                    </div>
                  </div>
                ) : (
                  <div>
                    <ExecutionTracePill
                      trace={msg.trace}
                      isStreaming={msg.isStreaming}
                      liveStatusLabel={msg.liveStatusLabel}
                      grounded={msg.grounded}
                      totalLatencyMs={msg.total_latency_ms}
                      conflictCount={msg.conflicts?.length ?? 0}
                    />

                    {msg.content ? (
                      <MarkdownAnswer
                        content={msg.content}
                        citations={msg.citations}
                        onSelectCitation={(item) =>
                          handleCitationClick(item, msg.citations)
                        }
                      />
                    ) : (
                      msg.isStreaming && (
                        <div className="h-5 w-36 animate-pulse rounded bg-white/[0.06]" />
                      )
                    )}

                    {!msg.isStreaming && msg.content && (
                      <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {msg.citations.map((c) => (
                            <button
                              key={c.chunk_id}
                              type="button"
                              onClick={() => handleCitationClick(c, msg.citations)}
                              className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.08] bg-[#101010] px-2.5 py-1 text-[11px] text-zinc-300 transition-colors hover:border-white/25 hover:text-white cursor-pointer"
                            >
                              <span className="font-mono text-[10px] text-[#FF3D00]">
                                [{c.index}]
                              </span>
                              <span className="max-w-[180px] truncate">{c.title}</span>
                            </button>
                          ))}
                        </div>

                        <div className="flex items-center gap-1.5">
                          {onCaptureEval && (
                            <button
                              type="button"
                              onClick={async () => {
                                await onCaptureEval(msgIdx, msg);
                                setSavedEvalIds((prev) => new Set(prev).add(msg.id));
                              }}
                              className="inline-flex items-center gap-1 rounded-full border border-white/[0.08] px-2.5 py-1 text-[11px] text-zinc-400 transition-colors hover:border-[#FF3D00]/40 hover:text-zinc-100 cursor-pointer"
                            >
                              {savedEvalIds.has(msg.id) ? (
                                <>
                                  <Check className="h-3 w-3 text-emerald-400" />
                                  <span className="text-emerald-400">Saved Eval</span>
                                </>
                              ) : (
                                <>
                                  <BookmarkPlus className="h-3 w-3" />
                                  <span>Save Eval</span>
                                </>
                              )}
                            </button>
                          )}

                          <button
                            type="button"
                            onClick={() => void handleCopyAnswer(msg.id, msg.content)}
                            className="inline-flex items-center gap-1 rounded-full border border-white/[0.08] px-2.5 py-1 text-[11px] text-zinc-400 transition-colors hover:border-white/20 hover:text-zinc-100 cursor-pointer"
                          >
                            {copiedId === msg.id ? (
                              <>
                                <Check className="h-3 w-3 text-emerald-400" />
                                <span className="text-emerald-400">Copied</span>
                              </>
                            ) : (
                              <>
                                <Copy className="h-3 w-3" />
                                <span>Copy</span>
                              </>
                            )}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Bottom Editorial Prompt Composer */}
      <div className="px-6 pt-2 pb-5">
        <div className="mx-auto w-full max-w-[740px]">
          {activeDocument && (
            <div className="mb-2.5 inline-flex items-center gap-2 rounded-full border border-[#FF3D00]/35 bg-[#121212] px-3 py-1 text-xs text-zinc-200">
              <FileText className="h-3.5 w-3.5 text-[#FF3D00]" />
              <span className="max-w-[280px] truncate">
                Thread focused on <strong className="font-medium text-white">{activeDocument.title}</strong>
              </span>
              <button
                type="button"
                onClick={onClearActiveDocument}
                aria-label="Clear document focus"
                className="rounded-full p-0.5 text-zinc-400 hover:bg-white/10 hover:text-white cursor-pointer"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          )}

          <div className="flex items-end justify-between gap-4">
            <div className="relative min-w-0 flex-1">
              {isEmpty && !input && !focused && (
                <div className="pointer-events-none select-none font-serif text-[34px] leading-[1.08] tracking-[-0.02em] text-zinc-100 sm:text-[44px]">
                  Ask your docs anything
                  <span className="animate-cursor text-zinc-300">_</span>
                </div>
              )}
              <textarea
                rows={isEmpty && !input ? 1 : 2}
                value={input}
                onFocus={() => setFocused(true)}
                onBlur={() => setFocused(false)}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    submit();
                  }
                }}
                placeholder={
                  isEmpty && !focused
                    ? ""
                    : activeDocument
                      ? `Ask anything about ${activeDocument.title}...`
                      : isEmpty
                        ? "Ask your docs anything..."
                        : "Ask a follow-up question..."
                }
                className={cn(
                  "w-full resize-none bg-transparent text-zinc-100 placeholder:text-zinc-500 focus:outline-none",
                  isEmpty && !input && !focused
                    ? "absolute inset-0 h-full opacity-0"
                    : isEmpty
                      ? "font-serif text-[30px] leading-[1.15] tracking-[-0.015em] sm:text-[36px]"
                      : "rounded-xl border border-white/[0.08] bg-[#111111] px-3.5 py-2.5 text-[14px] leading-relaxed"
                )}
              />
            </div>

            <button
              type="button"
              disabled={!input.trim() || isStreaming}
              onClick={submit}
              aria-label="Send query"
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#FF3D00] text-white shadow-[0_0_24px_rgba(255,61,0,0.3)] transition-all hover:scale-[1.03] hover:bg-[#FF511A] disabled:opacity-45 disabled:hover:scale-100 cursor-pointer"
            >
              <Zap className="h-4 w-4 fill-white" />
            </button>
          </div>

          <div className="mt-4 flex items-center gap-3 text-zinc-500">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.md,.markdown,.txt"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void onUploadFile(file);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              title="Upload PDF, Markdown, or TXT (opens its own thread & explains)"
              className="flex h-6 w-6 items-center justify-center rounded-full bg-white text-black transition-transform hover:scale-105 cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5 stroke-[2.5]" />
            </button>

            <span className="h-3.5 w-[1px] bg-white/15" />

            <button
              type="button"
              onClick={() => onScopeChange(scope === "all" ? "uploads" : "all")}
              title="Toggle retrieval scope"
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium transition-colors cursor-pointer",
                scope === "uploads"
                  ? "bg-white/10 text-zinc-100"
                  : "text-zinc-500 hover:text-zinc-300"
              )}
            >
              <Layers className="h-3.5 w-3.5" />
              <span>{scope === "all" ? "All Docs" : "Uploads"}</span>
            </button>

            <button
              type="button"
              onClick={() => onWebFallbackChange(!webFallbackEnabled)}
              title="Toggle web search fallback"
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium transition-colors cursor-pointer",
                webFallbackEnabled
                  ? "text-zinc-200 hover:text-white"
                  : "text-zinc-600 hover:text-zinc-400"
              )}
            >
              <Globe
                className={cn(
                  "h-3.5 w-3.5",
                  webFallbackEnabled ? "text-[#FF3D00]" : "text-zinc-600"
                )}
              />
              <span>{webFallbackEnabled ? "Web On" : "Web Off"}</span>
            </button>
          </div>
        </div>
      </div>

      <CitationDrawer
        citation={mobileCitation?.item ?? null}
        allCitations={mobileCitation?.all ?? []}
        onClose={() => setMobileCitation(null)}
        onSelectCitation={(item) =>
          setMobileCitation((prev) => (prev ? { ...prev, item } : null))
        }
      />
    </div>
  );
}

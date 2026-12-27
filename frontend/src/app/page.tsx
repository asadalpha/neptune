"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Loader2, Search, Sparkles } from "lucide-react";
import { BenchmarksView } from "@/components/benchmarks-view";
import { ChatWorkspace } from "@/components/chat-workspace";
import { KnowledgeBaseView } from "@/components/knowledge-base-view";
import { RightRail, type RightRailTab } from "@/components/right-rail";
import { type ActiveView, Sidebar } from "@/components/sidebar";
import {
  captureEvalCase,
  deleteDocument,
  deleteThread,
  fetchDocuments,
  fetchThread,
  fetchThreads,
  streamChat,
  uploadDocument,
} from "@/lib/api";
import type {
  ChatMessage,
  CitationItem,
  ConflictItem,
  DocScope,
  DocumentItem,
  ThreadSummary,
} from "@/lib/types";

interface ToastState {
  stage: "Parsing" | "Chunking" | "Indexed" | "Error";
  filename: string;
}

export default function HomePage() {
  const [collapsed, setCollapsed] = useState(false);
  const [activeView, setActiveView] = useState<ActiveView>("chat");
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [activeDocument, setActiveDocument] = useState<{
    id: string;
    title: string;
    filename: string;
  } | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [scope, setScope] = useState<DocScope>("all");
  const [webFallbackEnabled, setWebFallbackEnabled] = useState(true);
  const [isStreaming, setIsStreaming] = useState(false);
  const [toast, setToast] = useState<ToastState | null>(null);

  const [rightTab, setRightTab] = useState<RightRailTab>("prompts");
  const [selectedCitation, setSelectedCitation] = useState<CitationItem | null>(
    null
  );
  const [inspectorCitations, setInspectorCitations] = useState<CitationItem[]>(
    []
  );
  const [inspectorConflicts, setInspectorConflicts] = useState<ConflictItem[]>(
    []
  );
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState("");

  const refreshSidebarData = useCallback(async () => {
    try {
      const [threadList, docList] = await Promise.all([
        fetchThreads(),
        fetchDocuments(),
      ]);
      setThreads(threadList);
      setDocuments(docList);
    } catch {
      // Backend may still be booting
    }
  }, []);

  useEffect(() => {
    void refreshSidebarData();
  }, [refreshSidebarData]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((o) => !o);
      } else if (e.key === "Escape") {
        setCmdOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const handleSelectThread = async (threadId: string) => {
    setActiveView("chat");
    setActiveThreadId(threadId);
    const detail = await fetchThread(threadId);
    if (detail.document_id) {
      const matched = documents.find((d) => d.id === detail.document_id);
      setActiveDocument(
        matched
          ? { id: matched.id, title: matched.title, filename: matched.filename }
          : { id: detail.document_id, title: detail.title, filename: "" }
      );
    } else {
      setActiveDocument(null);
    }

    const loaded: ChatMessage[] = detail.messages.map((m) => ({
      id: m.id,
      role: m.role,
      content: m.content,
      citations: m.citations,
      conflicts: m.conflicts ?? [],
      trace: m.trace,
      grounded: m.grounded,
      total_latency_ms: m.total_latency_ms,
    }));
    setMessages(loaded);
    const lastAssistant = [...loaded]
      .reverse()
      .find((m) => m.role === "assistant");
    setInspectorCitations(lastAssistant?.citations ?? []);
    setInspectorConflicts(lastAssistant?.conflicts ?? []);
    setSelectedCitation(lastAssistant?.citations[0] ?? null);
  };

  const handleNewChat = () => {
    setActiveView("chat");
    setActiveThreadId(null);
    setActiveDocument(null);
    setMessages([]);
    setSelectedCitation(null);
    setInspectorCitations([]);
    setInspectorConflicts([]);
    setRightTab("prompts");
  };

  const handleDeleteThread = async (threadId: string) => {
    await deleteThread(threadId);
    if (activeThreadId === threadId) {
      handleNewChat();
    }
    await refreshSidebarData();
  };

  const runQuery = async (
    query: string,
    opts?: { threadId?: string | null; documentId?: string | null; scopeOverride?: DocScope }
  ) => {
    setActiveView("chat");
    const targetThreadId =
      opts && "threadId" in opts ? opts.threadId : activeThreadId;
    const targetDocId =
      opts && "documentId" in opts ? opts.documentId : activeDocument?.id ?? null;
    const targetScope = opts?.scopeOverride ?? scope;

    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now()}`;

    setMessages((prev) => [
      ...prev,
      {
        id: userMsgId,
        role: "user",
        content: query,
        citations: [],
        trace: [],
        grounded: true,
        total_latency_ms: 0,
      },
      {
        id: assistantMsgId,
        role: "assistant",
        content: "",
        citations: [],
        trace: [],
        grounded: true,
        total_latency_ms: 0,
        isStreaming: true,
        liveStatusLabel: "Starting Neptune pipeline...",
      },
    ]);

    setIsStreaming(true);

    try {
      await streamChat(
        {
          query,
          thread_id: targetThreadId,
          document_id: targetDocId,
          web_fallback_enabled: webFallbackEnabled,
          scope: targetScope,
        },
        {
          onThread: (tid) => {
            setActiveThreadId(tid);
          },
          onNodeStart: ({ label }) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, liveStatusLabel: label } : m
              )
            );
          },
          onNodeEnd: (step) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, trace: [...m.trace, step] }
                  : m
              )
            );
          },
          onCitations: (items) => {
            setInspectorCitations(items);
            setSelectedCitation(items[0] ?? null);
            if (items.length > 0) {
              setRightTab("sources");
            }
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, citations: items } : m
              )
            );
          },
          onConflicts: (items) => {
            setInspectorConflicts(items);
            if (items.length > 0) {
              setRightTab("sources");
            }
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId ? { ...m, conflicts: items } : m
              )
            );
          },
          onToken: (text) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? { ...m, content: m.content + text }
                  : m
              )
            );
          },
          onDone: (payload) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      isStreaming: false,
                      grounded: payload.grounded,
                      total_latency_ms: payload.total_latency_ms,
                    }
                  : m
              )
            );
          },
          onError: (message) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantMsgId
                  ? {
                      ...m,
                      isStreaming: false,
                      grounded: false,
                      content: `Pipeline error: ${message}`,
                    }
                  : m
              )
            );
          },
        }
      );
      await refreshSidebarData();
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to connect to backend";
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? {
                ...m,
                isStreaming: false,
                grounded: false,
                content: `Unable to stream response: ${msg}`,
              }
            : m
        )
      );
    } finally {
      setIsStreaming(false);
    }
  };

  const openDocumentExplainThread = async (doc: {
    id: string;
    title: string;
    filename: string;
    source_group?: "corpus" | "upload";
  }) => {
    const nextScope: DocScope =
      doc.source_group === "upload" ? "uploads" : "all";
    setActiveView("chat");
    setActiveThreadId(null);
    setMessages([]);
    setSelectedCitation(null);
    setInspectorCitations([]);
    setScope(nextScope);
    setActiveDocument({ id: doc.id, title: doc.title, filename: doc.filename });

    await runQuery(
      `Explain "${doc.title}" — summarize its structure, key concepts, and technical details.`,
      { threadId: null, documentId: doc.id, scopeOverride: nextScope }
    );
  };

  const handleUploadFile = async (file: File) => {
    setToast({ stage: "Parsing", filename: file.name });
    try {
      const timer = setTimeout(() => {
        setToast((prev) =>
          prev && prev.filename === file.name
            ? { ...prev, stage: "Chunking" }
            : prev
        );
      }, 250);
      const uploadedDoc = await uploadDocument(file);
      clearTimeout(timer);
      setToast({ stage: "Indexed", filename: file.name });
      await refreshSidebarData();
      setTimeout(() => setToast(null), 2200);

      // Automatically open a dedicated thread for the newly uploaded document and explain it
      await openDocumentExplainThread(uploadedDoc);
    } catch {
      setToast({ stage: "Error", filename: file.name });
      setTimeout(() => setToast(null), 3200);
    }
  };

  const handleDeleteDocument = async (docId: string) => {
    await deleteDocument(docId);
    if (activeDocument?.id === docId) {
      setActiveDocument(null);
    }
    await refreshSidebarData();
  };

  const latestAssistantTrace =
    [...messages].reverse().find((m) => m.role === "assistant")?.trace ?? [];

  const filteredDocs = documents.filter((d) =>
    d.title.toLowerCase().includes(cmdQuery.toLowerCase())
  );
  const filteredThreads = threads.filter((t) =>
    t.title.toLowerCase().includes(cmdQuery.toLowerCase())
  );

  return (
    <div className="flex h-screen w-screen gap-2 overflow-hidden bg-[#050505] p-2">
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((c) => !c)}
        activeView={activeView}
        onSelectView={setActiveView}
        threads={threads}
        activeThreadId={activeThreadId}
        onNewChat={handleNewChat}
        onSelectThread={(id) => void handleSelectThread(id)}
        onDeleteThread={(id) => void handleDeleteThread(id)}
      />

      <main className="min-w-0 flex-1">
        {activeView === "chat" && (
          <ChatWorkspace
            messages={messages}
            isStreaming={isStreaming}
            scope={scope}
            onScopeChange={setScope}
            webFallbackEnabled={webFallbackEnabled}
            onWebFallbackChange={setWebFallbackEnabled}
            activeDocument={activeDocument}
            onClearActiveDocument={() => setActiveDocument(null)}
            onSendQuery={(q) => void runQuery(q)}
            onUploadFile={handleUploadFile}
            onInspectCitation={(item, all) => {
              setInspectorCitations(all);
              setSelectedCitation(item);
              setRightTab("sources");
            }}
            onCaptureEval={async (msgIndex, assistantMsg) => {
              const prevUser = [...messages.slice(0, msgIndex)]
                .reverse()
                .find((m) => m.role === "user");
              if (!prevUser) return;
              const topCitation = assistantMsg.citations[0];
              const matchedDoc = topCitation?.document_id
                ? documents.find((d) => d.id === topCitation.document_id)
                : undefined;
              await captureEvalCase({
                query: prevUser.content,
                category: assistantMsg.grounded ? "direct_lookup" : "unanswerable",
                expected_doc: matchedDoc?.filename ?? null,
                expected_keywords: [],
                should_refuse: !assistantMsg.grounded,
              });
            }}
          />
        )}

        {activeView === "knowledge" && (
          <KnowledgeBaseView
            documents={documents}
            onUploadFile={handleUploadFile}
            onDeleteDocument={handleDeleteDocument}
            onExplainDocument={(doc) => void openDocumentExplainThread(doc)}
          />
        )}

        {activeView === "benchmarks" && <BenchmarksView />}
      </main>

      <RightRail
        activeTab={rightTab}
        onTabChange={setRightTab}
        onSelectPrompt={(p) => {
          setActiveDocument(null);
          void runQuery(p, { threadId: activeThreadId, documentId: null });
        }}
        selectedCitation={selectedCitation}
        allCitations={inspectorCitations}
        onSelectCitation={setSelectedCitation}
        conflicts={inspectorConflicts}
        latestTrace={latestAssistantTrace}
      />

      {toast && (
        <div className="fixed right-5 bottom-5 z-50 flex items-center gap-2.5 rounded-full border border-white/10 bg-[#121212] px-4 py-2 text-xs shadow-2xl">
          {toast.stage === "Indexed" ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          ) : (
            <Loader2 className="h-4 w-4 animate-spin text-[#FF3D00]" />
          )}
          <span className="font-mono text-zinc-200">{toast.stage}</span>
          <span className="max-w-[180px] truncate text-zinc-400">
            {toast.filename}
          </span>
        </div>
      )}

      {/* Command Palette (Cmd/Ctrl + K) */}
      {cmdOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 pt-24 backdrop-blur-[2px]"
          onClick={() => setCmdOpen(false)}
        >
          <div
            className="w-full max-w-[520px] overflow-hidden rounded-2xl border border-white/15 bg-[#121212] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2.5 border-b border-white/[0.08] px-4 py-3">
              <Search className="h-4 w-4 text-zinc-500" />
              <input
                autoFocus
                value={cmdQuery}
                onChange={(e) => setCmdQuery(e.target.value)}
                placeholder="Jump to thread, explain a document, or switch view..."
                className="w-full bg-transparent text-sm text-zinc-100 placeholder:text-zinc-500 focus:outline-none"
              />
            </div>
            <div className="max-h-[340px] space-y-3 overflow-y-auto p-3">
              <div className="flex gap-1.5">
                {(["chat", "knowledge", "benchmarks"] as const).map((v) => (
                  <button
                    key={v}
                    type="button"
                    onClick={() => {
                      setActiveView(v);
                      setCmdOpen(false);
                    }}
                    className="rounded-full border border-white/10 px-3 py-1 text-xs capitalize text-zinc-300 hover:border-white/30 hover:text-white cursor-pointer"
                  >
                    {v}
                  </button>
                ))}
              </div>

              {filteredDocs.length > 0 && (
                <div>
                  <div className="mb-1.5 px-2 font-mono text-[10px] uppercase tracking-wider text-[#FF3D00]">
                    Explain Document
                  </div>
                  {filteredDocs.slice(0, 5).map((doc) => (
                    <button
                      key={doc.id}
                      type="button"
                      onClick={() => {
                        setCmdOpen(false);
                        void openDocumentExplainThread(doc);
                      }}
                      className="flex w-full items-center justify-between rounded-xl px-2.5 py-2 text-left text-xs text-zinc-200 hover:bg-white/[0.06] cursor-pointer"
                    >
                      <span className="truncate">{doc.title}</span>
                      <Sparkles className="h-3.5 w-3.5 shrink-0 text-[#FF3D00]" />
                    </button>
                  ))}
                </div>
              )}

              {filteredThreads.length > 0 && (
                <div>
                  <div className="mb-1.5 px-2 font-mono text-[10px] uppercase tracking-wider text-zinc-500">
                    Recent Threads
                  </div>
                  {filteredThreads.slice(0, 5).map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => {
                        setCmdOpen(false);
                        void handleSelectThread(t.id);
                      }}
                      className="block w-full truncate rounded-xl px-2.5 py-2 text-left text-xs text-zinc-300 hover:bg-white/[0.06] cursor-pointer"
                    >
                      {t.title}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

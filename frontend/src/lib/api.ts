import type {
  BenchmarkSummary,
  CitationItem,
  CompareResponse,
  ConflictItem,
  DocScope,
  DocumentItem,
  ThreadDetail,
  ThreadSummary,
  TraceStep,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // ignore non-json errors
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function fetchThreads(): Promise<ThreadSummary[]> {
  return requestJson<ThreadSummary[]>("/api/threads");
}

export async function fetchThread(threadId: string): Promise<ThreadDetail> {
  return requestJson<ThreadDetail>(`/api/threads/${threadId}`);
}

export async function deleteThread(threadId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/threads/${threadId}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Failed to delete thread");
}

export async function fetchDocuments(): Promise<DocumentItem[]> {
  return requestJson<DocumentItem[]>("/api/documents");
}

export async function uploadDocument(file: File): Promise<DocumentItem> {
  const form = new FormData();
  form.append("file", file);
  return requestJson<DocumentItem>("/api/documents", {
    method: "POST",
    body: form,
  });
}

export async function deleteDocument(documentId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/documents/${documentId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error("Failed to delete document");
}

export async function fetchBenchmarks(): Promise<BenchmarkSummary> {
  return requestJson<BenchmarkSummary>("/api/benchmarks");
}

export async function compareRagStrategies(
  query: string,
  scope: DocScope = "all"
): Promise<CompareResponse> {
  return requestJson<CompareResponse>("/api/chat/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, scope }),
  });
}

export async function captureEvalCase(params: {
  query: string;
  category?: "direct_lookup" | "multi_hop" | "ambiguous" | "unanswerable";
  expected_doc?: string | null;
  expected_keywords?: string[];
  should_refuse?: boolean;
}): Promise<{ id: string; dataset_size: number; added: boolean }> {
  return requestJson("/api/evals/capture", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
}

export interface StreamCallbacks {
  onThread?: (threadId: string) => void;
  onNodeStart?: (payload: { node: string; label: string }) => void;
  onNodeEnd?: (step: TraceStep) => void;
  onCitations?: (items: CitationItem[]) => void;
  onConflicts?: (items: ConflictItem[]) => void;
  onToken?: (text: string) => void;
  onDone?: (payload: {
    thread_id: string;
    message_id: string;
    grounded: boolean;
    total_latency_ms: number;
    steps: number;
  }) => void;
  onError?: (message: string) => void;
}

export async function streamChat(
  params: {
    query: string;
    thread_id?: string | null;
    document_id?: string | null;
    web_fallback_enabled: boolean;
    scope: DocScope;
  },
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
    signal,
  });

  if (!res.ok || !res.body) {
    let msg = `Stream failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) msg = String(err.detail);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      if (!frame.trim()) continue;
      let eventName = "message";
      let dataRaw = "";

      for (const line of frame.split("\n")) {
        if (line.startsWith("event: ")) {
          eventName = line.slice(7).trim();
        } else if (line.startsWith("data: ")) {
          dataRaw += line.slice(6);
        }
      }

      if (!dataRaw) continue;
      const parsed = JSON.parse(dataRaw);

      switch (eventName) {
        case "thread":
          callbacks.onThread?.(parsed.thread_id);
          break;
        case "node_start":
          callbacks.onNodeStart?.(parsed);
          break;
        case "node_end":
          callbacks.onNodeEnd?.(parsed);
          break;
        case "citations":
          callbacks.onCitations?.(parsed.items ?? []);
          break;
        case "conflicts":
          callbacks.onConflicts?.(parsed.items ?? []);
          break;
        case "token":
          callbacks.onToken?.(parsed.text ?? "");
          break;
        case "done":
          callbacks.onDone?.(parsed);
          break;
        case "error":
          callbacks.onError?.(parsed.message ?? "Unknown pipeline error");
          break;
      }
    }
  }
}

"use client";

import React, { useRef, useState } from "react";
import { FileCode2, FileText, Sparkles, Trash2, UploadCloud } from "lucide-react";
import type { DocumentItem } from "@/lib/types";
import { cn } from "@/lib/utils";

interface KnowledgeBaseViewProps {
  documents: DocumentItem[];
  onUploadFile: (file: File) => Promise<void>;
  onDeleteDocument: (id: string) => Promise<void>;
  onExplainDocument: (doc: DocumentItem) => void;
}

export function KnowledgeBaseView({
  documents,
  onUploadFile,
  onDeleteDocument,
  onExplainDocument,
}: KnowledgeBaseViewProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);

  const uploads = documents.filter((d) => d.source_group === "upload");
  const corpus = documents.filter((d) => d.source_group === "corpus");

  const handleFiles = async (files: FileList | null) => {
    if (!files) return;
    for (const file of Array.from(files)) {
      await onUploadFile(file);
    }
  };

  return (
    <div className="h-full overflow-y-auto rounded-[20px] border border-white/[0.07] bg-[#161616] px-7 py-8">
      <div className="mx-auto w-full max-w-[840px]">
        <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-[#FF3D00]">
              INDEXED CORPUS
            </span>
            <h1 className="mt-1 font-serif text-4xl tracking-tight text-white">
              Knowledge Base
            </h1>
          </div>
          <span className="rounded-full border border-white/15 px-3.5 py-1 text-xs tabular-nums text-zinc-300">
            {documents.length} docs &bull;{" "}
            {documents.reduce((acc, d) => acc + d.chunk_count, 0)} chunks
          </span>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            void handleFiles(e.dataTransfer.files);
          }}
          onClick={() => inputRef.current?.click()}
          className={cn(
            "mb-7 flex cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed px-6 py-9 text-center transition-colors",
            dragging
              ? "border-[#FF3D00] bg-[#FF3D00]/[0.06]"
              : "border-white/15 bg-[#111111] hover:border-white/25 hover:bg-[#141414]"
          )}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".pdf,.md,.markdown,.txt"
            multiple
            className="hidden"
            onChange={(e) => void handleFiles(e.target.files)}
          />
          <UploadCloud className="mb-2.5 h-6 w-6 text-[#FF3D00]" />
          <p className="text-sm font-medium text-zinc-200">
            Drop PDF, Markdown, or TXT files here — opens a dedicated thread automatically
          </p>
          <p className="mt-1 text-xs text-zinc-500">
            Preserves headings, tables, and fenced code blocks
          </p>
        </div>

        <div className="space-y-5">
          <section className="rounded-2xl border border-white/[0.08] bg-[#121212] p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-medium text-zinc-100">
                My Uploads ({uploads.length})
              </h2>
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#FF3D00]">
                CUSTOM
              </span>
            </div>
            {uploads.length === 0 ? (
              <p className="text-xs text-zinc-500">No custom files uploaded yet.</p>
            ) : (
              <div className="divide-y divide-white/[0.06]">
                {uploads.map((doc) => (
                  <div
                    key={doc.id}
                    className="flex items-center justify-between gap-3 py-3 first:pt-1 last:pb-0"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <FileText className="h-4 w-4 shrink-0 text-[#FF3D00]" />
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-zinc-200">
                          {doc.title}
                        </p>
                        <p className="truncate text-xs tabular-nums text-zinc-500">
                          {doc.filename} &bull; {doc.chunk_count} chunks
                        </p>
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        type="button"
                        onClick={() => onExplainDocument(doc)}
                        className="inline-flex items-center gap-1.5 rounded-full border border-white/15 px-3 py-1 text-xs font-medium text-zinc-200 transition-colors hover:border-[#FF3D00]/60 hover:text-white cursor-pointer"
                      >
                        <Sparkles className="h-3 w-3 text-[#FF3D00]" />
                        Explain
                      </button>
                      <button
                        type="button"
                        onClick={() => void onDeleteDocument(doc.id)}
                        aria-label={`Delete ${doc.filename}`}
                        className="rounded-lg p-1.5 text-zinc-500 transition-colors hover:bg-white/[0.06] hover:text-[#FF3D00] cursor-pointer"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-white/[0.08] bg-[#121212] p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-medium text-zinc-100">
                Pre-loaded Corpus ({corpus.length})
              </h2>
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-zinc-500">
                SEEDED
              </span>
            </div>
            <div className="divide-y divide-white/[0.06]">
              {corpus.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-3 py-3 first:pt-1 last:pb-0"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <FileCode2 className="h-4 w-4 shrink-0 text-zinc-400" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-zinc-200">
                        {doc.title}
                      </p>
                      <p className="truncate text-xs tabular-nums text-zinc-500">
                        {doc.filename} &bull; {doc.chunk_count} chunks
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onExplainDocument(doc)}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-white/15 px-3 py-1 text-xs font-medium text-zinc-300 transition-colors hover:border-white/35 hover:text-white cursor-pointer"
                  >
                    <Sparkles className="h-3 w-3 text-[#FF3D00]" />
                    Explain
                  </button>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

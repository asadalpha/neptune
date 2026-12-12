"use client";

import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Check, Copy } from "lucide-react";
import type { CitationItem } from "@/lib/types";

interface MarkdownAnswerProps {
  content: string;
  citations: CitationItem[];
  onSelectCitation: (citation: CitationItem) => void;
}

function CodeBlock({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  const [copied, setCopied] = useState(false);
  const codeText = String(children).replace(/\n$/, "");
  const lang = className?.replace("language-", "") || "text";

  const handleCopy = async () => {
    await navigator.clipboard.writeText(codeText);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-white/[0.08] bg-[#0D0D0D]">
      <div className="flex items-center justify-between border-b border-white/[0.06] bg-white/[0.02] px-3.5 py-1.5">
        <span className="font-mono text-[10.5px] uppercase tracking-wider text-zinc-500">
          {lang}
        </span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[10.5px] text-zinc-400 transition-colors hover:bg-white/[0.06] hover:text-zinc-100 cursor-pointer"
        >
          {copied ? (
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
      <pre className="overflow-x-auto p-3.5 text-[12.5px] leading-relaxed font-mono text-zinc-200">
        <code>{codeText}</code>
      </pre>
    </div>
  );
}

export function MarkdownAnswer({
  content,
  citations,
  onSelectCitation,
}: MarkdownAnswerProps) {
  const processed = content.replace(/\[(\d+)\]/g, (_, num) => {
    return `[[${num}]](#citation-${num})`;
  });

  const citationMap = new Map<number, CitationItem>();
  for (const c of citations) {
    citationMap.set(c.index, c);
  }

  return (
    <div className="text-[14.5px] leading-[1.72] text-zinc-200">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          p: ({ children }) => <p className="mb-3 last:mb-0">{children}</p>,
          ul: ({ children }) => (
            <ul className="mb-3 list-disc space-y-1.5 pl-5 text-zinc-200 last:mb-0">
              {children}
            </ul>
          ),
          ol: ({ children }) => (
            <ol className="mb-3 list-decimal space-y-1.5 pl-5 text-zinc-200 last:mb-0">
              {children}
            </ol>
          ),
          li: ({ children }) => <li className="leading-[1.68]">{children}</li>,
          h2: ({ children }) => (
            <h2 className="mt-5 mb-2 font-serif text-xl text-white">{children}</h2>
          ),
          h3: ({ children }) => (
            <h3 className="mt-4 mb-1.5 text-sm font-semibold text-zinc-100">{children}</h3>
          ),
          strong: ({ children }) => (
            <strong className="font-semibold text-white">{children}</strong>
          ),
          code: ({ className, children, ...props }) => {
            const isBlock =
              Boolean(className?.startsWith("language-")) ||
              String(children).includes("\n");
            if (isBlock) {
              return <CodeBlock className={className}>{children}</CodeBlock>;
            }
            return (
              <code
                className="rounded bg-white/[0.08] px-1.5 py-0.5 font-mono text-[12.5px] text-zinc-100"
                {...props}
              >
                {children}
              </code>
            );
          },
          a: ({ href, children }) => {
            if (href?.startsWith("#citation-")) {
              const num = Number(href.replace("#citation-", ""));
              const item = citationMap.get(num);
              if (item) {
                return (
                  <button
                    type="button"
                    onClick={() => onSelectCitation(item)}
                    title={`${item.title} — ${item.section}`}
                    className="mx-0.5 inline-flex -translate-y-[1px] items-center rounded-full border border-[#FF3D00]/45 bg-[#FF3D00]/15 px-1.5 py-0 font-mono text-[10.5px] font-medium text-[#FF7A50] transition-colors hover:border-[#FF3D00] hover:bg-[#FF3D00]/25 hover:text-white cursor-pointer"
                  >
                    {num}
                  </button>
                );
              }
            }
            return (
              <a
                href={href}
                target="_blank"
                rel="noreferrer"
                className="text-zinc-100 underline decoration-[#FF3D00]/60 underline-offset-4 hover:text-[#FF3D00]"
              >
                {children}
              </a>
            );
          },
        }}
      >
        {processed}
      </ReactMarkdown>
    </div>
  );
}

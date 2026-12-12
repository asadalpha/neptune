"use client";

import React from "react";
import { ChevronLeft, ChevronRight, ExternalLink, FileText, Globe } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "@/components/ui/sheet";
import type { CitationItem } from "@/lib/types";

interface CitationDrawerProps {
  citation: CitationItem | null;
  allCitations: CitationItem[];
  onClose: () => void;
  onSelectCitation: (citation: CitationItem) => void;
}

export function CitationDrawer({
  citation,
  allCitations,
  onClose,
  onSelectCitation,
}: CitationDrawerProps) {
  const currentIndex = citation
    ? allCitations.findIndex((c) => c.index === citation.index)
    : -1;

  const prevCitation = currentIndex > 0 ? allCitations[currentIndex - 1] : null;
  const nextCitation =
    currentIndex >= 0 && currentIndex < allCitations.length - 1
      ? allCitations[currentIndex + 1]
      : null;

  return (
    <Sheet open={Boolean(citation)} onOpenChange={(open) => !open && onClose()}>
      <SheetContent>
        {citation && (
          <>
            <div className="pr-8">
              <div className="flex items-center gap-2">
                <Badge
                  variant={citation.source_type === "web_search" ? "sky" : "emerald"}
                  className="font-mono"
                >
                  {citation.source_type === "web_search" ? (
                    <>
                      <Globe className="h-3 w-3" />
                      Web Search
                    </>
                  ) : (
                    <>
                      <FileText className="h-3 w-3" />
                      Internal Doc
                    </>
                  )}
                </Badge>
                <span className="font-mono text-xs text-zinc-400">
                  Citation [{citation.index}]
                </span>
              </div>
              <SheetTitle className="mt-3 text-base leading-snug text-zinc-100">
                {citation.title}
              </SheetTitle>
              <SheetDescription className="mt-1 font-mono text-[11.5px] text-zinc-400">
                {citation.section}
              </SheetDescription>
            </div>

            <div className="my-4 flex items-center justify-between rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2">
              <span className="text-xs text-zinc-400">Rerank Relevance Score</span>
              <span className="font-mono text-xs font-medium text-emerald-300">
                {(citation.score * 100).toFixed(1)}%
              </span>
            </div>

            <Separator />

            <ScrollArea className="my-4 flex-1 pr-3">
              <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/[0.04] p-4">
                <p className="whitespace-pre-wrap text-[13.5px] leading-relaxed text-zinc-200">
                  {citation.content}
                </p>
              </div>
              {citation.url && (
                <a
                  href={citation.url}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-3 inline-flex items-center gap-1.5 text-xs text-sky-400 hover:text-sky-300"
                >
                  <span>Open source URL</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </ScrollArea>

            {allCitations.length > 1 && (
              <div className="flex items-center justify-between border-t border-white/[0.08] pt-3">
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={!prevCitation}
                  onClick={() => prevCitation && onSelectCitation(prevCitation)}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Prev [{prevCitation?.index ?? "-"}]
                </Button>
                <span className="font-mono text-[11px] text-zinc-500">
                  {currentIndex + 1} / {allCitations.length}
                </span>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={!nextCitation}
                  onClick={() => nextCitation && onSelectCitation(nextCitation)}
                >
                  Next [{nextCitation?.index ?? "-"}]
                  <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            )}
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

"use client";

import React from "react";
import {
  BarChart3,
  BookOpen,
  Home,
  PanelLeft,
  Trash2,
  Zap,
} from "lucide-react";
import { ScrollArea } from "@/components/ui/scroll-area";
import type { ThreadSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

export type ActiveView = "chat" | "knowledge" | "benchmarks";

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  activeView: ActiveView;
  onSelectView: (view: ActiveView) => void;
  threads: ThreadSummary[];
  activeThreadId: string | null;
  onNewChat: () => void;
  onSelectThread: (threadId: string) => void;
  onDeleteThread: (threadId: string) => void;
}

function NeptuneMark() {
  return (
    <svg
      width="24"
      height="16"
      viewBox="0 0 28 18"
      fill="none"
      aria-label="Neptune"
      className="shrink-0"
    >
      <ellipse cx="14" cy="9" rx="12.5" ry="7.5" stroke="#FF3D00" strokeWidth="1.3" />
      <ellipse cx="14" cy="9" rx="8.5" ry="5" stroke="#FF3D00" strokeWidth="1.2" />
      <ellipse cx="14" cy="9" rx="4.5" ry="2.5" stroke="#FF3D00" strokeWidth="1.2" />
    </svg>
  );
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  activeView,
  onSelectView,
  threads,
  activeThreadId,
  onNewChat,
  onSelectThread,
  onDeleteThread,
}: SidebarProps) {
  const navItems: Array<{ id: ActiveView; label: string; icon: React.ReactNode }> = [
    { id: "chat", label: "Home", icon: <Home className="h-4 w-4 shrink-0" /> },
    {
      id: "knowledge",
      label: "Knowledge",
      icon: <BookOpen className="h-4 w-4 shrink-0" />,
    },
    {
      id: "benchmarks",
      label: "Benchmarks",
      icon: <BarChart3 className="h-4 w-4 shrink-0" />,
    },
  ];

  return (
    <aside
      className={cn(
        "flex h-full shrink-0 flex-col rounded-[20px] border border-white/[0.07] bg-[#161616] p-3 transition-all duration-200",
        collapsed ? "w-[68px]" : "w-[216px]"
      )}
    >
      {/* Top Logo & Collapse */}
      <div className="mb-4 flex items-center justify-between px-1 pt-0.5">
        {!collapsed && <NeptuneMark />}
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label="Toggle sidebar"
          className={cn(
            "flex h-7 w-7 items-center justify-center rounded-lg text-zinc-400 transition-colors hover:bg-white/[0.06] hover:text-zinc-100 cursor-pointer",
            collapsed && "mx-auto"
          )}
        >
          <PanelLeft className="h-4 w-4" />
        </button>
      </div>

      {/* NEW Action Pill */}
      <button
        type="button"
        onClick={onNewChat}
        className={cn(
          "mb-5 flex items-center justify-between rounded-xl border border-white/[0.06] bg-[#0B0B0B] px-3.5 py-2.5 text-[11px] font-semibold tracking-[0.08em] text-zinc-100 transition-colors hover:border-white/15 hover:bg-black cursor-pointer",
          collapsed && "justify-center px-0"
        )}
      >
        {!collapsed && <span>NEW</span>}
        <Zap className="h-3.5 w-3.5 fill-[#FF3D00] text-[#FF3D00]" />
      </button>

      {/* Primary Navigation */}
      <nav className="space-y-1.5">
        {navItems.map((item) => {
          const isActive = activeView === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectView(item.id)}
              className={cn(
                "flex w-full items-center gap-3 px-3.5 py-2.5 text-[13px] font-medium transition-all cursor-pointer",
                isActive
                  ? "rounded-full border border-white/25 bg-transparent text-white"
                  : "rounded-full border border-transparent text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200",
                collapsed && "justify-center px-0"
              )}
            >
              {item.icon}
              {!collapsed && <span>{item.label}</span>}
            </button>
          );
        })}
      </nav>

      {/* Bottom History Section */}
      {!collapsed && (
        <div className="mt-auto flex min-h-0 flex-col pt-4">
          <div className="mb-2 px-1 font-mono text-[10px] font-semibold uppercase tracking-[0.12em] text-[#FF3D00]">
            TODAY
          </div>
          <ScrollArea className="max-h-[240px]">
            {threads.length === 0 ? (
              <div className="rounded-xl border border-white/[0.07] bg-[#111111] p-3 text-[12px] leading-relaxed text-zinc-500">
                Your verified research threads will appear here.
              </div>
            ) : (
              <div className="space-y-2 pr-1">
                {threads.map((thread) => {
                  const isActive =
                    activeView === "chat" && activeThreadId === thread.id;
                  return (
                    <div
                      key={thread.id}
                      className={cn(
                        "group relative rounded-xl border p-3 transition-colors",
                        isActive
                          ? "border-white/25 bg-[#1D1D1D] text-zinc-100"
                          : "border-white/[0.07] bg-[#111111] text-zinc-300 hover:border-white/15 hover:bg-[#191919]"
                      )}
                    >
                      <button
                        type="button"
                        onClick={() => onSelectThread(thread.id)}
                        className="line-clamp-3 w-full pr-4 text-left text-[12px] leading-[1.45] cursor-pointer"
                      >
                        {thread.title}
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteThread(thread.id);
                        }}
                        aria-label="Delete thread"
                        className="absolute top-2.5 right-2 rounded p-1 text-zinc-500 opacity-0 transition-opacity hover:text-[#FF3D00] group-hover:opacity-100 cursor-pointer"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </ScrollArea>
        </div>
      )}
    </aside>
  );
}

import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

interface ContextPanelProps {
  title: string;
  children: React.ReactNode;
}

export function ContextPanel({ title, children }: ContextPanelProps) {
  const [collapsed, setCollapsed] = useState(false);

  return (
    <aside
      className={cn(
        "shrink-0 bg-[var(--color-bg-primary)] border-r border-[var(--color-border)] transition-all duration-200 flex flex-col",
        collapsed ? "w-0 overflow-hidden" : "w-60",
      )}
    >
      <div className="flex items-center justify-between px-4 h-12 border-b border-[var(--color-border)]">
        <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-secondary)]">
          {title}
        </span>
        <button
          type="button"
          onClick={() => setCollapsed(!collapsed)}
          className="text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]"
        >
          {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>
      </div>
      <div className="flex-1 overflow-y-auto p-3 space-y-2">{children}</div>
    </aside>
  );
}

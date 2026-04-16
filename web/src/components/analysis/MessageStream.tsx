import { useEffect, useRef } from "react";
import { useAnalysisStore } from "@/stores/analysisStore";
import { cn } from "@/lib/utils";

const TEAM_COLORS: Record<string, string> = {
  analysts: "border-l-[var(--color-accent-blue)]",
  researchers: "border-l-[var(--color-accent-purple)]",
  trader: "border-l-[var(--color-accent-green)]",
  risk: "border-l-[var(--color-accent-yellow)]",
  portfolio: "border-l-[var(--color-accent-red)]",
  system: "border-l-[var(--color-text-muted)]",
};

export function MessageStream() {
  const messages = useAnalysisStore((s) => s.messages);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  if (messages.length === 0) {
    return (
      <div className="flex-1 flex items-center justify-center text-[var(--color-text-muted)]">
        Waiting for agent messages... 等待代理消息...
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-3">
      {messages.map((msg) => (
        <div
          key={msg.id}
          className={cn(
            "border-l-2 pl-3 py-2",
            TEAM_COLORS[msg.team] || TEAM_COLORS.system,
          )}
        >
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-semibold text-[var(--color-accent-blue)]">
              {msg.agent}
            </span>
            <span className="text-xs text-[var(--color-text-muted)]">
              {new Date(msg.timestamp).toLocaleTimeString()}
            </span>
          </div>
          <p className="text-sm text-[var(--color-text-secondary)] whitespace-pre-wrap leading-relaxed">
            {msg.content.length > 500
              ? msg.content.slice(0, 500) + "..."
              : msg.content}
          </p>
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  );
}

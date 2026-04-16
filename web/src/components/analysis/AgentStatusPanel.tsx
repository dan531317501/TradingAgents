import { useAnalysisStore } from "@/stores/analysisStore";
import { cn } from "@/lib/utils";

const AGENT_LABELS: Record<string, string> = {
  market: "Market Analyst",
  sentiment: "Sentiment Analyst",
  news: "News Analyst",
  fundamentals: "Fundamentals Analyst",
  bull_researcher: "Bull Researcher",
  bear_researcher: "Bear Researcher",
  trader: "Trader",
  risk: "Risk Manager",
  portfolio: "Portfolio Manager",
};

const STATUS_STYLES = {
  pending: "bg-[var(--color-text-muted)]",
  running: "bg-[var(--color-accent-blue)] animate-pulse",
  complete: "bg-[var(--color-accent-green)]",
};

export function AgentStatusPanel() {
  const agentStatuses = useAnalysisStore((s) => s.agentStatuses);

  return (
    <div className="space-y-2">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-secondary)] mb-3">
        Agent Status
      </h3>
      {agentStatuses.map((agent) => (
        <div
          key={agent.agent}
          className="flex items-center gap-3 px-3 py-2 rounded-md bg-[var(--color-bg-secondary)] border border-[var(--color-border)]"
        >
          <div
            className={cn("w-2 h-2 rounded-full", STATUS_STYLES[agent.status])}
          />
          <span
            className={cn(
              "text-sm flex-1",
              agent.status === "complete"
                ? "text-[var(--color-text-primary)]"
                : "text-[var(--color-text-secondary)]",
            )}
          >
            {AGENT_LABELS[agent.agent] || agent.agent}
          </span>
          <span className="text-xs text-[var(--color-text-muted)] capitalize">
            {agent.status}
          </span>
        </div>
      ))}
    </div>
  );
}

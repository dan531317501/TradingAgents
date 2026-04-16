import { useAnalysisStore } from "@/stores/analysisStore";
import { cn } from "@/lib/utils";

const AGENT_LABELS: Record<string, string> = {
  market: "Market Analyst 市场分析师",
  sentiment: "Sentiment Analyst 情绪分析师",
  news: "News Analyst 新闻分析师",
  fundamentals: "Fundamentals Analyst 基本面分析师",
  bull_researcher: "Bull Researcher 多头研究员",
  bear_researcher: "Bear Researcher 空头研究员",
  trader: "Trader 交易员",
  risk: "Risk Manager 风控经理",
  portfolio: "Portfolio Manager 组合经理",
};

const STATUS_LABELS: Record<string, string> = {
  pending: "Pending 等待中",
  running: "Running 运行中",
  complete: "Complete 已完成",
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
        Agent Status 代理状态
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
          <span className="text-xs text-[var(--color-text-muted)]">
            {STATUS_LABELS[agent.status] ?? agent.status}
          </span>
        </div>
      ))}
    </div>
  );
}

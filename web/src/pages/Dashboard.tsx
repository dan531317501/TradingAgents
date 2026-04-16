import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Activity, CheckCircle, BarChart3 } from "lucide-react";
import { ContextPanel } from "@/components/layout/ContextPanel";
import { MessageStream } from "@/components/analysis/MessageStream";
import { AgentStatusPanel } from "@/components/analysis/AgentStatusPanel";
import { StatsBar } from "@/components/analysis/StatsBar";
import { useAnalysisStore } from "@/stores/analysisStore";
import { useAnalysisWebSocket } from "@/hooks/useWebSocket";
import * as api from "@/api/analyses";
import { cn } from "@/lib/utils";

export default function Dashboard() {
  const navigate = useNavigate();
  const { analyses, stats, activeAnalysisId, setAnalyses, setStats, setActiveAnalysis, resetStream } =
    useAnalysisStore();

  useAnalysisWebSocket(activeAnalysisId);

  useEffect(() => {
    void api.getStats().then(setStats);
    void api.listAnalyses({ per_page: 10 }).then((res) => {
      setAnalyses(res.items);
      const running = res.items.find((a) => a.status === "running");
      if (running && !useAnalysisStore.getState().activeAnalysisId) {
        resetStream();
        setActiveAnalysis(running.id);
      }
    });
  }, [setAnalyses, setStats, setActiveAnalysis, resetStream]);

  const runningTasks = analyses.filter((a) => a.status === "running" || a.status === "pending");
  const recentCompleted = analyses.filter((a) => a.status === "completed").slice(0, 5);

  const statCards = [
    { label: "Active Tasks 活跃任务", value: stats?.running || 0, icon: Activity, color: "text-[var(--color-accent-blue)]" },
    { label: "Completed 已完成", value: stats?.completed || 0, icon: CheckCircle, color: "text-[var(--color-accent-green)]" },
    { label: "Success Rate 成功率", value: `${((stats?.success_rate || 0) * 100).toFixed(0)}%`, icon: BarChart3, color: "text-[var(--color-accent-purple)]" },
  ];

  return (
    <>
      <ContextPanel title="Running Tasks 运行中的任务">
        {runningTasks.length === 0 ? (
          <p className="text-xs text-[var(--color-text-muted)] p-2">No active tasks 暂无活跃任务</p>
        ) : (
          runningTasks.map((task) => (
            <button
              type="button"
              key={task.id}
              onClick={() => { resetStream(); setActiveAnalysis(task.id); }}
              className={cn(
                "w-full text-left p-3 rounded-md border transition-colors",
                task.id === activeAnalysisId
                  ? "bg-[var(--color-bg-secondary)] border-[var(--color-accent-blue)]"
                  : "bg-[var(--color-bg-secondary)] border-[var(--color-border)] hover:border-[var(--color-text-muted)]",
              )}
            >
              <div className="text-sm font-semibold text-[var(--color-text-primary)]">{task.ticker}</div>
              <div className="text-xs text-[var(--color-text-muted)]">{task.analysis_date}</div>
            </button>
          ))
        )}
      </ContextPanel>

      <div className="flex-1 flex flex-col overflow-hidden">
        <div className="grid grid-cols-3 gap-4 p-4">
          {statCards.map((card) => (
            <div key={card.label} className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-4">
              <div className="flex items-center gap-2 mb-2">
                <card.icon size={16} className={card.color} />
                <span className="text-xs text-[var(--color-text-muted)] uppercase tracking-wider">{card.label}</span>
              </div>
              <div className="text-2xl font-bold text-[var(--color-text-primary)]">{card.value}</div>
            </div>
          ))}
        </div>

        {activeAnalysisId ? (
          <div className="flex-1 flex overflow-hidden border-t border-[var(--color-border)]">
            <div className="flex-[6] flex flex-col border-r border-[var(--color-border)]">
              <MessageStream />
              <StatsBar />
            </div>
            <div className="flex-[4] overflow-y-auto p-4">
              <AgentStatusPanel />
            </div>
          </div>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center gap-4">
            <p className="text-[var(--color-text-muted)]">No active analysis. Start a new one! 暂无分析任务，开始新的分析吧！</p>
            <button
              type="button"
              onClick={() => navigate("/new")}
              className="px-4 py-2 bg-[var(--color-accent-blue)] text-white rounded-lg hover:opacity-90 transition-opacity"
            >
              New Analysis 新建分析
            </button>
          </div>
        )}

        {recentCompleted.length > 0 && !activeAnalysisId && (
          <div className="p-4 border-t border-[var(--color-border)]">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-secondary)] mb-3">
              Recent Analyses 最近的分析
            </h3>
            <div className="grid grid-cols-5 gap-3">
              {recentCompleted.map((a) => (
                <button
                  type="button"
                  key={a.id}
                  onClick={() => navigate(`/history/${a.id}`)}
                  className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-3 text-left hover:border-[var(--color-text-muted)] transition-colors"
                >
                  <div className="text-sm font-semibold text-[var(--color-text-primary)]">{a.ticker}</div>
                  <div className="text-xs text-[var(--color-text-muted)]">{a.analysis_date}</div>
                  <span className={cn(
                    "inline-block mt-2 text-xs font-semibold px-2 py-0.5 rounded",
                    a.decision === "BUY" || a.decision === "OVERWEIGHT" ? "bg-[var(--color-accent-green)]/20 text-[var(--color-accent-green)]" :
                    a.decision === "SELL" || a.decision === "UNDERWEIGHT" ? "bg-[var(--color-accent-red)]/20 text-[var(--color-accent-red)]" :
                    "bg-[var(--color-accent-yellow)]/20 text-[var(--color-accent-yellow)]",
                  )}>
                    {a.decision || "—"}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </>
  );
}

import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ArrowLeft, Download, RefreshCw, Trash2 } from "lucide-react";
import { ReportViewer } from "@/components/analysis/ReportViewer";
import * as api from "@/api/analyses";
import type { AnalysisDetail as AnalysisDetailType } from "@/types";
import { cn } from "@/lib/utils";

const SECTION_LABELS: Record<string, string> = {
  market_report: "Market Analysis 市场分析",
  sentiment_report: "Sentiment Analysis 情绪分析",
  news_report: "News Analysis 新闻分析",
  fundamentals_report: "Fundamentals Analysis 基本面分析",
  investment_debate_state: "Investment Debate 投资辩论",
  trader_investment_plan: "Trader Plan 交易计划",
  risk_debate_state: "Risk Assessment 风险评估",
  final_trade_decision: "Final Decision 最终决策",
};

function normalizeReportContent(key: string, raw: string): string {
  if (!raw) return "";
  if (key !== "investment_debate_state" && key !== "risk_debate_state") return raw;

  // If the content is already markdown (starts with ##, *, or a letter),
  // return it as-is. This handles data that was already formatted by the
  // backend stream processor.
  if (/^(## |[A-Za-z*\-\u4e00-\u9fff])/.test(raw.trim())) return raw;

  try {
    const obj = JSON.parse(raw);
    const parts: string[] = [];
    if (key === "investment_debate_state") {
      if (obj.bull_history) parts.push(`## Bull Case 看涨论点\n\n${obj.bull_history}`);
      if (obj.bear_history) parts.push(`## Bear Case 看跌论点\n\n${obj.bear_history}`);
      if (obj.judge_decision) parts.push(`## Judge Decision 裁决\n\n${obj.judge_decision}`);
    } else {
      if (obj.aggressive_history) parts.push(`## Aggressive 激进\n\n${obj.aggressive_history}`);
      if (obj.conservative_history) parts.push(`## Conservative 保守\n\n${obj.conservative_history}`);
      if (obj.neutral_history) parts.push(`## Neutral 中性\n\n${obj.neutral_history}`);
      if (obj.judge_decision) parts.push(`## Final Judgment 最终判定\n\n${obj.judge_decision}`);
    }
    return parts.length > 0 ? parts.join("\n\n---\n\n") : raw;
  } catch {
    return raw;
  }
}

export default function AnalysisDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [analysis, setAnalysis] = useState<AnalysisDetailType | null>(null);
  const [activeTab, setActiveTab] = useState<string | null>(null);

  useEffect(() => {
    if (id) {
      void api.getAnalysis(id).then((data) => {
        setAnalysis(data);
        const sections = Object.keys(data.reports || {});
        if (sections.length > 0) setActiveTab(sections[0]);
      });
    }
  }, [id]);

  if (!analysis) {
    return <div className="flex-1 flex items-center justify-center text-[var(--color-text-muted)]">Loading... 加载中...</div>;
  }

  const handleDelete = async () => {
    await api.deleteAnalysis(analysis.id);
    navigate("/history");
  };

  const handleExport = () => {
    let md = `# ${analysis.ticker} Analysis 分析 — ${analysis.analysis_date}\n\n`;
    md += `**Decision 决策:** ${analysis.decision || "N/A"}\n`;
    md += `**Status 状态:** ${analysis.status}\n\n---\n\n`;
    for (const [key, content] of Object.entries(analysis.reports)) {
      const normalized = normalizeReportContent(key, content);
      md += `## ${SECTION_LABELS[key] || key}\n\n${normalized}\n\n`;
    }
    const blob = new Blob([md], { type: "text/markdown" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${analysis.ticker}_${analysis.analysis_date}.md`;
    a.click();
  };

  const sections = Object.keys(analysis.reports || {});

  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      <div className="flex items-center gap-4 p-4 border-b border-[var(--color-border)]">
        <button type="button" onClick={() => navigate("/history")} className="text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]">
          <ArrowLeft size={20} />
        </button>
        <div className="flex-1">
          <h1 className="text-xl font-bold text-[var(--color-text-primary)]">{analysis.ticker}</h1>
          <span className="text-sm text-[var(--color-text-muted)]">{analysis.analysis_date}</span>
        </div>
        {analysis.decision && (
          <span className={cn(
            "text-sm font-bold px-3 py-1 rounded",
            analysis.decision === "BUY" || analysis.decision === "OVERWEIGHT" ? "bg-[var(--color-accent-green)]/20 text-[var(--color-accent-green)]" :
            analysis.decision === "SELL" || analysis.decision === "UNDERWEIGHT" ? "bg-[var(--color-accent-red)]/20 text-[var(--color-accent-red)]" :
            "bg-[var(--color-accent-yellow)]/20 text-[var(--color-accent-yellow)]",
          )}>
            {analysis.decision}
          </span>
        )}
        <button type="button" onClick={handleExport} title="Export 导出" className="p-2 text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"><Download size={16} /></button>
        <button type="button" onClick={() => navigate("/new")} title="Re-run 重新运行" className="p-2 text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"><RefreshCw size={16} /></button>
        <button type="button" onClick={() => void handleDelete()} title="Delete 删除" className="p-2 text-[var(--color-text-muted)] hover:text-[var(--color-accent-red)]"><Trash2 size={16} /></button>
      </div>

      <div className="flex-1 flex overflow-hidden">
        <div className="w-48 shrink-0 border-r border-[var(--color-border)] overflow-y-auto p-2">
          {sections.map((key) => (
            <button
              type="button"
              key={key}
              onClick={() => setActiveTab(key)}
              className={cn(
                "w-full text-left px-3 py-2 rounded-md text-sm mb-1 transition-colors",
                activeTab === key
                  ? "bg-[var(--color-bg-tertiary)] text-[var(--color-text-primary)]"
                  : "text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-secondary)]",
              )}
            >
              {SECTION_LABELS[key] || key}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {activeTab && analysis.reports[activeTab] && (
            <ReportViewer
              title={SECTION_LABELS[activeTab] || activeTab}
              content={normalizeReportContent(activeTab, analysis.reports[activeTab])}
            />
          )}
        </div>
      </div>
    </div>
  );
}

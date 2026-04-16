import { startTransition, useCallback, useEffect, useState } from "react";
import type { MouseEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Trash2, Search } from "lucide-react";
import { ContextPanel } from "@/components/layout/ContextPanel";
import * as api from "@/api/analyses";
import type { Analysis } from "@/types";
import { cn } from "@/lib/utils";

const DECISION_COLORS: Record<string, string> = {
  BUY: "bg-[var(--color-accent-green)]/20 text-[var(--color-accent-green)]",
  OVERWEIGHT: "bg-[var(--color-accent-green)]/20 text-[var(--color-accent-green)]",
  SELL: "bg-[var(--color-accent-red)]/20 text-[var(--color-accent-red)]",
  UNDERWEIGHT: "bg-[var(--color-accent-red)]/20 text-[var(--color-accent-red)]",
  HOLD: "bg-[var(--color-accent-yellow)]/20 text-[var(--color-accent-yellow)]",
};

export default function History() {
  const navigate = useNavigate();
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [decisionFilter, setDecisionFilter] = useState("");

  const loadList = useCallback(async () => {
    const res = await api.listAnalyses({
      page,
      per_page: 20,
      ticker: search || undefined,
      status: statusFilter || undefined,
      decision: decisionFilter || undefined,
    });
    startTransition(() => {
      setAnalyses(res.items);
      setTotal(res.total);
    });
  }, [page, search, statusFilter, decisionFilter]);

  useEffect(() => {
    void loadList();
  }, [loadList]);

  const handleDelete = async (id: string, e: MouseEvent) => {
    e.stopPropagation();
    await api.deleteAnalysis(id);
    void loadList();
  };

  return (
    <>
      <ContextPanel title="Filters 筛选">
        <div className="space-y-3">
          <div>
            <label className="text-xs text-[var(--color-text-muted)] uppercase">Status 状态</label>
            <select
              value={statusFilter}
              onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
              className="w-full mt-1 px-2 py-1.5 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded text-sm text-[var(--color-text-primary)] [color-scheme:dark]"
            >
              <option value="">All 全部</option>
              <option value="completed">Completed 已完成</option>
              <option value="failed">Failed 失败</option>
              <option value="cancelled">Cancelled 已取消</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-[var(--color-text-muted)] uppercase">Decision 决策</label>
            <select
              value={decisionFilter}
              onChange={(e) => { setDecisionFilter(e.target.value); setPage(1); }}
              className="w-full mt-1 px-2 py-1.5 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded text-sm text-[var(--color-text-primary)] [color-scheme:dark]"
            >
              <option value="">All 全部</option>
              <option value="BUY">BUY</option>
              <option value="SELL">SELL</option>
              <option value="HOLD">HOLD</option>
              <option value="OVERWEIGHT">OVERWEIGHT</option>
              <option value="UNDERWEIGHT">UNDERWEIGHT</option>
            </select>
          </div>
        </div>
      </ContextPanel>

      <div className="flex-1 flex flex-col overflow-hidden">
        <div className="p-4 border-b border-[var(--color-border)]">
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold text-[var(--color-text-primary)]">History 历史记录</h1>
            <div className="flex-1 relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--color-text-muted)]" />
              <input
                value={search}
                onChange={(e) => { setSearch(e.target.value.toUpperCase()); setPage(1); }}
                placeholder="Search ticker... 搜索股票..."
                className="w-full pl-8 pr-3 py-1.5 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-sm text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:border-[var(--color-accent-blue)]"
              />
            </div>
            <span className="text-xs text-[var(--color-text-muted)]">{total} results 条结果</span>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-[var(--color-bg-primary)]">
              <tr className="border-b border-[var(--color-border)] text-[var(--color-text-muted)] text-xs uppercase tracking-wider">
                <th className="text-left py-3 px-4">Ticker 代码</th>
                <th className="text-left py-3 px-4">Date 日期</th>
                <th className="text-left py-3 px-4">Decision 决策</th>
                <th className="text-left py-3 px-4">Status 状态</th>
                <th className="text-left py-3 px-4">Created 创建时间</th>
                <th className="text-right py-3 px-4"></th>
              </tr>
            </thead>
            <tbody>
              {analyses.map((a) => (
                <tr
                  key={a.id}
                  onClick={() => navigate(`/history/${a.id}`)}
                  className="border-b border-[var(--color-border)] hover:bg-[var(--color-bg-secondary)] cursor-pointer transition-colors"
                >
                  <td className="py-3 px-4 font-semibold text-[var(--color-text-primary)]">{a.ticker}</td>
                  <td className="py-3 px-4 text-[var(--color-text-secondary)]">{a.analysis_date}</td>
                  <td className="py-3 px-4">
                    {a.decision ? (
                      <span className={cn("text-xs font-semibold px-2 py-0.5 rounded", DECISION_COLORS[a.decision] || "")}>
                        {a.decision}
                      </span>
                    ) : "—"}
                  </td>
                  <td className="py-3 px-4 text-[var(--color-text-secondary)] capitalize">{a.status}</td>
                  <td className="py-3 px-4 text-[var(--color-text-muted)]">{new Date(a.created_at).toLocaleDateString()}</td>
                  <td className="py-3 px-4 text-right">
                    <button type="button" onClick={(e) => void handleDelete(a.id, e)} className="text-[var(--color-text-muted)] hover:text-[var(--color-accent-red)]">
                      <Trash2 size={14} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {total > 20 && (
          <div className="flex items-center justify-center gap-2 p-3 border-t border-[var(--color-border)]">
            <button type="button" disabled={page === 1} onClick={() => setPage(page - 1)} className="px-3 py-1 text-sm border border-[var(--color-border)] rounded disabled:opacity-30">Prev 上一页</button>
            <span className="text-xs text-[var(--color-text-muted)]">
              第 {page} 页 / 共 {Math.ceil(total / 20)} 页
            </span>
            <button type="button" disabled={page * 20 >= total} onClick={() => setPage(page + 1)} className="px-3 py-1 text-sm border border-[var(--color-border)] rounded disabled:opacity-30">Next 下一页</button>
          </div>
        )}
      </div>
    </>
  );
}

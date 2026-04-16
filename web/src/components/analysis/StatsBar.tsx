import { useAnalysisStore } from "@/stores/analysisStore";
import { Brain, Wrench, ArrowDownToLine, ArrowUpFromLine, Clock } from "lucide-react";

export function StatsBar() {
  const stats = useAnalysisStore((s) => s.runStats);

  const items = [
    { icon: Brain, label: "LLM Calls 调用", value: stats.llm_calls },
    { icon: Wrench, label: "Tool Calls 工具", value: stats.tool_calls },
    { icon: ArrowDownToLine, label: "Tokens In 输入", value: stats.tokens_in.toLocaleString() },
    { icon: ArrowUpFromLine, label: "Tokens Out 输出", value: stats.tokens_out.toLocaleString() },
    { icon: Clock, label: "Elapsed 耗时", value: `${stats.elapsed_seconds}s` },
  ];

  return (
    <div className="flex items-center gap-4 px-4 py-2 bg-[var(--color-bg-secondary)] border-t border-[var(--color-border)] text-xs text-[var(--color-text-muted)]">
      {items.map((item) => (
        <div key={item.label} className="flex items-center gap-1.5">
          <item.icon size={12} />
          <span>{item.label}:</span>
          <span className="text-[var(--color-text-secondary)] font-mono">{item.value}</span>
        </div>
      ))}
    </div>
  );
}

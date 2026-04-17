import { useState, useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { ContextPanel } from "@/components/layout/ContextPanel";
import { useAnalysisStore } from "@/stores/analysisStore";
import * as analysisApi from "@/api/analyses";
import * as marketsApi from "@/api/markets";
import { cn } from "@/lib/utils";
import type { MarketCode, MarketPopularItem, MarketDetectResponse } from "@/types";

const MARKETS: { id: MarketCode; label: string }[] = [
  { id: "US", label: "US 美股" },
  { id: "HK", label: "HK 港股" },
  { id: "CN", label: "CN A股" },
];

const ANALYSTS = [
  { id: "market", label: "Market (Technical) 市场(技术)" },
  { id: "social", label: "Social (Sentiment) 社交(情绪)" },
  { id: "news", label: "News 新闻" },
  { id: "fundamentals", label: "Fundamentals 基本面" },
];

const DEPTHS = [
  { value: 1, label: "Quick 快速", desc: "1 debate round 1轮辩论" },
  { value: 3, label: "Standard 标准", desc: "3 debate rounds 3轮辩论" },
  { value: 5, label: "Deep 深度", desc: "5 debate rounds 5轮辩论" },
];

const MARKET_LABEL_MAP: Record<MarketCode, string> = {
  US: "美股",
  HK: "港股·港交所",
  CN: "A股·沪深",
};

export default function NewAnalysis() {
  const navigate = useNavigate();
  const { addAnalysis, setActiveAnalysis, resetStream } = useAnalysisStore();
  const [step, setStep] = useState(0);

  const initialMarket = (typeof window !== "undefined"
    ? (localStorage.getItem("ta:lastMarket") as MarketCode | null)
    : null) ?? "US";
  const [market, setMarket] = useState<MarketCode>(initialMarket);

  const [ticker, setTicker] = useState("");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [analysts, setAnalysts] = useState<string[]>(["market", "social", "news", "fundamentals"]);
  const [depth, setDepth] = useState(1);
  const [submitting, setSubmitting] = useState(false);

  const [popular, setPopular] = useState<MarketPopularItem[]>([]);
  const [detected, setDetected] = useState<MarketDetectResponse | null>(null);
  const [detectError, setDetectError] = useState<string | null>(null);

  // Load popular tickers for the active market tab
  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const items = await marketsApi.getPopularTickers(market);
        if (!cancelled) setPopular(items);
      } catch {
        if (!cancelled) setPopular([]);
      }
    })();
    return () => { cancelled = true; };
  }, [market]);

  // Debounced detection on ticker change
  useEffect(() => {
    if (!ticker.trim()) {
      setDetected(null);
      setDetectError(null);
      return;
    }
    const handle = setTimeout(async () => {
      try {
        const res = await marketsApi.detectMarket(ticker.trim());
        setDetected(res);
        setDetectError(null);
      } catch (e: unknown) {
        setDetected(null);
        setDetectError(e instanceof Error ? e.message : "detect failed");
      }
    }, 300);
    return () => clearTimeout(handle);
  }, [ticker]);

  const onSelectMarket = useCallback((id: MarketCode) => {
    setMarket(id);
    if (typeof window !== "undefined") {
      localStorage.setItem("ta:lastMarket", id);
    }
  }, []);

  const toggleAnalyst = (id: string) => {
    setAnalysts((prev) => prev.includes(id) ? prev.filter((a) => a !== id) : [...prev, id]);
  };

  const handleSubmit = async () => {
    setSubmitting(true);
    try {
      const finalTicker = detected?.ticker ?? ticker.trim();
      const analysis = await analysisApi.createAnalysis({
        ticker: finalTicker,
        analysis_date: date,
        analysts,
        research_depth: depth,
      });
      addAnalysis(analysis);
      resetStream();
      setActiveAnalysis(analysis.id);
      navigate("/");
    } finally {
      setSubmitting(false);
    }
  };

  const steps = ["Target 目标", "Analysts 分析师", "Configuration 配置", "Confirm 确认"];

  return (
    <>
      <ContextPanel title="Steps">
        {steps.map((s, i) => (
          <button
            type="button"
            key={s}
            onClick={() => i < step && setStep(i)}
            className={cn(
              "w-full text-left px-3 py-2 rounded-md text-sm",
              i === step ? "bg-[var(--color-bg-tertiary)] text-[var(--color-text-primary)]" :
              i < step ? "text-[var(--color-accent-green)] cursor-pointer" :
              "text-[var(--color-text-muted)]",
            )}
          >
            {i + 1}. {s}
          </button>
        ))}
      </ContextPanel>

      <div className="flex-1 flex items-start justify-center p-8 overflow-y-auto">
        <div className="w-full max-w-lg space-y-6">
          <h1 className="text-xl font-bold text-[var(--color-text-primary)]">New Analysis 新建分析</h1>

          {step === 0 && (
            <div className="space-y-4">
              {/* Market Tabs */}
              <div>
                <label className="block text-sm text-[var(--color-text-secondary)] mb-2">Market 市场</label>
                <div className="flex gap-2">
                  {MARKETS.map((m) => (
                    <button
                      type="button"
                      key={m.id}
                      onClick={() => onSelectMarket(m.id)}
                      className={cn(
                        "flex-1 px-3 py-2 text-sm rounded-lg border transition-colors",
                        market === m.id
                          ? "border-[var(--color-accent-blue)] bg-[var(--color-bg-secondary)] text-[var(--color-text-primary)]"
                          : "border-[var(--color-border)] text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]",
                      )}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Ticker input */}
              <div>
                <label className="block text-sm text-[var(--color-text-secondary)] mb-2">Ticker Symbol 股票代码</label>
                <input
                  value={ticker}
                  onChange={(e) => setTicker(e.target.value.toUpperCase())}
                  placeholder={market === "CN" ? "e.g. 600519" : market === "HK" ? "e.g. 0700" : "e.g. NVDA"}
                  className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:border-[var(--color-accent-blue)]"
                />

                {/* Detection feedback */}
                {detected && (
                  <div className="mt-1 text-xs text-[var(--color-accent-green)]">
                    ✓ 识别为：{MARKET_LABEL_MAP[detected.market]} · <span className="font-mono">{detected.ticker}</span>
                    {detected.company_name ? <> · {detected.company_name}</> : null}
                  </div>
                )}
                {detectError && (
                  <div className="mt-1 text-xs text-[var(--color-accent-red)]">⚠ {detectError}</div>
                )}

                {/* Popular tickers (per market) */}
                {popular.length > 0 && (
                  <div className="mt-3">
                    <div className="text-xs text-[var(--color-text-muted)] mb-1">Popular 热门：</div>
                    <div className="flex flex-wrap gap-2">
                      {popular.map((p) => (
                        <button
                          type="button"
                          key={p.ticker}
                          onClick={() => setTicker(p.ticker)}
                          className={cn(
                            "px-2 py-1 text-xs rounded border transition-colors",
                            ticker === p.ticker
                              ? "border-[var(--color-accent-blue)] text-[var(--color-accent-blue)]"
                              : "border-[var(--color-border)] text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]",
                          )}
                          title={p.name}
                        >
                          {p.ticker}
                          <span className="ml-1 text-[var(--color-text-muted)]">{p.name}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <div>
                <label className="block text-sm text-[var(--color-text-secondary)] mb-2">Analysis Date 分析日期</label>
                <input
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  max={new Date().toISOString().slice(0, 10)}
                  className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] focus:outline-none focus:border-[var(--color-accent-blue)] [color-scheme:dark]"
                />
              </div>

              <button
                type="button"
                onClick={() => setStep(1)}
                disabled={!ticker || !!detectError}
                className="w-full py-2 bg-[var(--color-accent-blue)] text-white rounded-lg disabled:opacity-40"
              >
                Next 下一步
              </button>
            </div>
          )}

          {step === 1 && (
            <div className="space-y-4">
              <span className="block text-sm text-[var(--color-text-secondary)]">Select Analysts 选择分析师</span>
              {ANALYSTS.map((a) => (
                <label
                  key={a.id}
                  className={cn(
                    "flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-colors",
                    analysts.includes(a.id)
                      ? "border-[var(--color-accent-blue)] bg-[var(--color-bg-secondary)]"
                      : "border-[var(--color-border)]",
                  )}
                >
                  <input
                    type="checkbox"
                    checked={analysts.includes(a.id)}
                    onChange={() => toggleAnalyst(a.id)}
                    className="accent-[var(--color-accent-blue)]"
                  />
                  <span className="text-sm text-[var(--color-text-primary)]">{a.label}</span>
                </label>
              ))}
              <div className="flex gap-3">
                <button type="button" onClick={() => setStep(0)} className="flex-1 py-2 border border-[var(--color-border)] text-[var(--color-text-secondary)] rounded-lg">Back 上一步</button>
                <button type="button" onClick={() => setStep(2)} disabled={analysts.length === 0} className="flex-1 py-2 bg-[var(--color-accent-blue)] text-white rounded-lg disabled:opacity-40">Next 下一步</button>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <span className="block text-sm text-[var(--color-text-secondary)]">Research Depth 研究深度</span>
              <div className="grid grid-cols-3 gap-3">
                {DEPTHS.map((d) => (
                  <button
                    type="button"
                    key={d.value}
                    onClick={() => setDepth(d.value)}
                    className={cn(
                      "p-3 rounded-lg border text-center transition-colors",
                      depth === d.value
                        ? "border-[var(--color-accent-blue)] bg-[var(--color-bg-secondary)]"
                        : "border-[var(--color-border)] hover:border-[var(--color-text-muted)]",
                    )}
                  >
                    <div className="text-sm font-semibold text-[var(--color-text-primary)]">{d.label}</div>
                    <div className="text-xs text-[var(--color-text-muted)]">{d.desc}</div>
                  </button>
                ))}
              </div>
              <div className="flex gap-3">
                <button type="button" onClick={() => setStep(1)} className="flex-1 py-2 border border-[var(--color-border)] text-[var(--color-text-secondary)] rounded-lg">Back 上一步</button>
                <button type="button" onClick={() => setStep(3)} className="flex-1 py-2 bg-[var(--color-accent-blue)] text-white rounded-lg">Next 下一步</button>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <div className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Market 市场</span>
                  <span className="text-[var(--color-text-primary)]">{detected ? MARKET_LABEL_MAP[detected.market] : market}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Ticker 代码</span>
                  <span className="text-[var(--color-text-primary)] font-semibold">{detected?.ticker ?? ticker}</span>
                </div>
                {detected?.company_name && (
                  <div className="flex justify-between text-sm">
                    <span className="text-[var(--color-text-muted)]">Company 公司</span>
                    <span className="text-[var(--color-text-primary)]">{detected.company_name}</span>
                  </div>
                )}
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Date 日期</span>
                  <span className="text-[var(--color-text-primary)]">{date}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Analysts 分析师</span>
                  <span className="text-[var(--color-text-primary)]">{analysts.join(", ")}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Depth 深度</span>
                  <span className="text-[var(--color-text-primary)]">{DEPTHS.find((d) => d.value === depth)?.label}</span>
                </div>
              </div>
              <div className="flex gap-3">
                <button type="button" onClick={() => setStep(2)} className="flex-1 py-2 border border-[var(--color-border)] text-[var(--color-text-secondary)] rounded-lg">Back 上一步</button>
                <button type="button" onClick={handleSubmit} disabled={submitting} className="flex-1 py-2 bg-[var(--color-accent-green)] text-white rounded-lg disabled:opacity-60">
                  {submitting ? "Starting... 启动中..." : "Start Analysis 开始分析"}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  );
}

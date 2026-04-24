import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useAnalysisStore } from "@/stores/analysisStore";
import { cn } from "@/lib/utils";
import { ArrowUp, ChevronDown, ChevronRight } from "lucide-react";

const TEAM_COLORS: Record<string, string> = {
  analysts: "border-l-[var(--color-accent-blue)]",
  researchers: "border-l-[var(--color-accent-purple)]",
  trader: "border-l-[var(--color-accent-green)]",
  risk: "border-l-[var(--color-accent-yellow)]",
  portfolio: "border-l-[var(--color-accent-red)]",
  system: "border-l-[var(--color-text-muted)]",
};

const SECTION_LABELS: Record<string, string> = {
  market_report: "Market Analysis 市场分析",
  sentiment_report: "Sentiment Analysis 情绪分析",
  news_report: "News Analysis 新闻分析",
  fundamentals_report: "Fundamentals Analysis 基本面分析",
  investment_debate: "Investment Debate 投资辩论",
  trader_plan: "Trader Plan 交易计划",
  risk_assessment: "Risk Assessment 风险评估",
  final_decision: "Final Decision 最终决策",
};

const NEAR_TOP_PX = 80;

function ReportMessage({ msg }: { msg: { agent: string; content: string; timestamp: string } }) {
  const [expanded, setExpanded] = useState(false);
  const label = SECTION_LABELS[msg.agent] || msg.agent;
  const isLong = msg.content.length > 300;

  return (
    <div className="border border-[var(--color-border)] rounded-lg bg-[var(--color-bg-secondary)] p-3">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-2 w-full text-left"
      >
        {expanded ? <ChevronDown size={14} className="text-[var(--color-accent-green)]" /> : <ChevronRight size={14} className="text-[var(--color-accent-green)]" />}
        <span className="text-xs font-bold text-[var(--color-accent-green)] uppercase tracking-wider">{label}</span>
        <span className="text-xs text-[var(--color-text-muted)] ml-auto">{new Date(msg.timestamp).toLocaleTimeString()}</span>
      </button>
      {(expanded || !isLong) && (
        <div className="mt-2 text-sm text-[var(--color-text-secondary)] prose prose-invert prose-sm max-w-none">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
        </div>
      )}
      {!expanded && isLong && (
        <p className="mt-2 text-sm text-[var(--color-text-muted)] italic">
          {msg.content.slice(0, 200)}... (click to expand 点击展开)
        </p>
      )}
    </div>
  );
}

export function MessageStream() {
  const messages = useAnalysisStore((s) => s.messages);
  const containerRef = useRef<HTMLDivElement>(null);
  // The store keeps messages in chronological order (oldest first).  The UI
  // shows them reversed so the newest message is always pinned to the top of
  // the viewport — that way the user never has to chase the tail of a long
  // running task.  We dedupe with useMemo to keep React keys stable.
  const reversedMessages = useMemo(() => messages.slice().reverse(), [messages]);

  // We treat the user as "following the head" while they keep the container
  // scrolled near the top (where new messages appear).  Once they scroll down
  // to read history we stop hijacking the view and show an unread-counter
  // pill instead.
  const isFollowingRef = useRef(true);
  const lastSeenLenRef = useRef(0);
  const initializedRef = useRef(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [isFollowing, setIsFollowing] = useState(true);

  const scrollToTop = useCallback((behavior: ScrollBehavior = "auto") => {
    const c = containerRef.current;
    if (!c) return;
    c.scrollTo({ top: 0, behavior });
  }, []);

  const setFollowing = useCallback((next: boolean) => {
    isFollowingRef.current = next;
    setIsFollowing(next);
    if (next) setUnreadCount(0);
  }, []);

  const handleScroll = useCallback(() => {
    const c = containerRef.current;
    if (!c) return;
    const distFromTop = c.scrollTop;
    const nearTop = distFromTop <= NEAR_TOP_PX;
    if (nearTop !== isFollowingRef.current) {
      setFollowing(nearTop);
    }
    if (nearTop) {
      lastSeenLenRef.current = messages.length;
    }
  }, [messages.length, setFollowing]);

  useEffect(() => {
    if (messages.length === 0) {
      initializedRef.current = false;
      lastSeenLenRef.current = 0;
      setUnreadCount(0);
      isFollowingRef.current = true;
      setIsFollowing(true);
    }
  }, [messages.length]);

  // Sync the view after every message change.  useLayoutEffect lets the jump
  // happen in the same paint as the new DOM so the user never sees a flash of
  // the previous scroll position.
  useLayoutEffect(() => {
    if (messages.length === 0) return;
    if (!initializedRef.current) {
      initializedRef.current = true;
      scrollToTop("auto");
      lastSeenLenRef.current = messages.length;
      setUnreadCount(0);
      return;
    }
    if (isFollowingRef.current) {
      scrollToTop("auto");
      lastSeenLenRef.current = messages.length;
      setUnreadCount(0);
    } else {
      setUnreadCount(messages.length - lastSeenLenRef.current);
    }
  }, [messages.length, scrollToTop]);

  if (messages.length === 0) {
    return (
      <div className="flex-1 flex items-center justify-center text-[var(--color-text-muted)]">
        Waiting for agent messages... 等待代理消息...
      </div>
    );
  }

  return (
    <div className="flex-1 relative overflow-hidden">
      <div
        ref={containerRef}
        onScroll={handleScroll}
        className="absolute inset-0 overflow-y-auto p-4 space-y-3"
      >
        {reversedMessages.map((msg) =>
          msg.type === "report_section" ? (
            <ReportMessage key={msg.id} msg={msg} />
          ) : (
            <div
              key={msg.id}
              className={cn(
                "border-l-2 pl-3 py-2",
                msg.type === "error" ? "border-l-[var(--color-accent-red)]" : TEAM_COLORS[msg.team] || TEAM_COLORS.system,
              )}
            >
              <div className="flex items-center gap-2 mb-1">
                <span className={cn("text-xs font-semibold", msg.type === "error" ? "text-[var(--color-accent-red)]" : "text-[var(--color-accent-blue)]")}>
                  {msg.agent}
                </span>
                <span className="text-xs text-[var(--color-text-muted)]">
                  {new Date(msg.timestamp).toLocaleTimeString()}
                </span>
              </div>
              <div className="text-sm text-[var(--color-text-secondary)] prose prose-invert prose-sm max-w-none">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {msg.content.length > 500
                    ? msg.content.slice(0, 500) + "..."
                    : msg.content}
                </ReactMarkdown>
              </div>
            </div>
          ),
        )}
      </div>
      {!isFollowing && (
        <button
          type="button"
          onClick={() => {
            setFollowing(true);
            scrollToTop("smooth");
            lastSeenLenRef.current = messages.length;
          }}
          className={cn(
            "absolute top-4 right-4 flex items-center gap-2",
            "px-3 py-1.5 rounded-full shadow-lg",
            "bg-[var(--color-accent-blue)] text-white text-xs font-semibold",
            "hover:opacity-90 transition-opacity",
          )}
        >
          <ArrowUp size={14} />
          {unreadCount > 0
            ? `${unreadCount} new messages 条新消息`
            : "Jump to latest 跳到最新"}
        </button>
      )}
    </div>
  );
}

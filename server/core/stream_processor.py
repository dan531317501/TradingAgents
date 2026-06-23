"""Convert LangGraph TradingAgentsGraph chunks into WebSocket messages.

LangGraph's `stream_mode="values"` emits the *cumulative* state with
each chunk, so we must dedupe both `status_update` and `report_section`
messages across calls. The shared bookkeeping lives in
`StreamProcessorState`, which the caller owns for the lifetime of one
analysis run.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import BaseMessage


REPORT_SECTIONS = {
    "market_report": "Market Analyst",
    "sentiment_report": "Sentiment Analyst",
    "news_report": "News Analyst",
    "fundamentals_report": "Fundamentals Analyst",
}

# Map LangGraph analyst node names (used in `selected_analysts`) to the
# UI-facing agent labels rendered in `AgentStatusPanel`. The graph's
# `social` analyst maps to the `sentiment` UI label.
ANALYST_TO_AGENT_LABEL = {
    "market": "market",
    "social": "sentiment",
    "news": "news",
    "fundamentals": "fundamentals",
}

ANALYST_TO_REPORT_KEY = {
    "market": "market_report",
    "social": "sentiment_report",
    "news": "news_report",
    "fundamentals": "fundamentals_report",
}

DEFAULT_ANALYSTS = ["market", "social", "news", "fundamentals"]

AGENT_TEAMS = {
    "market_report": "analysts",
    "sentiment_report": "analysts",
    "news_report": "analysts",
    "fundamentals_report": "analysts",
    "investment_debate_state": "researchers",
    "trader_investment_plan": "trader",
    "risk_debate_state": "risk",
    "final_trade_decision": "portfolio",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class StreamProcessorState:
    """Per-run bookkeeping for `process_chunk`.

    Attributes:
        seen_reports: section keys already emitted as `report_section`.
        seen_statuses: `(agent, status)` pairs already emitted as
            `status_update`. Prevents the UI from receiving duplicate
            running/complete events for the same agent.
        selected_analysts: ordered list of LangGraph analyst node names
            (e.g. ``["market", "social", "news", "fundamentals"]``).
            Used to figure out who runs next as each analyst report
            appears.
        initialized: ``True`` after the first chunk has been processed;
            on the very first call we additionally emit a `running`
            status for the first analyst so the UI immediately shows
            progress.
    """

    seen_reports: set[str] = field(default_factory=set)
    seen_statuses: set[tuple[str, str]] = field(default_factory=set)
    selected_analysts: list[str] = field(
        default_factory=lambda: list(DEFAULT_ANALYSTS)
    )
    initialized: bool = False
    # Incremental cursors used to dedupe cumulative LangGraph values:
    # - debate histories grow by string concatenation (`+ "\n" + arg`)
    # - the chunk's `messages` list is a growing log of BaseMessage objects
    last_bull_history_len: int = 0
    last_bear_history_len: int = 0
    last_raw_messages_count: int = 0


def _emit_status(
    messages: list[dict],
    state: StreamProcessorState,
    agent: str,
    status: str,
) -> None:
    """Append a `status_update` message, deduping on (agent, status)."""
    key = (agent, status)
    if key in state.seen_statuses:
        return
    state.seen_statuses.add(key)
    messages.append(
        {
            "type": "status_update",
            "agent": agent,
            "status": status,
            "timestamp": _now_iso(),
        }
    )


def _initial_running(
    messages: list[dict], state: StreamProcessorState
) -> None:
    """On first call, mark the first selected analyst as `running`."""
    if state.initialized:
        return
    state.initialized = True
    if not state.selected_analysts:
        return
    first = state.selected_analysts[0]
    label = ANALYST_TO_AGENT_LABEL.get(first, first)
    _emit_status(messages, state, label, "running")


def _process_analyst_reports(
    chunk: dict[str, Any],
    state: StreamProcessorState,
    messages: list[dict],
) -> None:
    """Emit completion + next-analyst running for each finished analyst.

    When the last analyst in the chain finishes, the bull researcher is
    marked as `running` so the UI keeps advancing through the pipeline.
    """
    for i, analyst in enumerate(state.selected_analysts):
        report_key = ANALYST_TO_REPORT_KEY.get(analyst)
        if not report_key or not chunk.get(report_key):
            continue
        agent_label = ANALYST_TO_AGENT_LABEL.get(analyst, analyst)
        _emit_status(messages, state, agent_label, "complete")
        if report_key not in state.seen_reports:
            state.seen_reports.add(report_key)
            messages.append(
                {
                    "type": "report_section",
                    "section": report_key,
                    "content": chunk[report_key],
                    "timestamp": _now_iso(),
                }
            )
        if i + 1 < len(state.selected_analysts):
            next_analyst = state.selected_analysts[i + 1]
            next_label = ANALYST_TO_AGENT_LABEL.get(next_analyst, next_analyst)
            _emit_status(messages, state, next_label, "running")
        else:
            _emit_status(messages, state, "bull_researcher", "running")


def _history_increment(history: Any, prev_len: int) -> tuple[str, int]:
    """Compute the new tail of a debate history compared to last seen.

    Returns (segment, new_total_len). `segment` is the trimmed new tail
    (empty if nothing materially new). The history is normally a string
    built via repeated `history + "\n" + argument`; we also tolerate
    list-shaped history just in case the upstream changes shape.
    """
    if isinstance(history, list):
        # list shape: each element is one round; emit the latest
        if not history:
            return "", 0
        if len(history) <= prev_len:
            return "", len(history)
        latest = str(history[-1]).strip()
        return latest, len(history)
    text = str(history)
    total = len(text)
    if total <= prev_len:
        return "", total
    segment = text[prev_len:].strip()
    return segment, total


def _format_debate_report(debate: dict) -> str:
    """Build a markdown report from an investment debate state dict."""
    parts: list[str] = []
    if debate.get("bull_history"):
        parts.append(f"## Bull Case 看涨论点\n\n{str(debate['bull_history']).strip()}")
    if debate.get("bear_history"):
        parts.append(f"## Bear Case 看跌论点\n\n{str(debate['bear_history']).strip()}")
    if debate.get("judge_decision"):
        parts.append(f"## Judge Decision 裁决\n\n{str(debate['judge_decision']).strip()}")
    return "\n\n---\n\n".join(parts) if parts else ""


def _format_risk_report(risk: dict) -> str:
    """Build a markdown report from a risk debate state dict."""
    parts: list[str] = []
    for key, label in (
        ("aggressive_history", "Aggressive 激进"),
        ("conservative_history", "Conservative 保守"),
        ("neutral_history", "Neutral 中性"),
    ):
        val = risk.get(key)
        if not val:
            continue
        text = str(val[-1]) if isinstance(val, list) else str(val)
        if text.strip():
            parts.append(f"## {label}\n\n{text.strip()}")
    if risk.get("judge_decision"):
        parts.append(f"## Final Judgment 最终判定\n\n{str(risk['judge_decision']).strip()}")
    return "\n\n---\n\n".join(parts) if parts else ""


def _process_investment_debate(
    chunk: dict[str, Any],
    state: StreamProcessorState,
    messages: list[dict],
) -> None:
    debate = chunk.get("investment_debate_state")
    if not isinstance(debate, dict):
        return

    bull_raw = debate.get("bull_history")
    if bull_raw:
        _emit_status(messages, state, "bull_researcher", "running")
        segment, new_len = _history_increment(
            bull_raw, state.last_bull_history_len
        )
        state.last_bull_history_len = new_len
        if segment:
            messages.append(
                {
                    "type": "agent_message",
                    "agent": "bull_researcher",
                    "team": "researchers",
                    "content": segment,
                    "timestamp": _now_iso(),
                }
            )

    bear_raw = debate.get("bear_history")
    if bear_raw:
        _emit_status(messages, state, "bear_researcher", "running")
        segment, new_len = _history_increment(
            bear_raw, state.last_bear_history_len
        )
        state.last_bear_history_len = new_len
        if segment:
            messages.append(
                {
                    "type": "agent_message",
                    "agent": "bear_researcher",
                    "team": "researchers",
                    "content": segment,
                    "timestamp": _now_iso(),
                }
            )

    if debate.get("judge_decision"):
        _emit_status(messages, state, "bull_researcher", "complete")
        _emit_status(messages, state, "bear_researcher", "complete")
        _emit_status(messages, state, "trader", "running")
        if "investment_debate" not in state.seen_reports:
            state.seen_reports.add("investment_debate")
            content = _format_debate_report(debate)
            messages.append(
                {
                    "type": "report_section",
                    "section": "investment_debate",
                    "content": content,
                    "timestamp": _now_iso(),
                }
            )


def _process_trader_plan(
    chunk: dict[str, Any],
    state: StreamProcessorState,
    messages: list[dict],
) -> None:
    plan = chunk.get("trader_investment_plan")
    if not plan:
        return
    _emit_status(messages, state, "trader", "complete")
    _emit_status(messages, state, "risk", "running")
    if "trader_plan" not in state.seen_reports:
        state.seen_reports.add("trader_plan")
        messages.append(
            {
                "type": "report_section",
                "section": "trader_plan",
                "content": plan,
                "timestamp": _now_iso(),
            }
        )


def _process_risk_debate(
    chunk: dict[str, Any],
    state: StreamProcessorState,
    messages: list[dict],
) -> None:
    risk = chunk.get("risk_debate_state")
    if not isinstance(risk, dict):
        return

    history_keys = ("aggressive_history", "conservative_history", "neutral_history")
    any_history = any(risk.get(k) for k in history_keys)

    if any_history:
        _emit_status(messages, state, "risk", "running")

    if any_history and "risk_assessment_history" not in state.seen_reports:
        state.seen_reports.add("risk_assessment_history")
        content = _format_risk_report(risk)
        if content:
            messages.append(
                {
                    "type": "report_section",
                    "section": "risk_assessment",
                    "content": content,
                    "timestamp": _now_iso(),
                }
            )

    if risk.get("judge_decision"):
        _emit_status(messages, state, "risk", "complete")
        _emit_status(messages, state, "portfolio", "running")
        if "risk_assessment_judge" not in state.seen_reports:
            state.seen_reports.add("risk_assessment_judge")
            content = _format_risk_report(risk)
            if content:
                messages.append(
                    {
                        "type": "report_section",
                        "section": "risk_assessment",
                        "content": content,
                        "timestamp": _now_iso(),
                    }
                )


def _process_final_decision(
    chunk: dict[str, Any],
    state: StreamProcessorState,
    messages: list[dict],
) -> None:
    decision = chunk.get("final_trade_decision")
    if not decision:
        return
    _emit_status(messages, state, "portfolio", "complete")
    if "final_decision" not in state.seen_reports:
        state.seen_reports.add("final_decision")
        messages.append(
            {
                "type": "report_section",
                "section": "final_decision",
                "content": decision,
                "timestamp": _now_iso(),
            }
        )


def _process_raw_messages(
    chunk: dict[str, Any],
    state: StreamProcessorState,
    messages: list[dict],
) -> None:
    """Forward only newly-appended LangGraph messages to the WS stream."""
    raw_messages = chunk.get("messages")
    if not isinstance(raw_messages, list):
        return
    total = len(raw_messages)
    if total <= state.last_raw_messages_count:
        # The list shrank or didn't grow -- treat the new length as the
        # cursor (shrinking is unexpected but resyncs cleanly).
        state.last_raw_messages_count = total
        return
    new_slice = raw_messages[state.last_raw_messages_count : total]
    state.last_raw_messages_count = total
    for msg in new_slice:
        if not isinstance(msg, BaseMessage) or not msg.content:
            continue
        sender = getattr(msg, "name", None) or msg.type
        team = "system"
        for key, t in AGENT_TEAMS.items():
            if key in str(sender).lower():
                team = t
                break
        messages.append(
            {
                "type": "agent_message",
                "agent": sender,
                "team": team,
                "content": msg.content[:2000],
                "timestamp": _now_iso(),
            }
        )


def process_chunk(
    chunk: dict[str, Any], state: StreamProcessorState
) -> list[dict]:
    """Translate one LangGraph state chunk into a list of WS messages.

    The caller must reuse the same `state` across all chunks of a run so
    that status/report deduplication works correctly.
    """
    messages: list[dict] = []
    _initial_running(messages, state)
    _process_analyst_reports(chunk, state, messages)
    _process_investment_debate(chunk, state, messages)
    _process_trader_plan(chunk, state, messages)
    _process_risk_debate(chunk, state, messages)
    _process_final_decision(chunk, state, messages)
    _process_raw_messages(chunk, state, messages)
    return messages

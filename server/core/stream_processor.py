from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import BaseMessage


REPORT_SECTIONS = {
    "market_report": "Market Analyst",
    "sentiment_report": "Sentiment Analyst",
    "news_report": "News Analyst",
    "fundamentals_report": "Fundamentals Analyst",
}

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


def process_chunk(chunk: dict[str, Any], seen_reports: set[str]) -> list[dict]:
    messages: list[dict] = []

    for section_key in REPORT_SECTIONS:
        if section_key in chunk and chunk[section_key] and section_key not in seen_reports:
            seen_reports.add(section_key)
            messages.append({
                "type": "status_update",
                "agent": section_key.replace("_report", ""),
                "status": "complete",
                "timestamp": _now_iso(),
            })
            messages.append({
                "type": "report_section",
                "section": section_key,
                "content": chunk[section_key],
                "timestamp": _now_iso(),
            })

    if "investment_debate_state" in chunk:
        debate = chunk["investment_debate_state"]
        if isinstance(debate, dict):
            if debate.get("bull_history"):
                messages.append({
                    "type": "agent_message",
                    "agent": "bull_researcher",
                    "team": "researchers",
                    "content": debate["bull_history"][-1] if isinstance(debate["bull_history"], list) else str(debate["bull_history"]),
                    "timestamp": _now_iso(),
                })
            if debate.get("bear_history"):
                messages.append({
                    "type": "agent_message",
                    "agent": "bear_researcher",
                    "team": "researchers",
                    "content": debate["bear_history"][-1] if isinstance(debate["bear_history"], list) else str(debate["bear_history"]),
                    "timestamp": _now_iso(),
                })
            if debate.get("judge_decision"):
                messages.append({
                    "type": "report_section",
                    "section": "investment_debate",
                    "content": str(debate["judge_decision"]),
                    "timestamp": _now_iso(),
                })

    if "trader_investment_plan" in chunk and chunk["trader_investment_plan"]:
        messages.append({
            "type": "report_section",
            "section": "trader_plan",
            "content": chunk["trader_investment_plan"],
            "timestamp": _now_iso(),
        })
        messages.append({
            "type": "status_update",
            "agent": "trader",
            "status": "complete",
            "timestamp": _now_iso(),
        })

    if "risk_debate_state" in chunk:
        risk = chunk["risk_debate_state"]
        if isinstance(risk, dict):
            parts = []
            for key in ("aggressive_history", "conservative_history", "neutral_history"):
                val = risk.get(key)
                if val:
                    if isinstance(val, list):
                        parts.append(str(val[-1]))
                    else:
                        parts.append(str(val))
            if parts:
                messages.append({
                    "type": "report_section",
                    "section": "risk_assessment",
                    "content": "\n\n".join(parts),
                    "timestamp": _now_iso(),
                })
            if risk.get("judge_decision"):
                messages.append({
                    "type": "report_section",
                    "section": "risk_assessment",
                    "content": str(risk["judge_decision"]),
                    "timestamp": _now_iso(),
                })

    if "final_trade_decision" in chunk and chunk["final_trade_decision"]:
        messages.append({
            "type": "report_section",
            "section": "final_decision",
            "content": chunk["final_trade_decision"],
            "timestamp": _now_iso(),
        })

    if "messages" in chunk:
        raw_messages = chunk["messages"]
        if isinstance(raw_messages, list):
            for msg in raw_messages:
                if isinstance(msg, BaseMessage) and msg.content:
                    sender = getattr(msg, "name", None) or msg.type
                    team = "system"
                    for key, t in AGENT_TEAMS.items():
                        if key in str(sender).lower():
                            team = t
                            break
                    messages.append({
                        "type": "agent_message",
                        "agent": sender,
                        "team": team,
                        "content": msg.content[:2000],
                        "timestamp": _now_iso(),
                    })

    return messages

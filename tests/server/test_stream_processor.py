"""Tests for server.core.stream_processor.process_chunk.

These tests pin down the WebSocket message stream produced as the
LangGraph TradingAgentsGraph emits cumulative state chunks. The bug they
guard against: bull_researcher / bear_researcher / risk / portfolio
agents stayed forever in `pending` on the UI because their corresponding
state fields never produced any `status_update` messages.
"""

from __future__ import annotations

from langchain_core.messages import AIMessage

from server.core.stream_processor import StreamProcessorState, process_chunk


def _statuses(messages: list[dict]) -> set[tuple[str, str]]:
    """Collect (agent, status) pairs from `status_update` messages."""
    return {
        (m["agent"], m["status"])
        for m in messages
        if m.get("type") == "status_update"
    }


def _sections(messages: list[dict]) -> set[str]:
    return {
        m["section"] for m in messages if m.get("type") == "report_section"
    }


class TestAnalystStatusFlow:
    def test_first_chunk_marks_first_analyst_running(self):
        state = StreamProcessorState(
            selected_analysts=["market", "social", "news", "fundamentals"]
        )
        msgs = process_chunk({}, state)
        assert ("market", "running") in _statuses(msgs)

    def test_market_report_completes_market_and_starts_sentiment(self):
        state = StreamProcessorState(
            selected_analysts=["market", "social", "news", "fundamentals"]
        )
        process_chunk({}, state)
        msgs = process_chunk({"market_report": "market analysis content"}, state)
        statuses = _statuses(msgs)
        assert ("market", "complete") in statuses
        assert ("sentiment", "running") in statuses

    def test_last_analyst_complete_starts_bull_researcher(self):
        state = StreamProcessorState(
            selected_analysts=["market", "social", "news", "fundamentals"]
        )
        process_chunk({}, state)
        process_chunk({"market_report": "m"}, state)
        process_chunk({"market_report": "m", "sentiment_report": "s"}, state)
        process_chunk(
            {"market_report": "m", "sentiment_report": "s", "news_report": "n"},
            state,
        )
        msgs = process_chunk(
            {
                "market_report": "m",
                "sentiment_report": "s",
                "news_report": "n",
                "fundamentals_report": "f",
            },
            state,
        )
        statuses = _statuses(msgs)
        assert ("fundamentals", "complete") in statuses
        assert ("bull_researcher", "running") in statuses

    def test_partial_analyst_selection_uses_provided_order(self):
        """Only some analysts selected: completion should hand off correctly."""
        state = StreamProcessorState(selected_analysts=["market", "news"])
        process_chunk({}, state)
        msgs = process_chunk({"market_report": "m"}, state)
        statuses = _statuses(msgs)
        assert ("market", "complete") in statuses
        assert ("news", "running") in statuses
        # Now news report arrives -> bull_researcher should start
        msgs2 = process_chunk(
            {"market_report": "m", "news_report": "n"}, state
        )
        statuses2 = _statuses(msgs2)
        assert ("news", "complete") in statuses2
        assert ("bull_researcher", "running") in statuses2


class TestResearcherStatusFlow:
    def test_bull_history_appearance_emits_bull_researcher_running(self):
        state = StreamProcessorState()
        chunk = {
            "investment_debate_state": {
                "bull_history": "Bull Analyst: argument 1",
                "bear_history": "",
                "judge_decision": "",
            }
        }
        msgs = process_chunk(chunk, state)
        assert ("bull_researcher", "running") in _statuses(msgs)

    def test_bear_history_appearance_emits_bear_researcher_running(self):
        state = StreamProcessorState()
        chunk = {
            "investment_debate_state": {
                "bull_history": "Bull Analyst: x",
                "bear_history": "Bear Analyst: y",
                "judge_decision": "",
            }
        }
        msgs = process_chunk(chunk, state)
        assert ("bear_researcher", "running") in _statuses(msgs)

    def test_judge_decision_completes_bull_and_bear_and_starts_trader(self):
        state = StreamProcessorState()
        process_chunk(
            {
                "investment_debate_state": {
                    "bull_history": "x",
                    "bear_history": "y",
                    "judge_decision": "",
                }
            },
            state,
        )
        msgs = process_chunk(
            {
                "investment_debate_state": {
                    "bull_history": "x",
                    "bear_history": "y",
                    "judge_decision": "We should BUY",
                }
            },
            state,
        )
        statuses = _statuses(msgs)
        assert ("bull_researcher", "complete") in statuses
        assert ("bear_researcher", "complete") in statuses
        assert ("trader", "running") in statuses


class TestTraderAndRiskFlow:
    def test_trader_plan_completes_trader_and_starts_risk(self):
        state = StreamProcessorState()
        msgs = process_chunk(
            {"trader_investment_plan": "Buy 100 shares"}, state
        )
        statuses = _statuses(msgs)
        assert ("trader", "complete") in statuses
        assert ("risk", "running") in statuses

    def test_risk_history_appearance_emits_risk_running(self):
        state = StreamProcessorState()
        chunk = {
            "risk_debate_state": {
                "aggressive_history": "Aggressive: be bold",
                "conservative_history": "",
                "neutral_history": "",
                "judge_decision": "",
            }
        }
        msgs = process_chunk(chunk, state)
        assert ("risk", "running") in _statuses(msgs)

    def test_risk_judge_decision_completes_risk_and_starts_portfolio(self):
        state = StreamProcessorState()
        process_chunk(
            {
                "risk_debate_state": {
                    "aggressive_history": "x",
                    "conservative_history": "y",
                    "neutral_history": "z",
                    "judge_decision": "",
                }
            },
            state,
        )
        msgs = process_chunk(
            {
                "risk_debate_state": {
                    "aggressive_history": "x",
                    "conservative_history": "y",
                    "neutral_history": "z",
                    "judge_decision": "Final risk verdict",
                }
            },
            state,
        )
        statuses = _statuses(msgs)
        assert ("risk", "complete") in statuses
        assert ("portfolio", "running") in statuses


class TestPortfolioFlow:
    def test_final_trade_decision_completes_portfolio(self):
        state = StreamProcessorState()
        msgs = process_chunk({"final_trade_decision": "BUY"}, state)
        assert ("portfolio", "complete") in _statuses(msgs)


class TestStatusDeduplication:
    def test_same_status_not_emitted_twice(self):
        state = StreamProcessorState()
        chunk = {
            "investment_debate_state": {
                "bull_history": "x",
                "bear_history": "",
                "judge_decision": "",
            }
        }
        msgs1 = process_chunk(chunk, state)
        msgs2 = process_chunk(chunk, state)
        assert ("bull_researcher", "running") in _statuses(msgs1)
        assert ("bull_researcher", "running") not in _statuses(msgs2)

    def test_report_sections_not_duplicated(self):
        state = StreamProcessorState(
            selected_analysts=["market", "social", "news", "fundamentals"]
        )
        process_chunk({}, state)
        msgs1 = process_chunk({"market_report": "content"}, state)
        msgs2 = process_chunk({"market_report": "content"}, state)
        assert "market_report" in _sections(msgs1)
        assert "market_report" not in _sections(msgs2)


class TestIncrementalDebatePushes:
    """Without deduplication, LangGraph's `stream_mode=values` would push
    the entire (cumulative) bull_history / bear_history with every chunk,
    causing the message list to grow O(rounds^2)."""

    def test_bull_history_growth_emits_only_new_segment(self):
        state = StreamProcessorState()
        process_chunk(
            {
                "investment_debate_state": {
                    "bull_history": "Bull Analyst: round 1",
                    "bear_history": "",
                    "judge_decision": "",
                }
            },
            state,
        )
        msgs = process_chunk(
            {
                "investment_debate_state": {
                    "bull_history": "Bull Analyst: round 1\nBull Analyst: round 2",
                    "bear_history": "",
                    "judge_decision": "",
                }
            },
            state,
        )
        bull_msgs = [
            m
            for m in msgs
            if m.get("type") == "agent_message"
            and m.get("agent") == "bull_researcher"
        ]
        assert len(bull_msgs) == 1
        assert "round 2" in bull_msgs[0]["content"]
        assert "round 1" not in bull_msgs[0]["content"]

    def test_unchanged_bull_history_emits_no_message(self):
        state = StreamProcessorState()
        chunk = {
            "investment_debate_state": {
                "bull_history": "Bull: arg",
                "bear_history": "",
                "judge_decision": "",
            }
        }
        process_chunk(chunk, state)
        msgs = process_chunk(chunk, state)
        bull_msgs = [
            m
            for m in msgs
            if m.get("type") == "agent_message"
            and m.get("agent") == "bull_researcher"
        ]
        assert bull_msgs == []

    def test_bear_history_growth_emits_only_new_segment(self):
        state = StreamProcessorState()
        process_chunk(
            {
                "investment_debate_state": {
                    "bull_history": "Bull: a",
                    "bear_history": "Bear: round 1",
                    "judge_decision": "",
                }
            },
            state,
        )
        msgs = process_chunk(
            {
                "investment_debate_state": {
                    "bull_history": "Bull: a",
                    "bear_history": "Bear: round 1\nBear: round 2",
                    "judge_decision": "",
                }
            },
            state,
        )
        bear_msgs = [
            m
            for m in msgs
            if m.get("type") == "agent_message"
            and m.get("agent") == "bear_researcher"
        ]
        assert len(bear_msgs) == 1
        assert "round 2" in bear_msgs[0]["content"]
        assert "round 1" not in bear_msgs[0]["content"]


class TestIncrementalRawMessages:
    """The chunk's `messages` field carries the cumulative LangGraph
    message log. We must dedupe so the UI receives each underlying
    BaseMessage exactly once."""

    def test_raw_messages_only_new_ones_are_emitted(self):
        state = StreamProcessorState()
        process_chunk({"messages": [AIMessage(content="msg1")]}, state)
        msgs = process_chunk(
            {"messages": [AIMessage(content="msg1"), AIMessage(content="msg2")]},
            state,
        )
        contents = [
            m["content"] for m in msgs if m.get("type") == "agent_message"
        ]
        assert contents == ["msg2"]

    def test_unchanged_raw_messages_emit_nothing(self):
        state = StreamProcessorState()
        process_chunk({"messages": [AIMessage(content="msg1")]}, state)
        msgs = process_chunk({"messages": [AIMessage(content="msg1")]}, state)
        agent_msgs = [m for m in msgs if m.get("type") == "agent_message"]
        assert agent_msgs == []

    def test_raw_messages_skip_empty_content(self):
        state = StreamProcessorState()
        msgs = process_chunk(
            {"messages": [AIMessage(content=""), AIMessage(content="real")]},
            state,
        )
        contents = [
            m["content"] for m in msgs if m.get("type") == "agent_message"
        ]
        assert contents == ["real"]


class TestEndToEndFlow:
    def test_complete_run_emits_complete_for_all_nine_agents(self):
        """Simulate the full sequence of LangGraph chunks and verify
        every agent ultimately reaches `complete` exactly once."""
        state = StreamProcessorState(
            selected_analysts=["market", "social", "news", "fundamentals"]
        )
        all_msgs: list[dict] = []
        all_msgs += process_chunk({}, state)
        all_msgs += process_chunk({"market_report": "m"}, state)
        all_msgs += process_chunk(
            {"market_report": "m", "sentiment_report": "s"}, state
        )
        all_msgs += process_chunk(
            {"market_report": "m", "sentiment_report": "s", "news_report": "n"},
            state,
        )
        all_msgs += process_chunk(
            {
                "market_report": "m",
                "sentiment_report": "s",
                "news_report": "n",
                "fundamentals_report": "f",
            },
            state,
        )
        all_msgs += process_chunk(
            {
                "investment_debate_state": {
                    "bull_history": "bull",
                    "bear_history": "",
                    "judge_decision": "",
                }
            },
            state,
        )
        all_msgs += process_chunk(
            {
                "investment_debate_state": {
                    "bull_history": "bull",
                    "bear_history": "bear",
                    "judge_decision": "",
                }
            },
            state,
        )
        all_msgs += process_chunk(
            {
                "investment_debate_state": {
                    "bull_history": "bull",
                    "bear_history": "bear",
                    "judge_decision": "verdict",
                }
            },
            state,
        )
        all_msgs += process_chunk(
            {"trader_investment_plan": "trader plan"}, state
        )
        all_msgs += process_chunk(
            {
                "risk_debate_state": {
                    "aggressive_history": "agg",
                    "conservative_history": "",
                    "neutral_history": "",
                    "judge_decision": "",
                }
            },
            state,
        )
        all_msgs += process_chunk(
            {
                "risk_debate_state": {
                    "aggressive_history": "agg",
                    "conservative_history": "con",
                    "neutral_history": "neu",
                    "judge_decision": "risk verdict",
                }
            },
            state,
        )
        all_msgs += process_chunk({"final_trade_decision": "BUY"}, state)

        completed = {
            m["agent"]
            for m in all_msgs
            if m.get("type") == "status_update" and m.get("status") == "complete"
        }
        expected = {
            "market",
            "sentiment",
            "news",
            "fundamentals",
            "bull_researcher",
            "bear_researcher",
            "trader",
            "risk",
            "portfolio",
        }
        assert completed == expected, f"missing complete for {expected - completed}"

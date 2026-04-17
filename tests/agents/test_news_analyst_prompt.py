"""Test that news_analyst's system_message includes market-specific hints.

We don't run the full LLM chain — we extract the system_message text the
node would build for a given ticker, by introspecting the prompt template.
"""
from unittest.mock import MagicMock

from langchain_core.prompts import ChatPromptTemplate

from tradingagents.agents.analysts.news_analyst import create_news_analyst


def _extract_system_text(llm_mock, state):
    """Run the analyst node, capture the prompt that gets passed to llm.bind_tools."""
    captured = {}

    fake_chain_result = MagicMock()
    fake_chain_result.tool_calls = []
    fake_chain_result.content = "ok"

    def fake_invoke(messages):
        return fake_chain_result

    fake_bound = MagicMock()
    fake_bound.invoke = fake_invoke
    llm_mock.bind_tools.return_value = fake_bound

    # Capture the partial template
    real_partial = None

    def patched_or(self, other):
        # Capture the prompt before binding
        captured["prompt"] = self
        return fake_bound

    monkey_target = ChatPromptTemplate.__or__

    ChatPromptTemplate.__or__ = patched_or
    try:
        node = create_news_analyst(llm_mock)
        node(state)
    finally:
        ChatPromptTemplate.__or__ = monkey_target

    prompt = captured["prompt"]
    # Bound partials live on the ChatPromptTemplate (not inner PromptTemplate).
    pv = getattr(prompt, "partial_variables", {}) or {}
    # Assert only on the analyst system_message (not instrument_context, which may also mention CN/HK).
    return str(pv.get("system_message", ""))


class TestNewsAnalystMarketHints:
    def test_cn_ticker_includes_chinese_keywords(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "600519.SH", "messages": []}
        text = _extract_system_text(llm, state)
        assert "央行" in text or "证监会" in text or "北向资金" in text

    def test_hk_ticker_includes_hk_keywords(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "00700.HK", "messages": []}
        text = _extract_system_text(llm, state)
        assert "南向资金" in text or "恒生指数" in text or "金管局" in text

    def test_us_ticker_keeps_english_keywords(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "AAPL", "messages": []}
        text = _extract_system_text(llm, state)
        # US prompt should not have CN-specific Chinese keywords
        assert "央行" not in text
        assert "南向资金" not in text

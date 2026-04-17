from unittest.mock import MagicMock

from langchain_core.prompts import ChatPromptTemplate

from tradingagents.agents.analysts.market_analyst import create_market_analyst


def _capture_system_text(llm, state):
    captured = {}
    real_or = ChatPromptTemplate.__or__

    fake_result = MagicMock()
    fake_result.tool_calls = []
    fake_result.content = "ok"

    fake_bound = MagicMock()
    fake_bound.invoke = lambda messages: fake_result
    llm.bind_tools.return_value = fake_bound

    def patched_or(self, other):
        captured["prompt"] = self
        return fake_bound

    ChatPromptTemplate.__or__ = patched_or
    try:
        node = create_market_analyst(llm)
        node(state)
    finally:
        ChatPromptTemplate.__or__ = real_or

    prompt = captured["prompt"]
    pv = getattr(prompt, "partial_variables", {}) or {}
    sys_msg = pv.get("system_message", "")
    # Analyst trading hints are in system_message (not outer template placeholders).
    return str(sys_msg) + " " + str(prompt.messages[0].prompt.template)


class TestMarketAnalystTradingHints:
    def test_cn_includes_price_limit_hint(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "600519.SH", "messages": []}
        text = _capture_system_text(llm, state)
        assert "price limit" in text.lower() or "涨跌停" in text or "±10%" in text

    def test_hk_includes_lot_size_hint(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "00700.HK", "messages": []}
        text = _capture_system_text(llm, state)
        assert "lot" in text.lower() or "T+2" in text

    def test_us_omits_china_specific_hints(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "AAPL", "messages": []}
        text = _capture_system_text(llm, state)
        assert "涨跌停" not in text
        assert "T+1" not in text

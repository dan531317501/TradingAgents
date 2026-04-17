import pytest

from tradingagents.agents.utils.agent_utils import build_instrument_context


class TestUSContext:
    def test_aapl_preserves_existing_format(self):
        ctx = build_instrument_context("AAPL")
        assert "AAPL" in ctx
        # US bucket must NOT include CN/HK-only terms
        assert "CSRC" not in ctx
        assert "SFC" not in ctx
        assert "CNY" not in ctx
        assert "HKD" not in ctx

    def test_jp_ticker_still_us_bucket(self):
        ctx = build_instrument_context("7203.T")
        assert "7203.T" in ctx
        assert "exchange suffix" in ctx  # legacy expectation


class TestCNContext:
    def test_cn_includes_csrc_currency_regulators(self):
        ctx = build_instrument_context("600519.SH")
        assert "600519.SH" in ctx
        assert "CSRC" in ctx
        assert "中国证监会" in ctx
        assert "CNY" in ctx
        assert "Shanghai" in ctx or "Shenzhen" in ctx
        assert "涨跌停" in ctx or "price limit" in ctx.lower()

    def test_cn_mentions_chinese_news_keywords(self):
        ctx = build_instrument_context("000858.SZ")
        # Hint that news keywords should be Chinese
        assert "Chinese" in ctx or "中文" in ctx


class TestHKContext:
    def test_hk_includes_hkex_sfc_hkd(self):
        ctx = build_instrument_context("00700.HK")
        assert "00700.HK" in ctx
        assert "HKEX" in ctx
        assert "SFC" in ctx
        assert "HKD" in ctx

    def test_hk_mentions_bilingual_news(self):
        ctx = build_instrument_context("00700.HK")
        assert "中文" in ctx or "Chinese" in ctx


class TestCompanyNameInjection:
    def test_resolved_name_appears_in_context(self, monkeypatch):
        monkeypatch.setattr(
            "tradingagents.dataflows.markets.resolve_company_name",
            lambda t: "贵州茅台" if t == "600519.SH" else None,
        )
        ctx = build_instrument_context("600519.SH")
        assert "贵州茅台" in ctx

    def test_no_name_resolved_does_not_break(self, monkeypatch):
        monkeypatch.setattr(
            "tradingagents.dataflows.markets.resolve_company_name",
            lambda t: None,
        )
        ctx = build_instrument_context("600519.SH")
        # Should still produce valid context
        assert "600519.SH" in ctx

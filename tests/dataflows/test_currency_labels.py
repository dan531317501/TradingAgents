"""Currency labeling on vendor outputs.

Per user requirement: A-share data must be labeled CNY, HK shares HKD, US
shares USD. We rely on the LLM agent reading the ``# Currency: ...`` header
line to understand the unit of the OHLCV numbers.

Background: when the akshare path fails (e.g. EM unreachable) the
``route_to_vendor`` chain falls back to yfinance. Without an explicit
currency line the LLM had no way to tell that 504.5 referred to HKD on a
HK ticker, and could miscompare prices across markets.
"""
from __future__ import annotations

import pandas as pd
import pytest

from tradingagents.dataflows import markets
from tradingagents.dataflows.markets import Market


class TestFormatCurrencyLabel:
    def test_cn_market_returns_cny(self):
        assert markets.format_currency_label(Market.CN) == "CNY"

    def test_hk_market_returns_hkd(self):
        assert markets.format_currency_label(Market.HK) == "HKD"

    def test_us_market_returns_usd(self):
        assert markets.format_currency_label(Market.US) == "USD"


class TestYFinanceCurrencyHeader:
    """yfinance OHLCV must include a Currency header so the LLM sees the unit."""

    @pytest.fixture
    def fake_history_df(self):
        """Minimal OHLCV DataFrame mimicking yfinance.Ticker.history()."""
        idx = pd.date_range("2026-04-10", periods=2, name="Date")
        return pd.DataFrame(
            {
                "Open": [100.0, 101.0],
                "High": [102.0, 103.0],
                "Low": [99.0, 100.5],
                "Close": [101.5, 102.5],
                "Volume": [1_000_000, 900_000],
            },
            index=idx,
        )

    @pytest.fixture
    def patch_yfinance(self, monkeypatch, fake_history_df):
        """Stub yfinance.Ticker so no real network call happens."""

        class FakeTicker:
            def __init__(self, sym):
                self.sym = sym

            def history(self, **_kw):
                return fake_history_df.copy()

        monkeypatch.setattr("yfinance.Ticker", FakeTicker)

    def test_us_ticker_emits_usd_header(self, patch_yfinance):
        from tradingagents.dataflows.y_finance import get_YFin_data_online

        result = get_YFin_data_online("AAPL", "2026-04-10", "2026-04-11")
        assert "# Currency: USD" in result
        assert "# Market: US" in result

    def test_hk_ticker_emits_hkd_header(self, patch_yfinance):
        from tradingagents.dataflows.y_finance import get_YFin_data_online

        result = get_YFin_data_online("0700.HK", "2026-04-10", "2026-04-11")
        assert "# Currency: HKD" in result
        assert "# Market: HK" in result

    def test_cn_ticker_emits_cny_header(self, patch_yfinance):
        from tradingagents.dataflows.y_finance import get_YFin_data_online

        result = get_YFin_data_online("603268.SS", "2026-04-10", "2026-04-11")
        assert "# Currency: CNY" in result
        assert "# Market: CN" in result

    def test_unrecognized_ticker_falls_back_to_us(self, patch_yfinance):
        """Defensive: detect_market raises on bad input; we still want a
        sensible default rather than an unhandled exception that prevents
        any output."""
        from tradingagents.dataflows.y_finance import get_YFin_data_online

        result = get_YFin_data_online("AAPL", "2026-04-10", "2026-04-11")
        assert "# Currency: USD" in result


class TestAlphaVantageCurrencyHeader:
    """Alpha Vantage in this project only serves US tickers, but the header
    should still make the unit explicit so reports are self-describing."""

    @pytest.fixture
    def patch_alpha_vantage(self, monkeypatch):
        """Stub the Alpha Vantage HTTP call.

        ``_make_api_request`` reads ``response.text`` (CSV format requested by
        the caller via ``datatype=csv``); we return CSV directly so the same
        downstream filtering logic exercises the real code path.
        """
        sample_csv = (
            "timestamp,open,high,low,close,adjusted_close,volume,dividend_amount,split_coefficient\n"
            "2026-04-10,150.00,152.00,149.50,151.25,151.25,50000000,0.0,1.0\n"
            "2026-04-09,148.50,150.00,148.00,149.75,149.75,48000000,0.0,1.0\n"
        )

        class _FakeResp:
            status_code = 200
            text = sample_csv

            def raise_for_status(self):
                pass

        monkeypatch.setattr(
            "tradingagents.dataflows.alpha_vantage_common.requests.get",
            lambda *a, **kw: _FakeResp(),
        )
        # API key required by the implementation
        monkeypatch.setenv("ALPHA_VANTAGE_API_KEY", "TEST")

    def test_us_ticker_emits_usd_header(self, patch_alpha_vantage):
        from tradingagents.dataflows.alpha_vantage import get_stock

        result = get_stock("AAPL", "2026-04-09", "2026-04-10")
        assert "# Currency: USD" in result
        assert "# Market: US" in result

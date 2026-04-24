from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tradingagents.dataflows.akshare import stock as ak_stock
from tradingagents.dataflows.akshare.common import AkshareEmptyDataError

FIXTURES = Path(__file__).parent.parent / "fixtures" / "akshare"


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    """Skip ``time.sleep`` inside akshare_retry so fallback tests stay fast.

    The retry helper sleeps between attempts; in unit tests we've already
    deterministically stubbed the underlying calls, so the wait adds no
    value and slows the suite to a crawl.
    """
    monkeypatch.setattr("tradingagents.dataflows.akshare.common.time.sleep", lambda *_a, **_kw: None)


@pytest.fixture
def patch_akshare_a_hist(monkeypatch):
    """Patch only the EM endpoint, leave sina to return empty so the chain falls through to EM.

    The vendor chain inside ``_fetch_a_hist`` now prefers sina; when sina is
    unavailable (returns empty / raises) we fall back to ``stock_zh_a_hist``.
    """
    df = pd.read_csv(FIXTURES / "stock_zh_a_hist_600519.csv")
    captured = {}

    def fake(symbol, period, start_date, end_date, adjust):
        captured["symbol"] = symbol
        captured["period"] = period
        captured["start_date"] = start_date
        captured["end_date"] = end_date
        captured["adjust"] = adjust
        return df.copy()

    def empty_sina(**_kw):
        return pd.DataFrame()

    monkeypatch.setattr("akshare.stock_zh_a_hist", fake)
    monkeypatch.setattr("akshare.stock_zh_a_daily", empty_sina)
    return captured


@pytest.fixture
def patch_akshare_a_daily_sina(monkeypatch):
    """Patch the sina endpoint so it returns a known fixture; record call args."""
    df = pd.read_csv(FIXTURES / "stock_zh_a_daily_603268.csv")
    captured = {}

    def fake(symbol, start_date, end_date, adjust):
        captured["symbol"] = symbol
        captured["start_date"] = start_date
        captured["end_date"] = end_date
        captured["adjust"] = adjust
        return df.copy()

    def crashing_em(**_kw):
        raise AssertionError("EM endpoint must not be called when sina succeeds")

    monkeypatch.setattr("akshare.stock_zh_a_daily", fake)
    monkeypatch.setattr("akshare.stock_zh_a_hist", crashing_em)
    return captured


@pytest.fixture
def patch_akshare_hk_hist(monkeypatch):
    df = pd.read_csv(FIXTURES / "stock_hk_hist_00700.csv")
    captured = {}

    def fake(symbol, period, start_date, end_date, adjust):
        captured["symbol"] = symbol
        captured["period"] = period
        captured["start_date"] = start_date
        captured["end_date"] = end_date
        captured["adjust"] = adjust
        return df.copy()

    monkeypatch.setattr("akshare.stock_hk_hist", fake)
    return captured


class TestGetStockDataAShareSinaPrimary:
    """Sina (`stock_zh_a_daily`) is the primary A-share OHLCV source.

    Background: ``stock_zh_a_hist`` (东方财富) returned grossly incorrect qfq
    prices for 603268.SH (showed 19.73 vs real market price 121.22), because
    EM's qfq algorithm misbehaves on tickers that underwent reverse-merger
    restructuring. Sina's adjusted data matches the live market.
    """

    def test_uses_sina_when_available(self, patch_akshare_a_daily_sina):
        result = ak_stock.get_stock_data("603268.SH", "2026-04-10", "2026-04-16")
        # The sina fixture latest close is 121.22; if EM had been called the test
        # would have raised AssertionError from crashing_em.
        assert "121.22" in result
        assert "Currency: CNY" in result

    def test_passes_sina_prefixed_symbol_for_shanghai(self, patch_akshare_a_daily_sina):
        ak_stock.get_stock_data("603268.SH", "2026-04-10", "2026-04-16")
        # sina expects "sh"+code or "sz"+code
        assert patch_akshare_a_daily_sina["symbol"] == "sh603268"

    def test_passes_sina_prefixed_symbol_for_shenzhen(self, patch_akshare_a_daily_sina):
        ak_stock.get_stock_data("000858.SZ", "2026-04-10", "2026-04-16")
        assert patch_akshare_a_daily_sina["symbol"] == "sz000858"

    def test_sina_uses_compact_yyyymmdd_date_format(self, patch_akshare_a_daily_sina):
        ak_stock.get_stock_data("603268.SH", "2026-04-10", "2026-04-16")
        # Sina accepts the same compact YYYYMMDD strings as EM, so we don't
        # do an unnecessary format conversion on the way in.
        assert patch_akshare_a_daily_sina["start_date"] == "20260410"
        assert patch_akshare_a_daily_sina["end_date"] == "20260416"

    def test_sina_uses_qfq_adjust(self, patch_akshare_a_daily_sina):
        ak_stock.get_stock_data("603268.SH", "2026-04-10", "2026-04-16")
        assert patch_akshare_a_daily_sina["adjust"] == "qfq"

    def test_sina_lowercase_columns_normalize_to_canonical(self, patch_akshare_a_daily_sina):
        result = ak_stock.get_stock_data("603268.SH", "2026-04-10", "2026-04-16")
        # CSV header should use canonical English columns regardless of source
        first_line_after_header = result.split("\n\n", 1)[1].splitlines()[0]
        cols = first_line_after_header.split(",")
        assert "Date" in cols
        assert "Open" in cols
        assert "Close" in cols


class TestGetStockDataAShareFallbackToEM:
    def test_falls_back_to_em_when_sina_returns_empty(self, patch_akshare_a_hist):
        """When sina returns empty DataFrame, must fall back to EM.

        ``patch_akshare_a_hist`` mocks EM with the 600519 fixture and stubs
        sina with an empty result, so success here proves the chain.
        """
        result = ak_stock.get_stock_data("600519.SH", "2026-04-10", "2026-04-14")
        assert "1695.50" in result
        assert "Currency: CNY" in result
        # EM was actually invoked
        assert patch_akshare_a_hist["symbol"] == "600519"
        assert patch_akshare_a_hist["adjust"] == "qfq"

    def test_falls_back_to_em_when_sina_raises(self, monkeypatch):
        """Network exceptions from sina must trigger fallback to EM, not abort."""
        em_calls = {"n": 0}

        def crashing_sina(**_kw):
            raise ConnectionError("sina temporarily down")

        df_em = pd.read_csv(FIXTURES / "stock_zh_a_hist_600519.csv")

        def working_em(symbol, period, start_date, end_date, adjust):
            em_calls["n"] += 1
            return df_em.copy()

        monkeypatch.setattr("akshare.stock_zh_a_daily", crashing_sina)
        monkeypatch.setattr("akshare.stock_zh_a_hist", working_em)

        result = ak_stock.get_stock_data("600519.SH", "2026-04-10", "2026-04-14")
        assert "1695.50" in result
        assert em_calls["n"] >= 1

    def test_raises_when_both_sources_fail(self, monkeypatch):
        def empty_sina(**_kw):
            return pd.DataFrame()

        def empty_em(**_kw):
            return pd.DataFrame()

        monkeypatch.setattr("akshare.stock_zh_a_daily", empty_sina)
        monkeypatch.setattr("akshare.stock_zh_a_hist", empty_em)

        with pytest.raises(AkshareEmptyDataError):
            ak_stock.get_stock_data("600519.SH", "2026-04-10", "2026-04-14")


class TestGetStockDataHK:
    def test_returns_csv_with_hkd_header(self, patch_akshare_hk_hist):
        result = ak_stock.get_stock_data("00700.HK", "2026-04-10", "2026-04-14")
        assert "Currency: HKD" in result
        assert "Market: HK" in result
        assert "402.40" in result

    def test_passes_5digit_symbol_to_akshare(self, patch_akshare_hk_hist):
        ak_stock.get_stock_data("00700.HK", "2026-04-10", "2026-04-14")
        assert patch_akshare_hk_hist["symbol"] == "00700"


class TestGetIndicatorWindow:
    def test_returns_indicator_for_trading_days_via_sina(self, monkeypatch, tmp_path):
        # Seed CN trade calendar
        monkeypatch.setattr(
            "tradingagents.dataflows.config.get_config",
            lambda: {"data_cache_dir": str(tmp_path)},
        )
        cal_src = Path(__file__).parent.parent / "fixtures" / "akshare" / "tool_trade_date_hist_sina.csv"
        (tmp_path / "cn_trade_dates.csv").write_text(cal_src.read_text())

        # Provide sina-format OHLCV with English lowercase columns
        np.random.seed(42)
        dates = pd.bdate_range(end="2026-04-15", periods=60)
        df = pd.DataFrame({
            "date": dates,
            "open": 1700 + np.random.randn(60) * 5,
            "high": 1710 + np.random.randn(60) * 5,
            "low": 1690 + np.random.randn(60) * 5,
            "close": 1700 + np.random.randn(60) * 5,
            "volume": 2000000 + np.random.randint(-200000, 200000, 60),
            "amount": 0,
            "outstanding_share": 1252270000,
            "turnover": 0.0,
        })
        monkeypatch.setattr("akshare.stock_zh_a_daily", lambda **kw: df.copy())

        result = ak_stock.get_indicator_window("600519.SH", "rsi", "2026-04-15", look_back_days=3)

        assert "2026-04-15" in result
        assert "2026-04-14" in result
        assert "2026-04-13" in result

    def test_indicator_window_falls_back_when_sina_empty(self, monkeypatch, tmp_path):
        monkeypatch.setattr(
            "tradingagents.dataflows.config.get_config",
            lambda: {"data_cache_dir": str(tmp_path)},
        )
        cal_src = Path(__file__).parent.parent / "fixtures" / "akshare" / "tool_trade_date_hist_sina.csv"
        (tmp_path / "cn_trade_dates.csv").write_text(cal_src.read_text())

        np.random.seed(7)
        dates = pd.bdate_range(end="2026-04-15", periods=60)
        df_em = pd.DataFrame({
            "日期": dates,
            "股票代码": "600519",
            "开盘": 1700 + np.random.randn(60) * 5,
            "收盘": 1700 + np.random.randn(60) * 5,
            "最高": 1710 + np.random.randn(60) * 5,
            "最低": 1690 + np.random.randn(60) * 5,
            "成交量": 2000000 + np.random.randint(-200000, 200000, 60),
            "成交额": 0,
            "振幅": 0,
            "涨跌幅": 0,
            "涨跌额": 0,
            "换手率": 0,
        })
        monkeypatch.setattr("akshare.stock_zh_a_daily", lambda **kw: pd.DataFrame())
        monkeypatch.setattr("akshare.stock_zh_a_hist", lambda **kw: df_em.copy())

        result = ak_stock.get_indicator_window("600519.SH", "rsi", "2026-04-15", look_back_days=3)
        assert "2026-04-15" in result

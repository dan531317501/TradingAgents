from pathlib import Path

import pandas as pd
import pytest

from tradingagents.dataflows.calendars import (
    previous_trading_days,
    _refresh_trade_dates,
    _cache_path,
)
from tradingagents.dataflows.markets import Market

FIXTURES = Path(__file__).parent.parent / "fixtures" / "akshare"


@pytest.fixture
def isolated_cache_dir(tmp_path, monkeypatch):
    """Isolate calendar cache to a tmp dir."""
    monkeypatch.setattr(
        "tradingagents.dataflows.config.get_config",
        lambda: {"data_cache_dir": str(tmp_path)},
    )
    return tmp_path


def _seed_cn_calendar(tmp_path):
    src = pd.read_csv(FIXTURES / "tool_trade_date_hist_sina.csv")
    dest = tmp_path / "cn_trade_dates.csv"
    src.to_csv(dest, index=False)
    return dest


class TestPreviousTradingDaysCN:
    def test_skips_weekends(self, isolated_cache_dir):
        _seed_cn_calendar(isolated_cache_dir)
        # End on Mon 2026-04-13, look back 5 trading days
        # → Mon 4/13, Fri 4/10, Thu 4/9, Wed 4/8, Tue 4/7
        result = previous_trading_days(Market.CN, "2026-04-13", 5)
        assert result == ["2026-04-13", "2026-04-10", "2026-04-09",
                          "2026-04-08", "2026-04-07"]

    def test_skips_qingming_holiday(self, isolated_cache_dir):
        _seed_cn_calendar(isolated_cache_dir)
        # End 2026-04-08, look back 4 → 4/8, 4/7, 4/3, 4/2 (no 4/4 4/5 4/6)
        result = previous_trading_days(Market.CN, "2026-04-08", 4)
        assert result == ["2026-04-08", "2026-04-07", "2026-04-03", "2026-04-02"]

    def test_returns_n_or_fewer_days(self, isolated_cache_dir):
        _seed_cn_calendar(isolated_cache_dir)
        # Ask for 100, only have ~21 in fixture
        result = previous_trading_days(Market.CN, "2026-04-30", 100)
        assert len(result) > 0
        assert len(result) <= 21

    def test_excludes_dates_after_end(self, isolated_cache_dir):
        _seed_cn_calendar(isolated_cache_dir)
        result = previous_trading_days(Market.CN, "2026-04-15", 3)
        # Should be 4/15, 4/14, 4/13 — not 4/16/4/17
        assert "2026-04-16" not in result
        assert "2026-04-17" not in result
        assert result == ["2026-04-15", "2026-04-14", "2026-04-13"]


class TestPreviousTradingDaysUS:
    def test_us_raises_not_implemented(self, isolated_cache_dir):
        with pytest.raises(NotImplementedError):
            previous_trading_days(Market.US, "2026-04-15", 5)


class TestRefreshTradeDates:
    def test_cn_calls_correct_akshare_endpoint(self, isolated_cache_dir, monkeypatch):
        called = {"yes": False}

        def fake_sina():
            called["yes"] = True
            return pd.read_csv(FIXTURES / "tool_trade_date_hist_sina.csv")

        monkeypatch.setattr("akshare.tool_trade_date_hist_sina", fake_sina)
        path = _cache_path(Market.CN)
        _refresh_trade_dates(Market.CN, path)
        assert called["yes"]
        assert path.exists()

    def test_hk_uses_tencent_history(self, isolated_cache_dir, monkeypatch):
        """HK calendar derived from 00700 (Tencent) daily history; uses stock_hk_hist."""
        captured = {}
        df = pd.DataFrame({
            "日期": ["2026-04-13", "2026-04-14", "2026-04-15", "2026-04-16", "2026-04-17"],
            "开盘": [500, 501, 502, 503, 504],
            "收盘": [501, 502, 503, 504, 505],
            "最高": [505, 506, 507, 508, 509],
            "最低": [499, 500, 501, 502, 503],
            "成交量": [10000, 11000, 12000, 13000, 14000],
        })

        def fake_hk_hist(**kwargs):
            captured.update(kwargs)
            return df.copy()

        monkeypatch.setattr("akshare.stock_hk_hist", fake_hk_hist)
        path = _cache_path(Market.HK)
        _refresh_trade_dates(Market.HK, path)
        assert captured["symbol"] == "00700"
        assert captured["period"] == "daily"
        assert path.exists()
        loaded = pd.read_csv(path)
        assert "trade_date" in loaded.columns
        assert len(loaded) == 5

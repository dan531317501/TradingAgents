"""Tests for company_names cache: SQLite + akshare lazy refresh + TTL."""
from __future__ import annotations

import time

import pandas as pd
import pytest

from tradingagents.dataflows import company_names as cn_mod


@pytest.fixture(autouse=True)
def isolated_cache_dir(tmp_path, monkeypatch):
    """Redirect data_cache_dir to a per-test temp dir and clear in-process state."""
    monkeypatch.setattr(
        "tradingagents.dataflows.config.get_config",
        lambda: {"data_cache_dir": str(tmp_path)},
    )
    cn_mod._reset_state_for_tests()
    yield


def _fake_cn_spot_df():
    return pd.DataFrame({
        "代码": ["600519", "000858", "300750"],
        "名称": ["贵州茅台", "五粮液", "宁德时代"],
        "其他": [1, 2, 3],
    })


def _fake_hk_spot_df():
    return pd.DataFrame({
        "代码": ["00700", "09988", "03690"],
        "名称": ["腾讯控股", "阿里巴巴-W", "美团-W"],
    })


class TestResolveCompanyName:
    def test_returns_none_for_us_market(self, monkeypatch):
        cn_calls = {"n": 0}
        def cn_spot():
            cn_calls["n"] += 1
            return _fake_cn_spot_df()
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", cn_spot)

        result = cn_mod.resolve_company_name("AAPL")
        assert result is None
        assert cn_calls["n"] == 0  # never trigger refresh for US

    def test_cn_first_call_triggers_refresh(self, monkeypatch):
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", _fake_cn_spot_df)
        result = cn_mod.resolve_company_name("600519.SH")
        assert result == "贵州茅台"

    def test_cn_second_call_hits_mem_cache(self, monkeypatch):
        calls = {"n": 0}
        def spot():
            calls["n"] += 1
            return _fake_cn_spot_df()
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", spot)

        cn_mod.resolve_company_name("600519.SH")
        cn_mod.resolve_company_name("600519.SH")
        cn_mod.resolve_company_name("000858.SZ")
        assert calls["n"] == 1  # one refresh covers all CN tickers

    def test_cn_persists_to_sqlite_across_restart(self, monkeypatch):
        calls = {"n": 0}
        def spot():
            calls["n"] += 1
            return _fake_cn_spot_df()
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", spot)

        cn_mod.resolve_company_name("600519.SH")
        assert calls["n"] == 1

        cn_mod._reset_state_for_tests()
        result = cn_mod.resolve_company_name("000858.SZ")
        assert result == "五粮液"
        assert calls["n"] == 1  # SQLite hit, no extra akshare call

    def test_hk_uses_hk_spot(self, monkeypatch):
        cn_calls = {"n": 0}
        hk_calls = {"n": 0}
        def cn_spot():
            cn_calls["n"] += 1
            return _fake_cn_spot_df()
        def hk_spot():
            hk_calls["n"] += 1
            return _fake_hk_spot_df()
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", cn_spot)
        monkeypatch.setattr("akshare.stock_hk_spot_em", hk_spot)

        result = cn_mod.resolve_company_name("00700.HK")
        assert result == "腾讯控股"
        assert hk_calls["n"] == 1
        assert cn_calls["n"] == 0  # CN refresh untouched

    def test_unknown_ticker_returns_none(self, monkeypatch):
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", _fake_cn_spot_df)
        result = cn_mod.resolve_company_name("999999.SH")
        assert result is None

    def test_invalid_ticker_returns_none(self):
        # 500000 is not a valid A-share prefix
        assert cn_mod.resolve_company_name("500000") is None

    def test_akshare_failure_returns_none(self, monkeypatch):
        def boom():
            raise RuntimeError("akshare down")
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", boom)
        result = cn_mod.resolve_company_name("600519.SH")
        assert result is None

    def test_ttl_expiration_triggers_refresh(self, monkeypatch):
        calls = {"n": 0}
        def spot():
            calls["n"] += 1
            return _fake_cn_spot_df()
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", spot)

        cn_mod.resolve_company_name("600519.SH")
        assert calls["n"] == 1

        # Force the SQLite refresh_log to be > TTL old.
        cn_mod._reset_state_for_tests()
        cn_mod._force_refresh_log_age_for_tests("CN", time.time() - 8 * 86400)

        cn_mod.resolve_company_name("600519.SH")
        assert calls["n"] == 2  # TTL expired, refresh re-triggered

    def test_within_ttl_no_refresh(self, monkeypatch):
        calls = {"n": 0}
        def spot():
            calls["n"] += 1
            return _fake_cn_spot_df()
        monkeypatch.setattr("akshare.stock_zh_a_spot_em", spot)

        cn_mod.resolve_company_name("600519.SH")
        assert calls["n"] == 1

        cn_mod._reset_state_for_tests()
        # Default refresh_log age (just now) - within 7d TTL
        cn_mod.resolve_company_name("000858.SZ")
        assert calls["n"] == 1  # still no refresh

    def test_returns_none_when_akshare_not_installed(self, monkeypatch):
        """If akshare is not importable, resolution must return None silently
        (never raise ImportError into the caller). Guards against breaking
        the /api/v1/markets/detect endpoint and the CLI ticker prompt when
        the host environment lacks akshare.
        """
        import sys
        # Setting sys.modules[name] = None makes a subsequent `import name`
        # raise ImportError per Python's documented import-system behavior.
        monkeypatch.setitem(sys.modules, "akshare", None)
        # Make sure we hit the refresh path (not a stale mem-cache hit).
        cn_mod._reset_state_for_tests()

        result = cn_mod.resolve_company_name("600519.SH")
        assert result is None

        result_hk = cn_mod.resolve_company_name("00700.HK")
        assert result_hk is None

from pathlib import Path
import akshare
import pandas as pd

from tradingagents.dataflows.akshare import fundamentals as ak_fund

FIXTURES = Path(__file__).parent.parent / "fixtures" / "akshare"


class TestGetFundamentalsAShare:
    def test_returns_text_with_currency_label(self, monkeypatch):
        info_df = pd.read_csv(FIXTURES / "stock_individual_info_em_600519.csv")
        ind_df = pd.read_csv(FIXTURES / "stock_a_indicator_lg_600519.csv")
        monkeypatch.setattr("akshare.stock_individual_info_em", lambda symbol: info_df.copy())
        monkeypatch.setattr(
            akshare,
            "stock_a_indicator_lg",
            lambda symbol: ind_df.copy(),
            raising=False,
        )

        result = ak_fund.get_fundamentals("600519.SH", "2026-04-15")

        assert "Currency: CNY" in result
        assert "Market: CN" in result
        assert "贵州茅台" in result
        assert "28.5" in result  # PE ratio appears

    def test_calls_with_raw_6digit(self, monkeypatch):
        captured = {}
        info_df = pd.read_csv(FIXTURES / "stock_individual_info_em_600519.csv")
        ind_df = pd.read_csv(FIXTURES / "stock_a_indicator_lg_600519.csv")

        def fake_info(symbol):
            captured["symbol"] = symbol
            return info_df.copy()

        monkeypatch.setattr("akshare.stock_individual_info_em", fake_info)
        monkeypatch.setattr(
            akshare,
            "stock_a_indicator_lg",
            lambda s: ind_df.copy(),
            raising=False,
        )

        ak_fund.get_fundamentals("600519.SH", "2026-04-15")
        assert captured["symbol"] == "600519"


class TestGetFundamentalsHK:
    def test_returns_text_with_hkd_label(self, monkeypatch):
        profile_df = pd.read_csv(FIXTURES / "stock_hk_security_profile_00700.csv")
        monkeypatch.setattr("akshare.stock_hk_security_profile_em", lambda symbol: profile_df.copy())

        result = ak_fund.get_fundamentals("00700.HK", "2026-04-15")

        assert "Currency: HKD" in result
        assert "Market: HK" in result
        assert "腾讯控股" in result


class TestBalanceSheetAShare:
    def test_filters_by_curr_date(self, monkeypatch):
        bs_df = pd.read_csv(FIXTURES / "stock_balance_sheet_em_600519.csv")
        monkeypatch.setattr(
            "akshare.stock_balance_sheet_by_report_em",
            lambda symbol: bs_df.copy(),
        )

        # curr_date = 2025-09-30 → only rows on/before should appear
        result = ak_fund.get_balance_sheet("600519.SH", "quarterly", "2025-09-30")

        assert "Currency: CNY" in result
        assert "2025-09-30" in result
        assert "2025-06-30" in result
        assert "2025-12-31" not in result   # filtered out (after curr_date)


class TestBalanceSheetHK:
    def test_calls_with_chinese_indicator(self, monkeypatch):
        captured = {}
        bs_df = pd.read_csv(FIXTURES / "stock_financial_hk_report_00700_balance.csv")

        def fake(stock, symbol, indicator):
            captured["stock"] = stock
            captured["symbol"] = symbol
            captured["indicator"] = indicator
            return bs_df.copy()

        monkeypatch.setattr("akshare.stock_financial_hk_report_em", fake)

        result = ak_fund.get_balance_sheet("00700.HK", "annual", "2025-12-31")

        assert captured["stock"] == "00700"
        assert captured["symbol"] == "资产负债表"
        assert captured["indicator"] == "年度"
        assert "Currency: HKD" in result


class TestInsiderTransactionsCN:
    def test_returns_explanatory_string_not_exception(self):
        result = ak_fund.get_insider_transactions("600519.SH")
        assert "A-share" in result or "A 股" in result
        assert "shareholders" in result.lower() or "股东" in result

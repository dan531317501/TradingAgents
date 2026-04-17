from pathlib import Path
import pandas as pd
import pytest

from tradingagents.dataflows.akshare import stock as ak_stock
from tradingagents.dataflows.akshare.common import AkshareEmptyDataError

FIXTURES = Path(__file__).parent.parent / "fixtures" / "akshare"


@pytest.fixture
def patch_akshare_a_hist(monkeypatch):
    df = pd.read_csv(FIXTURES / "stock_zh_a_hist_600519.csv")
    captured = {}

    def fake(symbol, period, start_date, end_date, adjust):
        captured["symbol"] = symbol
        captured["period"] = period
        captured["start_date"] = start_date
        captured["end_date"] = end_date
        captured["adjust"] = adjust
        return df.copy()

    monkeypatch.setattr("akshare.stock_zh_a_hist", fake)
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


class TestGetStockDataAShare:
    def test_returns_csv_with_currency_header(self, patch_akshare_a_hist):
        result = ak_stock.get_stock_data("600519.SH", "2026-04-10", "2026-04-14")
        assert "Currency: CNY" in result
        assert "Market: CN" in result
        assert "600519" in result
        assert "1695.50" in result  # data row

    def test_passes_raw_symbol_without_suffix(self, patch_akshare_a_hist):
        ak_stock.get_stock_data("600519.SH", "2026-04-10", "2026-04-14")
        assert patch_akshare_a_hist["symbol"] == "600519"  # no .SH

    def test_uses_qfq_adjustment(self, patch_akshare_a_hist):
        ak_stock.get_stock_data("600519.SH", "2026-04-10", "2026-04-14")
        assert patch_akshare_a_hist["adjust"] == "qfq"

    def test_passes_dates_in_yyyymmdd_format(self, patch_akshare_a_hist):
        ak_stock.get_stock_data("600519.SH", "2026-04-10", "2026-04-14")
        assert patch_akshare_a_hist["start_date"] == "20260410"
        assert patch_akshare_a_hist["end_date"] == "20260414"


class TestGetStockDataHK:
    def test_returns_csv_with_hkd_header(self, patch_akshare_hk_hist):
        result = ak_stock.get_stock_data("00700.HK", "2026-04-10", "2026-04-14")
        assert "Currency: HKD" in result
        assert "Market: HK" in result
        assert "402.40" in result

    def test_passes_5digit_symbol_to_akshare(self, patch_akshare_hk_hist):
        ak_stock.get_stock_data("00700.HK", "2026-04-10", "2026-04-14")
        assert patch_akshare_hk_hist["symbol"] == "00700"


class TestGetStockDataEmpty:
    def test_raises_empty_data_error(self, monkeypatch):
        monkeypatch.setattr(
            "akshare.stock_zh_a_hist",
            lambda **kw: pd.DataFrame(),
        )
        with pytest.raises(AkshareEmptyDataError):
            ak_stock.get_stock_data("600519.SH", "2026-04-10", "2026-04-14")

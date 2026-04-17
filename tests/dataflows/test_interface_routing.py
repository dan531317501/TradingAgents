import pytest

from tradingagents.dataflows.interface import (
    route_to_vendor,
    get_market_vendor_chain,
)
from tradingagents.dataflows.markets import Market


@pytest.fixture
def mock_vendors(monkeypatch):
    """Replace VENDOR_METHODS get_stock_data implementations with mocks that record calls."""
    calls = []

    def make_mock(vendor_name):
        def fn(symbol, start, end):
            calls.append((vendor_name, symbol, start, end))
            return f"data from {vendor_name} for {symbol}"
        return fn

    fake_yfinance = make_mock("yfinance")
    fake_alpha = make_mock("alpha_vantage")
    fake_akshare = make_mock("akshare")

    new_methods = {
        "get_stock_data": {
            "yfinance": fake_yfinance,
            "alpha_vantage": fake_alpha,
            "akshare": fake_akshare,
        },
    }
    monkeypatch.setattr(
        "tradingagents.dataflows.interface.VENDOR_METHODS",
        new_methods,
    )
    return calls


class TestMarketVendorRouting:
    def test_us_ticker_uses_yfinance_by_default(self, mock_vendors, monkeypatch):
        monkeypatch.setattr(
            "tradingagents.dataflows.interface.get_config",
            lambda: {
                "data_vendors": {"core_stock_apis": "yfinance"},
                "market_vendors": {"CN": {}, "HK": {}, "US": {}},
            },
        )
        result = route_to_vendor("get_stock_data", "AAPL", "2026-04-10", "2026-04-14")
        assert mock_vendors[0][0] == "yfinance"
        assert mock_vendors[0][1] == "AAPL"

    def test_cn_ticker_routes_to_akshare(self, mock_vendors, monkeypatch):
        monkeypatch.setattr(
            "tradingagents.dataflows.interface.get_config",
            lambda: {
                "data_vendors": {"core_stock_apis": "yfinance"},
                "market_vendors": {
                    "CN": {"core_stock_apis": "akshare"},
                    "HK": {},
                    "US": {},
                },
            },
        )
        route_to_vendor("get_stock_data", "600519.SH", "2026-04-10", "2026-04-14")
        assert mock_vendors[0][0] == "akshare"
        assert mock_vendors[0][1] == "600519"  # adapted to vendor format

    def test_hk_ticker_falls_back_yfinance_when_akshare_fails(self, monkeypatch):
        from tradingagents.dataflows.akshare.common import AkshareEmptyDataError

        akshare_calls = []
        yfinance_calls = []

        def failing_akshare(symbol, start, end):
            akshare_calls.append(symbol)
            raise AkshareEmptyDataError("no data")

        def working_yfinance(symbol, start, end):
            yfinance_calls.append(symbol)
            return "yfinance data"

        monkeypatch.setattr(
            "tradingagents.dataflows.interface.VENDOR_METHODS",
            {"get_stock_data": {"akshare": failing_akshare, "yfinance": working_yfinance}},
        )
        monkeypatch.setattr(
            "tradingagents.dataflows.interface.get_config",
            lambda: {
                "data_vendors": {"core_stock_apis": "yfinance"},
                "market_vendors": {
                    "HK": {"core_stock_apis": "akshare,yfinance"},
                    "CN": {}, "US": {},
                },
            },
        )

        result = route_to_vendor("get_stock_data", "00700.HK", "2026-04-10", "2026-04-14")

        assert akshare_calls == ["00700"]                  # tried first, failed
        assert yfinance_calls == ["0700.HK"]              # fallback succeeded
        assert result == "yfinance data"

    def test_falls_back_on_generic_exception(self, monkeypatch):
        """Production resilience: a vendor raising an unexpected error should
        not abort the chain; the next vendor must still be tried.
        """
        akshare_calls = []
        yfinance_calls = []

        def crashing_akshare(symbol, start, end):
            akshare_calls.append(symbol)
            raise RuntimeError("upstream HTTP 500")

        def working_yfinance(symbol, start, end):
            yfinance_calls.append(symbol)
            return "yfinance recovered"

        monkeypatch.setattr(
            "tradingagents.dataflows.interface.VENDOR_METHODS",
            {"get_stock_data": {"akshare": crashing_akshare, "yfinance": working_yfinance}},
        )
        monkeypatch.setattr(
            "tradingagents.dataflows.interface.get_config",
            lambda: {
                "data_vendors": {"core_stock_apis": "yfinance"},
                "market_vendors": {
                    "HK": {"core_stock_apis": "akshare,yfinance"},
                    "CN": {}, "US": {},
                },
            },
        )

        result = route_to_vendor("get_stock_data", "00700.HK", "2026-04-10", "2026-04-14")

        assert akshare_calls == ["00700"]
        assert yfinance_calls == ["0700.HK"]
        assert result == "yfinance recovered"

    def test_raises_when_all_vendors_fail_with_generic_exceptions(self, monkeypatch):
        def crashing(symbol, start, end):
            raise RuntimeError("network down")

        monkeypatch.setattr(
            "tradingagents.dataflows.interface.VENDOR_METHODS",
            {"get_stock_data": {"akshare": crashing, "yfinance": crashing}},
        )
        monkeypatch.setattr(
            "tradingagents.dataflows.interface.get_config",
            lambda: {
                "data_vendors": {"core_stock_apis": "yfinance"},
                "market_vendors": {
                    "HK": {"core_stock_apis": "akshare,yfinance"},
                    "CN": {}, "US": {},
                },
            },
        )

        with pytest.raises(RuntimeError, match="All vendors exhausted"):
            route_to_vendor("get_stock_data", "00700.HK", "2026-04-10", "2026-04-14")

    def test_unsupported_market_for_vendor_skips_to_next(self, monkeypatch):
        # akshare doesn't serve US → should skip to yfinance
        akshare_calls = []
        yfinance_calls = []

        def fake_akshare(symbol, start, end):
            akshare_calls.append(symbol)
            return "should not be called for US"

        def fake_yfinance(symbol, start, end):
            yfinance_calls.append(symbol)
            return "yfinance data"

        monkeypatch.setattr(
            "tradingagents.dataflows.interface.VENDOR_METHODS",
            {"get_stock_data": {"akshare": fake_akshare, "yfinance": fake_yfinance}},
        )
        monkeypatch.setattr(
            "tradingagents.dataflows.interface.get_config",
            lambda: {
                "data_vendors": {"core_stock_apis": "yfinance"},
                "market_vendors": {
                    "US": {"core_stock_apis": "akshare,yfinance"},  # akshare won't serve US
                    "CN": {}, "HK": {},
                },
            },
        )
        result = route_to_vendor("get_stock_data", "AAPL", "2026-04-10", "2026-04-14")

        assert akshare_calls == []           # akshare skipped (UnsupportedMarketError)
        assert yfinance_calls == ["AAPL"]
        assert result == "yfinance data"


class TestGetMarketVendorChain:
    def test_market_override_wins_over_legacy(self, monkeypatch):
        monkeypatch.setattr(
            "tradingagents.dataflows.interface.get_config",
            lambda: {
                "data_vendors": {"core_stock_apis": "yfinance"},
                "market_vendors": {
                    "CN": {"core_stock_apis": "akshare,yfinance"},
                    "HK": {}, "US": {},
                },
            },
        )
        chain = get_market_vendor_chain("get_stock_data", Market.CN)
        assert chain == ["akshare", "yfinance"]

    def test_empty_market_falls_back_to_legacy(self, monkeypatch):
        monkeypatch.setattr(
            "tradingagents.dataflows.interface.get_config",
            lambda: {
                "data_vendors": {"core_stock_apis": "alpha_vantage,yfinance"},
                "market_vendors": {"CN": {}, "HK": {}, "US": {}},
            },
        )
        chain = get_market_vendor_chain("get_stock_data", Market.US)
        assert chain == ["alpha_vantage", "yfinance"]

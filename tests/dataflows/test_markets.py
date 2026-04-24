import pytest

from tradingagents.dataflows.markets import (
    Market,
    UnsupportedMarketError,
    _set_name_cache,
    detect_market,
    normalize_ticker,
    resolve_company_name,
    to_vendor_symbol,
)


class TestDetectMarket:
    """Verify the actual classification rules per spec §3.1."""

    @pytest.mark.parametrize("raw,expected", [
        ("600519", Market.CN),       # Shanghai main board
        ("688981", Market.CN),       # STAR market
        ("000858", Market.CN),       # Shenzhen main board
        ("300750", Market.CN),       # ChiNext
        ("200002", Market.CN),       # Shenzhen B-share
        ("900901", Market.CN),       # Shanghai B-share
        ("600519.SH", Market.CN),
        ("000858.SZ", Market.CN),
        ("600519.SS", Market.CN),    # yfinance-style alias
        ("00700", Market.HK),
        ("0700", Market.HK),
        ("700", Market.HK),
        ("00700.HK", Market.HK),
        ("AAPL", Market.US),
        ("SPY", Market.US),
        ("BRK-B", Market.US),
        ("7203.T", Market.US),       # non-CN/HK with suffix → US bucket
        ("CNC.TO", Market.US),
        ("BARC.L", Market.US),
    ])
    def test_known_inputs(self, raw, expected):
        assert detect_market(raw) == expected

    def test_invalid_6digit_first_char_rejected(self):
        # 500000 starts with 5 → not in {0,2,3,6,9} for A-share main/B/STAR/ChiNext
        with pytest.raises(ValueError):
            detect_market("500000")

    def test_empty_input_rejected(self):
        with pytest.raises(ValueError):
            detect_market("")

    def test_whitespace_only_rejected(self):
        with pytest.raises(ValueError):
            detect_market("   ")


class TestNormalizeTicker:
    @pytest.mark.parametrize("raw,expected", [
        ("600519", "600519.SH"),
        ("  600519  ", "600519.SH"),
        ("600519.sh", "600519.SH"),
        ("600519.SS", "600519.SH"),       # yfinance-style → canonical
        ("000858", "000858.SZ"),
        ("300750", "300750.SZ"),
        ("688981", "688981.SH"),
        ("0700", "00700.HK"),             # pad 4-digit → 5
        ("700", "00700.HK"),              # pad 3-digit → 5
        ("00700", "00700.HK"),            # already 5
        ("00700.HK", "00700.HK"),
        ("00700.hk", "00700.HK"),
        ("aapl", "AAPL"),
        ("AAPL", "AAPL"),
        ("brk-b", "BRK-B"),
        ("7203.t", "7203.T"),
    ])
    def test_normalize(self, raw, expected):
        assert normalize_ticker(raw) == expected

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            normalize_ticker("")

    @pytest.mark.parametrize("raw", [
        "500000",   # first digit 5 not in {0,2,3,6,9}
        "100000",   # first digit 1 not allowed
    ])
    def test_invalid_6digit_raises(self, raw):
        with pytest.raises(ValueError):
            normalize_ticker(raw)


class TestResolveCompanyName:
    def test_unknown_returns_none(self):
        assert resolve_company_name("AAPL") is None  # not seeded

    def test_invalid_returns_none(self):
        assert resolve_company_name("") is None
        assert resolve_company_name("500000") is None

    def test_seeded_lookup(self):
        _set_name_cache("600519", "贵州茅台")
        assert resolve_company_name("600519") == "贵州茅台"
        assert resolve_company_name("600519.SH") == "贵州茅台"  # canonicalization


class TestToVendorSymbol:
    @pytest.mark.parametrize("ticker,vendor,expected", [
        # akshare needs raw symbol (no suffix)
        ("600519.SH", "akshare", "600519"),
        ("000858.SZ", "akshare", "000858"),
        ("00700.HK", "akshare", "00700"),
        # yfinance HK uses 4-digit + .HK; A-share uses .SS/.SZ
        ("00700.HK", "yfinance", "0700.HK"),
        ("600519.SH", "yfinance", "600519.SS"),
        ("000858.SZ", "yfinance", "000858.SZ"),
        ("AAPL", "yfinance", "AAPL"),
        ("AAPL", "alpha_vantage", "AAPL"),
        ("7203.T", "yfinance", "7203.T"),
    ])
    def test_supported(self, ticker, vendor, expected):
        assert to_vendor_symbol(ticker, vendor) == expected

    @pytest.mark.parametrize("ticker,vendor", [
        ("AAPL", "akshare"),                  # akshare doesn't serve US
        ("00700.HK", "alpha_vantage"),        # alpha_vantage doesn't serve HK
        ("600519.SH", "alpha_vantage"),       # alpha_vantage doesn't serve A-share
        ("7203.T", "akshare"),                # akshare doesn't serve other markets
    ])
    def test_unsupported_raises(self, ticker, vendor):
        with pytest.raises(UnsupportedMarketError):
            to_vendor_symbol(ticker, vendor)

    @pytest.mark.parametrize("ticker,vendor", [
        # akshare format inputs must round-trip to themselves; otherwise
        # ``route_to_vendor`` adapts canonical→vendor once, then the inner
        # ``get_*`` adapter would slice off the last 3 chars again
        # (e.g. "603268" → "603", which silently fails inside akshare and
        # silently falls through to yfinance).
        ("603268", "akshare"),
        ("600519", "akshare"),
        ("000858", "akshare"),
        ("00700", "akshare"),
        # yfinance format inputs must also be idempotent.
        ("0700.HK", "yfinance"),
        ("600519.SS", "yfinance"),
        ("000858.SZ", "yfinance"),
        ("AAPL", "yfinance"),
        ("AAPL", "alpha_vantage"),
    ])
    def test_idempotent_when_already_in_vendor_format(self, ticker, vendor):
        once = to_vendor_symbol(ticker, vendor)
        twice = to_vendor_symbol(once, vendor)
        assert once == twice == ticker, (
            f"to_vendor_symbol({ticker!r}, {vendor!r}) must be idempotent: "
            f"got {once!r} after first call, {twice!r} after second."
        )

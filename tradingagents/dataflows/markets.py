"""Market detection, ticker normalization, and vendor format adaptation.

Internal canonical ticker formats (per spec §3.1):
  - US:  Plain symbol, no suffix      (e.g. AAPL, BRK-B, 7203.T)
  - HK:  5-digit zero-padded + .HK    (e.g. 00700.HK)
  - CN:  6-digit + .SH or .SZ         (e.g. 600519.SH, 000858.SZ)

`detect_market` returns Market.US for any non-CN/HK ticker (including
international markets like 7203.T or CNC.TO that continue to use yfinance
without dedicated optimization in this iteration).
"""
from __future__ import annotations

from enum import Enum
from typing import Optional


class Market(str, Enum):
    US = "US"
    HK = "HK"
    CN = "CN"


class UnsupportedMarketError(Exception):
    """Raised when a vendor cannot serve the market of the given ticker.

    Caught by `route_to_vendor` to trigger fallback to the next vendor
    in the chain.
    """


# A-share exchange routing by 6-digit first character / prefix.
# Per Shanghai/Shenzhen exchange rules:
#   6xx, 9xx        → Shanghai (.SH)   (main board, B-share)
#   688/689         → Shanghai STAR market (.SH)
#   0xx, 200, 300   → Shenzhen (.SZ)   (main board, B-share, ChiNext)
_CN_SH_PREFIXES = ("6", "9")
_VALID_CN_FIRST_CHARS = set("0236" + "9")  # {0,2,3,6,9}


def _classify_cn_6digit(code: str) -> str:
    """Return suffix '.SH' or '.SZ' for a 6-digit A-share code, or raise."""
    if not code.isdigit() or len(code) != 6:
        raise ValueError(f"Not a 6-digit code: {code!r}")
    first = code[0]
    if first not in _VALID_CN_FIRST_CHARS:
        raise ValueError(
            f"Invalid A-share 6-digit code {code!r}: first digit must be one of 0/2/3/6/9"
        )
    if first in _CN_SH_PREFIXES:
        return ".SH"
    return ".SZ"


def detect_market(raw_ticker: Optional[str]) -> Market:
    """Detect the market from a raw or normalized ticker. Raises ValueError on invalid input."""
    if not raw_ticker or not raw_ticker.strip():
        raise ValueError("Empty ticker")
    t = raw_ticker.strip().upper()

    # 1. Already-suffixed inputs take precedence (canonical or yfinance-alias)
    if t.endswith(".HK"):
        return Market.HK
    if t.endswith(".SH") or t.endswith(".SS") or t.endswith(".SZ"):
        return Market.CN

    # 2. Pure digits: 6-digit → CN; 1-5 digit → HK
    if t.isdigit():
        if len(t) == 6:
            _classify_cn_6digit(t)  # validate; raises if invalid prefix
            return Market.CN
        if 1 <= len(t) <= 5:
            return Market.HK
        raise ValueError(f"Numeric ticker of length {len(t)} not recognized: {t!r}")

    # 3. Anything containing letters (with or without other suffix) → US bucket.
    return Market.US


def normalize_ticker(raw_ticker: Optional[str]) -> str:
    """Return the canonical internal ticker form. Raises ValueError on invalid input."""
    if not raw_ticker or not raw_ticker.strip():
        raise ValueError("Empty ticker")
    t = raw_ticker.strip().upper()

    # HK: 5-digit zero-pad + .HK
    if t.endswith(".HK"):
        digits = t[:-3]
        if not digits.isdigit():
            raise ValueError(f"Invalid HK ticker {raw_ticker!r}: non-numeric prefix")
        return f"{digits.zfill(5)}.HK"

    # CN with suffix: normalize .SS → .SH; uppercase
    if t.endswith(".SS"):
        return t[:-3] + ".SH"
    if t.endswith(".SH") or t.endswith(".SZ"):
        return t

    # Pure digits
    if t.isdigit():
        if len(t) == 6:
            return t + _classify_cn_6digit(t)
        if 1 <= len(t) <= 5:
            return t.zfill(5) + ".HK"
        raise ValueError(f"Numeric ticker of length {len(t)} not recognized")

    # Otherwise (US bucket): uppercase as-is
    return t


# market → ISO 4217 currency code used as the trading unit on that market.
# Reports / LLM agents consume the ``# Currency: ...`` header so they don't
# accidentally compare prices in different units (e.g. HKD vs CNY).
_MARKET_CURRENCY = {
    Market.CN: "CNY",
    Market.HK: "HKD",
    Market.US: "USD",
}


def format_currency_label(market: Market) -> str:
    """Return the ISO 4217 currency code for a market (CN→CNY, HK→HKD, US→USD).

    Used by every OHLCV vendor wrapper (akshare, yfinance, alpha_vantage)
    so the output header consistently advertises the price unit.
    """
    return _MARKET_CURRENCY[market]


def detect_market_safely(raw_ticker: Optional[str], default: Market = Market.US) -> Market:
    """Like ``detect_market`` but never raises.

    Vendor adapters (yfinance, alpha_vantage) shouldn't blow up the caller
    just because an unusual ticker can't be classified — the LLM still
    needs the OHLCV data; the worst case is mislabeling currency for an
    international ticker, which is acceptable as a default.
    """
    try:
        return detect_market(raw_ticker)
    except (ValueError, AttributeError):
        return default


# vendor → set of supported markets
_VENDOR_MARKETS = {
    "akshare": {Market.CN, Market.HK},
    "yfinance": {Market.US, Market.HK, Market.CN},  # yfinance covers CN OHLCV via .SS, HK via .HK
    "alpha_vantage": {Market.US},                    # Alpha Vantage US only in our integration
}


def to_vendor_symbol(ticker: str, vendor: str) -> str:
    """Convert a canonical internal ticker to the symbol the given vendor expects.

    Idempotent: passing an already-vendor-formatted symbol returns it unchanged.
    This matters because ``route_to_vendor`` adapts the canonical ticker once
    and the inner vendor wrapper (e.g. ``akshare.get_stock_data``) calls this
    again — the second call must be a no-op rather than a destructive slice
    (e.g. "603268" → "603", which used to fall through to yfinance silently).

    Raises UnsupportedMarketError if the vendor doesn't serve the market.
    """
    t = ticker.strip().upper()
    market = detect_market(t)
    supported = _VENDOR_MARKETS.get(vendor, set())
    if market not in supported:
        raise UnsupportedMarketError(
            f"Vendor {vendor!r} does not support market {market.value} (ticker {ticker!r})"
        )

    if vendor == "akshare":
        # akshare uses raw digits (no suffix)
        if market == Market.HK:
            if t.endswith(".HK"):
                return t[:-3]   # strip .HK, keep zero-padded 5-digit
            return t            # already raw 1-5 digit
        if market == Market.CN:
            if t.endswith((".SH", ".SZ", ".SS")):
                return t[:-3]   # strip suffix, keep 6-digit
            return t            # already raw 6-digit

    if vendor == "yfinance":
        if market == Market.HK:
            # yfinance accepts both 0700.HK and 00700.HK; normalize to 4-digit form for cleanliness
            digits = (t[:-3] if t.endswith(".HK") else t).lstrip("0") or "0"
            digits = digits.zfill(4)
            return f"{digits}.HK"
        if market == Market.CN:
            # yfinance uses .SS for Shanghai, .SZ for Shenzhen.
            # Already-yfinance inputs (.SS / .SZ) round-trip unchanged;
            # canonical .SH gets remapped to .SS.
            if t.endswith((".SS", ".SZ")):
                return t
            if t.endswith(".SH"):
                return t[:-3] + ".SS"
            # Bare 6-digit canonical is rare here but treat the same as
            # ``normalize_ticker`` would: shanghai prefixes (6/9) → .SS,
            # everything else → .SZ.
            suffix = ".SS" if t[0] in _CN_SH_PREFIXES else ".SZ"
            return f"{t}{suffix}"
        return t  # US: AAPL, 7203.T, etc.

    if vendor == "alpha_vantage":
        return t  # US only


# ---- Company name resolution ----
# Real implementation lives in company_names.py (SQLite + akshare lazy refresh
# + 7-day TTL). Indirected here to avoid an import cycle: company_names.py
# imports from this module.


def resolve_company_name(ticker: str) -> Optional[str]:
    """Resolve ticker → company display name (best-effort, may return None).

    See ``tradingagents.dataflows.company_names.resolve_company_name`` for
    cache + refresh behavior. Returns None for invalid/US tickers and on
    network/storage failures.
    """
    from tradingagents.dataflows.company_names import resolve_company_name as _impl
    return _impl(ticker)


def _set_name_cache(ticker: str, name: str) -> None:
    """Test/seeding helper retained for legacy tests in tests/agents.

    Writes directly into the in-process cache of company_names; will be
    overwritten on the next refresh trigger.
    """
    from tradingagents.dataflows.company_names import _mem_cache
    _mem_cache[normalize_ticker(ticker)] = name

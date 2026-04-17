import logging
from typing import Annotated

# Import from vendor-specific modules
from .y_finance import (
    get_YFin_data_online,
    get_stock_stats_indicators_window,
    get_fundamentals as get_yfinance_fundamentals,
    get_balance_sheet as get_yfinance_balance_sheet,
    get_cashflow as get_yfinance_cashflow,
    get_income_statement as get_yfinance_income_statement,
    get_insider_transactions as get_yfinance_insider_transactions,
)
from .yfinance_news import get_news_yfinance, get_global_news_yfinance
from .alpha_vantage import (
    get_stock as get_alpha_vantage_stock,
    get_indicator as get_alpha_vantage_indicator,
    get_fundamentals as get_alpha_vantage_fundamentals,
    get_balance_sheet as get_alpha_vantage_balance_sheet,
    get_cashflow as get_alpha_vantage_cashflow,
    get_income_statement as get_alpha_vantage_income_statement,
    get_insider_transactions as get_alpha_vantage_insider_transactions,
    get_news as get_alpha_vantage_news,
    get_global_news as get_alpha_vantage_global_news,
)
from .alpha_vantage_common import AlphaVantageRateLimitError
from .akshare import (
    get_stock_data as get_akshare_stock,
    get_indicator_window as get_akshare_indicator,
    get_fundamentals as get_akshare_fundamentals,
    get_balance_sheet as get_akshare_balance_sheet,
    get_cashflow as get_akshare_cashflow,
    get_income_statement as get_akshare_income_statement,
    get_insider_transactions as get_akshare_insider,
    get_news as get_akshare_news,
    get_global_news as get_akshare_global_news,
)
from .akshare.common import AkshareEmptyDataError
from .markets import (
    Market,
    UnsupportedMarketError,
    detect_market,
    to_vendor_symbol,
)

from .config import get_config

logger = logging.getLogger(__name__)

TOOLS_CATEGORIES = {
    "core_stock_apis": {
        "description": "OHLCV stock price data",
        "tools": ["get_stock_data"],
    },
    "technical_indicators": {
        "description": "Technical analysis indicators",
        "tools": ["get_indicators"],
    },
    "fundamental_data": {
        "description": "Company fundamentals",
        "tools": ["get_fundamentals", "get_balance_sheet", "get_cashflow", "get_income_statement"],
    },
    "news_data": {
        "description": "News and insider data",
        "tools": ["get_news", "get_global_news", "get_insider_transactions"],
    },
}

VENDOR_METHODS = {
    "get_stock_data": {
        "alpha_vantage": get_alpha_vantage_stock,
        "yfinance": get_YFin_data_online,
        "akshare": get_akshare_stock,
    },
    "get_indicators": {
        "alpha_vantage": get_alpha_vantage_indicator,
        "yfinance": get_stock_stats_indicators_window,
        "akshare": get_akshare_indicator,
    },
    "get_fundamentals": {
        "alpha_vantage": get_alpha_vantage_fundamentals,
        "yfinance": get_yfinance_fundamentals,
        "akshare": get_akshare_fundamentals,
    },
    "get_balance_sheet": {
        "alpha_vantage": get_alpha_vantage_balance_sheet,
        "yfinance": get_yfinance_balance_sheet,
        "akshare": get_akshare_balance_sheet,
    },
    "get_cashflow": {
        "alpha_vantage": get_alpha_vantage_cashflow,
        "yfinance": get_yfinance_cashflow,
        "akshare": get_akshare_cashflow,
    },
    "get_income_statement": {
        "alpha_vantage": get_alpha_vantage_income_statement,
        "yfinance": get_yfinance_income_statement,
        "akshare": get_akshare_income_statement,
    },
    "get_news": {
        "alpha_vantage": get_alpha_vantage_news,
        "yfinance": get_news_yfinance,
        "akshare": get_akshare_news,
    },
    "get_global_news": {
        "yfinance": get_global_news_yfinance,
        "alpha_vantage": get_alpha_vantage_global_news,
        "akshare": get_akshare_global_news,
    },
    "get_insider_transactions": {
        "alpha_vantage": get_alpha_vantage_insider_transactions,
        "yfinance": get_yfinance_insider_transactions,
        "akshare": get_akshare_insider,
    },
}


def get_category_for_method(method: str) -> str:
    for category, info in TOOLS_CATEGORIES.items():
        if method in info["tools"]:
            return category
    raise ValueError(f"Method '{method}' not found in any category")


def get_market_vendor_chain(method: str, market: Market) -> list[str]:
    """Resolve the vendor priority chain for a given (method, market).

    Priority:
      1. config['market_vendors'][market.value][category]
      2. config['data_vendors'][category]               (legacy)
      3. all available vendors for this method          (defensive default)
    """
    config = get_config()
    category = get_category_for_method(method)

    market_cfg = config.get("market_vendors", {}).get(market.value, {})
    if category in market_cfg:
        return [v.strip() for v in market_cfg[category].split(",") if v.strip()]

    legacy = config.get("data_vendors", {}).get(category)
    if legacy:
        return [v.strip() for v in legacy.split(",") if v.strip()]

    return list(VENDOR_METHODS[method].keys())


def get_vendor(category: str, method: str = None) -> str:
    """Backward-compat wrapper: returns first vendor for category at US market."""
    config = get_config()
    if method:
        tool_vendors = config.get("tool_vendors", {})
        if method in tool_vendors:
            return tool_vendors[method]
    return config.get("data_vendors", {}).get(category, "default")


def _adapt_args_for_vendor(method: str, vendor: str, args: tuple) -> tuple:
    """Convert the leading positional argument (ticker) to the vendor's native form.

    Methods that don't accept a ticker first (like get_global_news) are passed
    through unchanged.
    """
    if method == "get_global_news":
        return args
    if not args:
        return args
    head = args[0]
    if not isinstance(head, str):
        return args
    try:
        adapted = to_vendor_symbol(head, vendor)
    except UnsupportedMarketError:
        raise
    return (adapted,) + args[1:]


def route_to_vendor(method: str, *args, **kwargs):
    """Route a method call to the configured vendor chain, with fallback support."""
    if method not in VENDOR_METHODS:
        raise ValueError(f"Method '{method}' not supported")

    # Determine market from leading ticker argument; default US for global methods.
    if method == "get_global_news":
        market = Market.US
    else:
        head = args[0] if args else kwargs.get("ticker") or kwargs.get("symbol")
        try:
            market = detect_market(head) if head else Market.US
        except ValueError:
            market = Market.US

    primary_chain = get_market_vendor_chain(method, market)
    all_available = list(VENDOR_METHODS[method].keys())
    fallback_chain = primary_chain + [v for v in all_available if v not in primary_chain]

    last_exc: Exception | None = None
    for vendor in fallback_chain:
        if vendor not in VENDOR_METHODS[method]:
            continue
        impl = VENDOR_METHODS[method][vendor]
        impl_func = impl[0] if isinstance(impl, list) else impl
        try:
            adapted_args = _adapt_args_for_vendor(method, vendor, args)
        except UnsupportedMarketError:
            continue  # Vendor cannot serve this market; try next
        try:
            return impl_func(*adapted_args, **kwargs)
        except (AlphaVantageRateLimitError, AkshareEmptyDataError, UnsupportedMarketError) as e:
            # Expected fallback signals (rate-limit, empty result, market mismatch).
            last_exc = e
            logger.info(
                "Vendor '%s' returned no data for '%s' on %s, trying next: %s",
                vendor, method, market.value, e,
            )
            continue
        except Exception as e:
            # Unexpected vendor error (network 5xx, parse error, missing API key,
            # etc.). Log a warning so operators can investigate, then attempt the
            # next vendor in the chain rather than aborting the entire analysis.
            last_exc = e
            logger.warning(
                "Vendor '%s' for '%s' on %s raised %s: %s. Falling back to next vendor.",
                vendor, method, market.value, type(e).__name__, e,
            )
            continue

    if last_exc:
        raise RuntimeError(
            f"All vendors exhausted for '{method}' on market {market.value}: "
            f"{type(last_exc).__name__}: {last_exc}"
        ) from last_exc
    raise RuntimeError(f"No available vendor for '{method}' on market {market.value}")

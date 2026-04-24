"""akshare OHLCV and stockstats indicator data for HK & A-share markets.

A-share OHLCV is fetched with a sina-first vendor chain. Background:
``ak.stock_zh_a_hist`` (东方财富) returned grossly incorrect ``qfq`` prices
for tickers that underwent reverse-merger restructuring (e.g. 603268.SH
showed 19.73 vs the real market price of ~121 yuan), because EM's qfq
algorithm misbehaves when a reverse-merger drastically increases share count.
Sina's adjusted history matches the live market for these tickers and is
used as the primary source; EM is kept as a fallback for resilience.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Annotated, Callable

import akshare as ak
import pandas as pd
from stockstats import wrap

from tradingagents.dataflows.akshare.common import (
    AkshareEmptyDataError,
    akshare_retry,
    format_data_header,
)
from tradingagents.dataflows.markets import (
    Market,
    detect_market,
    to_vendor_symbol,
)

logger = logging.getLogger(__name__)


# Map akshare's column names (Chinese from EM, lowercase English from sina) to
# OHLCV canonical names compatible with stockstats.
_AK_TO_OHLCV = {
    # 东方财富 (stock_zh_a_hist / stock_hk_hist)
    "日期": "Date",
    "开盘": "Open",
    "收盘": "Close",
    "最高": "High",
    "最低": "Low",
    "成交量": "Volume",
    # 新浪 (stock_zh_a_daily)
    "date": "Date",
    "open": "Open",
    "close": "Close",
    "high": "High",
    "low": "Low",
    "volume": "Volume",
}


def _normalize_ohlcv_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map = {k: v for k, v in _AK_TO_OHLCV.items() if k in df.columns}
    df = df.rename(columns=rename_map)
    keep = [c for c in ["Date", "Open", "Close", "High", "Low", "Volume"] if c in df.columns]
    df = df[keep].copy()
    if "Date" in df.columns:
        df["Date"] = pd.to_datetime(df["Date"])
    return df


# Network-level transient failures that justify trying the next vendor.
# OSError covers requests.exceptions.RequestException (HTTPError, ConnectionError,
# ReadTimeout, ChunkedEncodingError, ...) since requests.RequestException
# subclasses OSError.
_TRANSIENT_NETWORK_ERRORS = (ConnectionError, TimeoutError, OSError)


def _to_sina_a_share_symbol(symbol: str) -> str:
    """Convert a 6-digit A-share code to sina format (sh/sz prefix).

    Sina's ``stock_zh_a_daily`` requires ``sh600519`` / ``sz000858`` while
    ``to_vendor_symbol(..., "akshare")`` strips the suffix to ``600519`` /
    ``000858``. Per Shanghai/Shenzhen exchange code rules: 6xx/9xx → sh,
    everything else (0xx, 2xx, 3xx) → sz.
    """
    if len(symbol) == 6 and symbol.isdigit():
        prefix = "sh" if symbol[0] in ("6", "9") else "sz"
        return f"{prefix}{symbol}"
    return symbol


def _fetch_a_hist_via_sina(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Fetch A-share OHLCV via sina (primary). start/end format: yyyymmdd.

    Sina's ``stock_zh_a_daily`` accepts the same compact YYYYMMDD strings as
    eastmoney, so callers above don't need to know which vendor they hit.
    """
    sina_symbol = _to_sina_a_share_symbol(symbol)
    return ak.stock_zh_a_daily(
        symbol=sina_symbol,
        start_date=start,
        end_date=end,
        adjust="qfq",
    )


def _fetch_a_hist_via_em(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Fetch A-share OHLCV via 东方财富 (fallback). start/end format: yyyymmdd."""
    return ak.stock_zh_a_hist(
        symbol=symbol, period="daily",
        start_date=start, end_date=end,
        adjust="qfq",
    )


def _try_with_fallback(
    primary: Callable[[], pd.DataFrame],
    primary_name: str,
    fallback: Callable[[], pd.DataFrame],
    fallback_name: str,
) -> pd.DataFrame:
    """Run ``primary`` with a fast retry; on transient failure or empty data, try ``fallback``.

    The primary path uses a short retry budget so that a temporarily
    flaky vendor doesn't block the whole request — we'd rather move on to
    the fallback quickly. The fallback uses the full backoff because by
    that point we've already given up on the preferred source.

    Both callables go through ``akshare_retry`` so each gets its own
    backoff schedule. ``AkshareEmptyDataError`` and network errors trigger
    the fallback; other exceptions propagate.
    """
    try:
        return akshare_retry(primary, max_retries=1, base_delay=0.5)
    except (AkshareEmptyDataError, *_TRANSIENT_NETWORK_ERRORS) as exc:
        logger.warning(
            "Primary akshare endpoint %r failed (%s: %s); falling back to %r",
            primary_name, type(exc).__name__, exc, fallback_name,
        )
        return akshare_retry(fallback)


def _fetch_a_hist(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Fetch A-share daily OHLCV with sina-first chain. start/end format: yyyymmdd.

    Order: sina (``stock_zh_a_daily``) → 东方财富 (``stock_zh_a_hist``).
    Both query qfq-adjusted daily candles.
    """
    return _try_with_fallback(
        primary=lambda: _fetch_a_hist_via_sina(symbol, start, end),
        primary_name="sina:stock_zh_a_daily",
        fallback=lambda: _fetch_a_hist_via_em(symbol, start, end),
        fallback_name="em:stock_zh_a_hist",
    )


def _fetch_hk_hist(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Fetch HK daily OHLCV. start/end format: yyyymmdd."""
    return akshare_retry(
        lambda: ak.stock_hk_hist(
            symbol=symbol, period="daily",
            start_date=start, end_date=end,
            adjust="qfq",
        )
    )


def get_stock_data(
    symbol: Annotated[str, "ticker symbol (canonical: 600519.SH / 00700.HK)"],
    start_date: Annotated[str, "Start date in yyyy-mm-dd format"],
    end_date: Annotated[str, "End date in yyyy-mm-dd format"],
) -> str:
    """Retrieve OHLCV via akshare. Returns CSV string with header."""
    market = detect_market(symbol)
    ak_symbol = to_vendor_symbol(symbol, "akshare")
    start_ak = datetime.strptime(start_date, "%Y-%m-%d").strftime("%Y%m%d")
    end_ak = datetime.strptime(end_date, "%Y-%m-%d").strftime("%Y%m%d")

    if market == Market.CN:
        df = _fetch_a_hist(ak_symbol, start_ak, end_ak)
    elif market == Market.HK:
        df = _fetch_hk_hist(ak_symbol, start_ak, end_ak)
    else:
        # Defensive: should not be reached because to_vendor_symbol already raised.
        raise AkshareEmptyDataError(f"akshare doesn't serve market {market}")

    df = _normalize_ohlcv_columns(df)
    header = format_data_header(symbol, "Stock OHLCV data", market)
    csv = df.to_csv(index=False, float_format="%.2f")
    return header + csv


def get_indicator_window(
    symbol: Annotated[str, "ticker symbol"],
    indicator: Annotated[str, "stockstats indicator name (e.g. 'rsi', 'macd')"],
    curr_date: Annotated[str, "current date yyyy-mm-dd"],
    look_back_days: Annotated[int, "trading days to look back"] = 30,
) -> str:
    """Compute a stockstats indicator over the past N trading days using akshare OHLCV.

    Per spec §3.4, this uses calendars.previous_trading_days() to get exact
    trading days (avoiding weekend/holiday gaps in A-share/HK).
    """
    from tradingagents.dataflows.calendars import previous_trading_days

    market = detect_market(symbol)
    ak_symbol = to_vendor_symbol(symbol, "akshare")

    # Pull a wider window so stockstats can compute long-period indicators (e.g. 200 SMA)
    end_ak = datetime.strptime(curr_date, "%Y-%m-%d").strftime("%Y%m%d")
    start_dt = datetime.strptime(curr_date, "%Y-%m-%d") - pd.Timedelta(days=400 + look_back_days)
    start_ak = start_dt.strftime("%Y%m%d")

    if market == Market.CN:
        df = _fetch_a_hist(ak_symbol, start_ak, end_ak)
    elif market == Market.HK:
        df = _fetch_hk_hist(ak_symbol, start_ak, end_ak)
    else:
        raise AkshareEmptyDataError(f"akshare doesn't serve market {market}")

    df = _normalize_ohlcv_columns(df)
    df["Date"] = pd.to_datetime(df["Date"])
    df_sorted = df.sort_values("Date").reset_index(drop=True)

    stats_df = wrap(df_sorted)
    stats_df["Date"] = stats_df["Date"].dt.strftime("%Y-%m-%d")
    stats_df[indicator]  # trigger calculation

    indicator_by_date = dict(zip(stats_df["Date"], stats_df[indicator]))

    target_dates = previous_trading_days(market, curr_date, look_back_days)

    lines = []
    for d in target_dates:
        v = indicator_by_date.get(d, "N/A: not in data range")
        if pd.isna(v):
            v = "N/A"
        lines.append(f"{d}: {v}")
    return f"## {indicator} values for {symbol} (last {look_back_days} trading days):\n\n" + "\n".join(lines)

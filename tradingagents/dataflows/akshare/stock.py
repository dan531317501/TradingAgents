"""akshare OHLCV and stockstats indicator data for HK & A-share markets."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Annotated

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


# Map akshare's Chinese column names to OHLCV English equivalents (compatible with stockstats)
_AK_TO_OHLCV = {
    "日期": "Date",
    "开盘": "Open",
    "收盘": "Close",
    "最高": "High",
    "最低": "Low",
    "成交量": "Volume",
}


def _normalize_ohlcv_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename_map = {k: v for k, v in _AK_TO_OHLCV.items() if k in df.columns}
    df = df.rename(columns=rename_map)
    keep = [c for c in ["Date", "Open", "Close", "High", "Low", "Volume"] if c in df.columns]
    df = df[keep].copy()
    if "Date" in df.columns:
        df["Date"] = pd.to_datetime(df["Date"])
    return df


def _fetch_a_hist(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Fetch A-share daily OHLCV. start/end format: yyyymmdd."""
    return akshare_retry(
        lambda: ak.stock_zh_a_hist(
            symbol=symbol, period="daily",
            start_date=start, end_date=end,
            adjust="qfq",
        )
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

"""Trading calendars for HK and A-share markets.

US continues to use yfinance native filtering — calling previous_trading_days
on US raises NotImplementedError.

Caches per-market trading-day lists in the data_cache_dir, refreshed every 24h.

For A-share: uses akshare.tool_trade_date_hist_sina().
For HK:      uses ak.stock_hk_hist on Tencent (00700), an extremely active
             blue-chip that trades every market day, and extracts unique dates.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

import tradingagents.dataflows.config as config
from tradingagents.dataflows.markets import Market

logger = logging.getLogger(__name__)

_CACHE_TTL_HOURS = 24
_HK_PROXY_TICKER = "00700"  # Tencent: blue-chip with daily fills


def _cache_path(market: Market) -> Path:
    cache_dir = Path(config.get_config()["data_cache_dir"])
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{market.value.lower()}_trade_dates.csv"


def _is_cache_fresh(path: Path) -> bool:
    if not path.exists():
        return False
    age_seconds = datetime.now().timestamp() - path.stat().st_mtime
    return age_seconds < _CACHE_TTL_HOURS * 3600


def _refresh_trade_dates(market: Market, path: Path) -> None:
    """Pull trading-day list from akshare and write CSV (single column 'trade_date')."""
    import akshare as ak

    if market == Market.CN:
        df = ak.tool_trade_date_hist_sina()
        df = df.rename(columns={df.columns[0]: "trade_date"})
        df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date.astype(str)
        df[["trade_date"]].to_csv(path, index=False)
    elif market == Market.HK:
        end = datetime.now().strftime("%Y%m%d")
        start = (datetime.now() - timedelta(days=365 * 5)).strftime("%Y%m%d")
        ohlcv = ak.stock_hk_hist(
            symbol=_HK_PROXY_TICKER,
            period="daily",
            start_date=start,
            end_date=end,
            adjust="",
        )
        date_col = "日期" if "日期" in ohlcv.columns else ohlcv.columns[0]
        unique_dates = pd.to_datetime(ohlcv[date_col]).dt.date.drop_duplicates()
        out = pd.DataFrame({"trade_date": unique_dates.astype(str).tolist()})
        out.to_csv(path, index=False)
    else:
        raise ValueError(f"calendar refresh not supported for market {market}")


def _load_trade_dates(market: Market) -> list[str]:
    path = _cache_path(market)
    if not _is_cache_fresh(path):
        try:
            _refresh_trade_dates(market, path)
        except Exception as e:
            logger.warning(
                "calendar refresh failed for %s: %s; using stale cache if present",
                market, e,
            )
            if not path.exists():
                raise
    df = pd.read_csv(path)
    return df["trade_date"].tolist()


def previous_trading_days(market: Market, end_date: str, n: int) -> list[str]:
    """Return up to N most-recent trading days <= end_date as 'yyyy-mm-dd' strings.

    Order: descending (most recent first).

    US is not supported — call yfinance directly which uses calendar-day fetches
    naturally filtered by the exchange.
    """
    if market == Market.US:
        raise NotImplementedError(
            "US market uses yfinance native date filtering; "
            "do not call previous_trading_days for US."
        )
    end_dt = pd.Timestamp(end_date).date()
    all_dates = [pd.Timestamp(d).date() for d in _load_trade_dates(market)]
    eligible = sorted([d for d in all_dates if d <= end_dt], reverse=True)
    selected = eligible[:n]
    return [d.strftime("%Y-%m-%d") for d in selected]

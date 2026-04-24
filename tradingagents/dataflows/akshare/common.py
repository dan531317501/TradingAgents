"""Shared utilities for akshare-backed vendor implementations."""
from __future__ import annotations

import logging
import time
from typing import Callable, TypeVar

import pandas as pd

from tradingagents.dataflows.markets import Market, format_currency_label as _shared_currency_label

logger = logging.getLogger(__name__)

T = TypeVar("T")


class AkshareEmptyDataError(Exception):
    """Raised when an akshare call returns an empty DataFrame.

    Caught by `route_to_vendor` to trigger fallback to the next vendor.
    """


def akshare_retry(
    func: Callable[[], T],
    max_retries: int = 3,
    base_delay: float = 2.0,
) -> T:
    """Execute an akshare call with exponential backoff on transient failures.

    Empty DataFrame results are treated as failures (retry once, then raise
    AkshareEmptyDataError for upstream fallback). Network errors retry with
    exponential backoff.
    """
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            result = func()
            if isinstance(result, pd.DataFrame) and result.empty:
                raise AkshareEmptyDataError("akshare returned empty DataFrame")
            return result
        except AkshareEmptyDataError as e:
            last_exc = e
            if attempt >= max_retries:
                raise
            logger.debug("akshare empty result, retrying (%d/%d)", attempt + 1, max_retries)
            time.sleep(base_delay * (2 ** attempt))
        except (ConnectionError, TimeoutError, OSError) as e:
            # OSError covers requests.exceptions.RequestException (HTTPError,
            # ConnectionError, ReadTimeout, ChunkedEncodingError, ...) since
            # requests.RequestException subclasses OSError. Asserted in
            # tests/dataflows/test_akshare_common.py to prevent regressions.
            last_exc = e
            if attempt >= max_retries:
                raise
            delay = base_delay * (2 ** attempt)
            logger.warning("akshare network error, retrying in %.1fs (%d/%d): %s",
                           delay, attempt + 1, max_retries, e)
            time.sleep(delay)
    if last_exc:
        raise last_exc
    raise RuntimeError("akshare_retry exited loop without result or exception")  # unreachable


def format_currency_label(market: Market) -> str:
    """Return the standard 3-letter currency code for a market.

    Thin re-export of ``markets.format_currency_label`` so existing akshare
    callers keep working; new code should import from ``markets`` directly.
    """
    return _shared_currency_label(market)


def format_data_header(ticker: str, data_kind: str, market: Market, freq: str | None = None) -> str:
    """Standard header string prepended to data tool outputs (CSV / text)."""
    from datetime import datetime
    parts = [
        f"# {data_kind} for {ticker}",
        f"# Market: {market.value}",
        f"# Currency: {format_currency_label(market)}",
    ]
    if freq:
        parts.append(f"# Frequency: {freq}")
    parts.append(f"# Data retrieved: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    return "\n".join(parts) + "\n\n"

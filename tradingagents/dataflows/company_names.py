"""Company-name resolution with SQLite persistence + akshare lazy refresh.

Public surface is a single function: ``resolve_company_name(ticker) -> Optional[str]``.

Caching strategy (per spec §3.5):
  - In-process dict for fast repeat lookups within a session.
  - SQLite file under ``config['data_cache_dir']/company_names.sqlite`` for
    cross-session persistence.
  - 7-day TTL per market: when the cached spot table is older than that, the
    next lookup for that market triggers a fresh akshare ``stock_zh_a_spot_em``
    / ``stock_hk_spot_em`` call to refresh the table.
  - US tickers return None immediately (no provider for English company names
    integrated yet; Phase 1 scope).

Failures (network down, akshare error, SQLite unavailable, unknown ticker)
return None silently — caller must treat the name as best-effort.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

import tradingagents.dataflows.config as config
from tradingagents.dataflows.markets import (
    Market,
    detect_market,
    normalize_ticker,
)

logger = logging.getLogger(__name__)

TTL_SECONDS = 7 * 24 * 3600
_DB_FILENAME = "company_names.sqlite"

_mem_cache: dict[str, Optional[str]] = {}
_db_lock = threading.Lock()


def _db_path() -> Path:
    cache_dir = Path(config.get_config().get("data_cache_dir", ".")).resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / _DB_FILENAME


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path())
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS company_names (
            ticker TEXT PRIMARY KEY,
            name   TEXT NOT NULL,
            market TEXT NOT NULL,
            updated_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS refresh_log (
            market TEXT PRIMARY KEY,
            last_refresh INTEGER NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def _is_market_fresh(conn: sqlite3.Connection, market: Market) -> bool:
    row = conn.execute(
        "SELECT last_refresh FROM refresh_log WHERE market = ?",
        (market.value,),
    ).fetchone()
    if row is None:
        return False
    return (time.time() - row[0]) < TTL_SECONDS


def _refresh_market(market: Market) -> None:
    """Pull the full spot table for the market and upsert into SQLite.

    Silently returns on any error (akshare missing from environment,
    network, akshare malfunction, DB error). Resolution must never
    raise into the caller; downstream API endpoints and the CLI rely
    on a None fallback when akshare is unavailable.
    """
    try:
        import akshare as ak
    except ImportError as exc:
        logger.warning(
            "akshare is not importable in current Python environment (%s); "
            "company-name resolution disabled for market %s. "
            "Install with `pip install akshare` to enable.",
            exc,
            market.value,
        )
        return

    if market == Market.CN:
        fetcher = ak.stock_zh_a_spot_em
    elif market == Market.HK:
        fetcher = ak.stock_hk_spot_em
    else:
        return

    try:
        df = fetcher()
    except Exception as e:
        logger.warning("Failed to refresh %s company names from akshare: %s", market.value, e)
        return

    if df is None or len(df) == 0 or "代码" not in df.columns or "名称" not in df.columns:
        logger.warning("akshare %s spot table missing expected columns; skipping refresh", market.value)
        return

    now = int(time.time())
    rows = []
    for code_raw, name_raw in zip(df["代码"], df["名称"]):
        code = str(code_raw).strip()
        name = str(name_raw).strip()
        if not code or not name:
            continue
        try:
            canonical = normalize_ticker(code)
        except ValueError:
            continue
        rows.append((canonical, name, market.value, now))

    if not rows:
        return

    with _db_lock:
        try:
            conn = _connect()
            try:
                conn.executemany(
                    "INSERT OR REPLACE INTO company_names(ticker, name, market, updated_at)"
                    " VALUES (?, ?, ?, ?)",
                    rows,
                )
                conn.execute(
                    "INSERT OR REPLACE INTO refresh_log(market, last_refresh) VALUES (?, ?)",
                    (market.value, now),
                )
                conn.commit()
            finally:
                conn.close()
        except sqlite3.Error as e:
            logger.warning("SQLite write failed during %s refresh: %s", market.value, e)


def _lookup_in_db(ticker: str) -> Optional[str]:
    with _db_lock:
        try:
            conn = _connect()
            try:
                row = conn.execute(
                    "SELECT name FROM company_names WHERE ticker = ?",
                    (ticker,),
                ).fetchone()
                return row[0] if row else None
            finally:
                conn.close()
        except sqlite3.Error as e:
            logger.warning("SQLite read failed for ticker %r: %s", ticker, e)
            return None


def resolve_company_name(ticker: str) -> Optional[str]:
    """Resolve a ticker to its display company name.

    Returns None for invalid input, US-bucket tickers, or unknown symbols.
    First call per market within the TTL window triggers a one-time akshare
    spot-table fetch; subsequent lookups hit memory or SQLite.
    """
    try:
        canonical = normalize_ticker(ticker)
    except ValueError:
        return None

    if canonical in _mem_cache:
        return _mem_cache[canonical]

    try:
        market = detect_market(canonical)
    except ValueError:
        _mem_cache[canonical] = None
        return None

    if market == Market.US:
        _mem_cache[canonical] = None
        return None

    name = _lookup_in_db(canonical)
    needs_refresh = False
    if name is None:
        needs_refresh = True
    else:
        with _db_lock:
            try:
                conn = _connect()
                try:
                    if not _is_market_fresh(conn, market):
                        needs_refresh = True
                finally:
                    conn.close()
            except sqlite3.Error:
                needs_refresh = True

    if needs_refresh:
        with _db_lock:
            try:
                conn = _connect()
                try:
                    fresh = _is_market_fresh(conn, market)
                finally:
                    conn.close()
            except sqlite3.Error:
                fresh = False

        if not fresh:
            _refresh_market(market)
            name = _lookup_in_db(canonical)

    _mem_cache[canonical] = name
    return name


def _reset_state_for_tests() -> None:
    """Test helper: clear in-process cache (does NOT touch SQLite file)."""
    _mem_cache.clear()


def _force_refresh_log_age_for_tests(market_value: str, ts: float) -> None:
    """Test helper: rewrite the refresh_log timestamp for a market."""
    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO refresh_log(market, last_refresh) VALUES (?, ?)",
                (market_value, int(ts)),
            )
            conn.commit()
        finally:
            conn.close()

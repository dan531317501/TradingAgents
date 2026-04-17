# Multi-Market Support (HK & A-Share) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Hong Kong and China A-share market analysis to TradingAgents alongside the existing US market, with smart ticker detection, akshare as the new data vendor, localized Agent prompts, and updated CLI/Web UIs.

**Architecture:** New `dataflows/markets.py` provides the canonical market detection / ticker normalization layer. New `dataflows/akshare/` vendor package implements the existing vendor interface (`get_stock_data`, `get_fundamentals`, etc.) for CN/HK markets. `dataflows/interface.route_to_vendor` is extended to pick a per-market vendor chain. Agent `build_instrument_context` injects market-specific context (CSRC/SFC, currency, language hints). Web NewAnalysis adds a market Tab; CLI adds a detect-confirm step.

**Tech Stack:** Python 3.13, akshare 1.17+, FastAPI, SQLAlchemy 2 (async), React + Vite + TypeScript, Tailwind. Tests via pytest with offline fixtures (no network).

**Reference Spec:** `docs/superpowers/specs/2026-04-17-multi-market-support-design.md`

---

## Pre-flight

- [ ] **Step 0a: Verify clean workspace state**

```bash
git status
```
Expected: branch `feature/web-ui` (or your feature branch); other modifications allowed but don't touch them in tasks below.

- [ ] **Step 0b: Confirm existing tests pass before changes**

```bash
python -m pytest tests/ -v
```
Expected: all existing tests pass (currently 3 test files: `test_google_api_key.py`, `test_model_validation.py`, `test_ticker_symbol_handling.py`). If any fail, fix before proceeding.

- [ ] **Step 0c: Create `tests/dataflows/`, `tests/agents/`, `tests/server/`, `tests/fixtures/akshare/` directories if absent**

```bash
mkdir -p tests/dataflows tests/agents tests/server tests/fixtures/akshare
touch tests/dataflows/__init__.py tests/agents/__init__.py tests/server/__init__.py
```

---

# Phase 1 — Data Layer Foundation

## Task 1: Market detection & ticker normalization (`markets.py`)

**Files:**
- Create: `tradingagents/dataflows/markets.py`
- Test: `tests/dataflows/test_markets.py`

- [ ] **Step 1.1: Write the failing tests**

Create `tests/dataflows/test_markets.py`:

```python
import pytest

from tradingagents.dataflows.markets import (
    Market,
    UnsupportedMarketError,
    detect_market,
    normalize_ticker,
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
```

- [ ] **Step 1.2: Run tests to verify they fail**

```bash
python -m pytest tests/dataflows/test_markets.py -v
```
Expected: FAIL with `ModuleNotFoundError: No module named 'tradingagents.dataflows.markets'`.

- [ ] **Step 1.3: Implement `markets.py`**

Create `tradingagents/dataflows/markets.py`:

```python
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

import re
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
_CN_SZ_PREFIXES = ("0", "2", "3")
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


# vendor → set of supported markets
_VENDOR_MARKETS = {
    "akshare": {Market.CN, Market.HK},
    "yfinance": {Market.US, Market.HK, Market.CN},  # yfinance covers CN OHLCV via .SS, HK via .HK
    "alpha_vantage": {Market.US},                    # Alpha Vantage US only in our integration
}


def to_vendor_symbol(ticker: str, vendor: str) -> str:
    """Convert a canonical internal ticker to the symbol the given vendor expects.

    Raises UnsupportedMarketError if the vendor doesn't serve the market.
    """
    market = detect_market(ticker)
    supported = _VENDOR_MARKETS.get(vendor, set())
    if market not in supported:
        raise UnsupportedMarketError(
            f"Vendor {vendor!r} does not support market {market.value} (ticker {ticker!r})"
        )

    if vendor == "akshare":
        # akshare uses raw digits (no suffix)
        if market == Market.HK:
            return ticker[:-3]   # strip .HK, keep zero-padded 5-digit
        if market == Market.CN:
            return ticker[:-3]   # strip .SH/.SZ, keep 6-digit
        return ticker  # US not in supported set, but defensive

    if vendor == "yfinance":
        if market == Market.HK:
            # yfinance accepts both 0700.HK and 00700.HK; normalize to 4-digit form for cleanliness
            digits = ticker[:-3].lstrip("0") or "0"
            digits = digits.zfill(4)
            return f"{digits}.HK"
        if market == Market.CN:
            # yfinance uses .SS for Shanghai, .SZ for Shenzhen
            base = ticker[:-3]
            return f"{base}.SS" if ticker.endswith(".SH") else f"{base}.SZ"
        return ticker  # US: AAPL, 7203.T, etc.

    if vendor == "alpha_vantage":
        return ticker  # US only

    # Unknown vendor: pass through
    return ticker


# ---- Company name resolution (stub, full implementation in Task 3) ----

# In-process cache used by CLI / when SQLite layer unavailable.
_NAME_CACHE_MEM: dict[str, str] = {}


def resolve_company_name(ticker: str) -> Optional[str]:
    """Resolve ticker → company display name (best-effort, may return None).

    Phase 1: stub returns from in-memory cache only. Phase 3 wires this to
    SQLite via server.db when available, with akshare lookup as fallback.
    """
    return _NAME_CACHE_MEM.get(normalize_ticker(ticker))


def _set_name_cache(ticker: str, name: str) -> None:
    """Test/seeding helper. Public API stays `resolve_company_name`."""
    _NAME_CACHE_MEM[normalize_ticker(ticker)] = name
```

- [ ] **Step 1.4: Run tests to verify they pass**

```bash
python -m pytest tests/dataflows/test_markets.py -v
```
Expected: PASS — all 50+ parametrized cases green.

- [ ] **Step 1.5: Commit**

```bash
git add tradingagents/dataflows/markets.py tests/dataflows/test_markets.py tests/dataflows/__init__.py
git commit -m "feat(dataflows): add market detection and ticker normalization"
```

---

## Task 2: Add akshare dependency

**Files:**
- Modify: `pyproject.toml`

- [ ] **Step 2.1: Add akshare to dependencies**

Edit `pyproject.toml`. Locate the `dependencies = [...]` block. Insert one new line `"akshare>=1.17.0",` between the existing `"yfinance>=0.2.63",` and `"fastapi>=0.115.0",` lines. The surrounding lines should look like:

```toml
    "yfinance>=0.2.63",
    "akshare>=1.17.0",
    "fastapi>=0.115.0",
```

Do NOT touch any other dependency line.

- [ ] **Step 2.2: Install the new dependency**

```bash
pip install -e .
```
Expected: akshare installs without errors. If `mini-racer` fails on macOS arm64, that's OK — akshare's interfaces we use don't require it. If pip raises about mini-racer, run instead:

```bash
pip install -e . --no-deps && pip install "akshare>=1.17.0" --no-deps && pip install lxml beautifulsoup4 html5lib
```

- [ ] **Step 2.3: Smoke-verify akshare import**

```bash
python -c "import akshare as ak; print('akshare', ak.__version__)"
```
Expected: prints version `1.17.x` or higher.

- [ ] **Step 2.4: Commit**

```bash
git add pyproject.toml
git commit -m "build: add akshare dependency for HK/A-share data"
```

---

## Task 3: akshare common utilities (`akshare/common.py`)

**Files:**
- Create: `tradingagents/dataflows/akshare/__init__.py`
- Create: `tradingagents/dataflows/akshare/common.py`
- Test: `tests/dataflows/test_akshare_common.py`

- [ ] **Step 3.1: Write failing tests**

Create `tests/dataflows/test_akshare_common.py`:

```python
import pandas as pd
import pytest

from tradingagents.dataflows.akshare.common import (
    AkshareEmptyDataError,
    akshare_retry,
    format_currency_label,
)
from tradingagents.dataflows.markets import Market


class TestAkshareRetry:
    def test_returns_value_on_success(self):
        result = akshare_retry(lambda: pd.DataFrame({"a": [1, 2]}), max_retries=2)
        assert isinstance(result, pd.DataFrame)
        assert len(result) == 2

    def test_raises_on_empty_dataframe(self):
        with pytest.raises(AkshareEmptyDataError):
            akshare_retry(lambda: pd.DataFrame(), max_retries=0)

    def test_retries_on_transient_failure(self):
        attempts = {"n": 0}

        def flaky():
            attempts["n"] += 1
            if attempts["n"] < 2:
                raise ConnectionError("transient")
            return pd.DataFrame({"a": [1]})

        result = akshare_retry(flaky, max_retries=3, base_delay=0.01)
        assert len(result) == 1
        assert attempts["n"] == 2

    def test_gives_up_after_max_retries(self):
        def always_fails():
            raise ConnectionError("permanent")

        with pytest.raises(ConnectionError):
            akshare_retry(always_fails, max_retries=2, base_delay=0.01)


class TestFormatCurrencyLabel:
    @pytest.mark.parametrize("market,expected", [
        (Market.CN, "CNY"),
        (Market.HK, "HKD"),
        (Market.US, "USD"),
    ])
    def test_currency_per_market(self, market, expected):
        assert format_currency_label(market) == expected
```

- [ ] **Step 3.2: Run tests to verify they fail**

```bash
python -m pytest tests/dataflows/test_akshare_common.py -v
```
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3.3: Implement common.py**

Create `tradingagents/dataflows/akshare/__init__.py`:

```python
"""akshare-backed vendor for Hong Kong and China A-share markets.

All public get_* functions mirror the signatures of the existing yfinance
vendor (tradingagents/dataflows/y_finance.py) so they slot directly into
VENDOR_METHODS in dataflows/interface.py.
"""
from .stock import get_stock_data, get_indicator_window
from .fundamentals import (
    get_fundamentals,
    get_balance_sheet,
    get_cashflow,
    get_income_statement,
    get_insider_transactions,
)
from .news import get_news, get_global_news

__all__ = [
    "get_stock_data",
    "get_indicator_window",
    "get_fundamentals",
    "get_balance_sheet",
    "get_cashflow",
    "get_income_statement",
    "get_insider_transactions",
    "get_news",
    "get_global_news",
]
```

Create `tradingagents/dataflows/akshare/common.py`:

```python
"""Shared utilities for akshare-backed vendor implementations."""
from __future__ import annotations

import logging
import time
from typing import Callable, TypeVar

import pandas as pd

from tradingagents.dataflows.markets import Market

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
    """Return the standard 3-letter currency code for a market."""
    return {
        Market.CN: "CNY",
        Market.HK: "HKD",
        Market.US: "USD",
    }[market]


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
```

- [ ] **Step 3.4: Run tests to verify they pass**

The tests reference `from tradingagents.dataflows.akshare.common import ...`. The package `__init__.py` imports from `.stock`, `.fundamentals`, `.news` which don't exist yet — so `__init__.py` will fail. Workaround: tests import from `.common` directly which doesn't trigger `__init__.py` for `from package.subpkg.module import` style.

Actually, `from tradingagents.dataflows.akshare.common import ...` DOES trigger `tradingagents/dataflows/akshare/__init__.py`. To keep tests green between tasks, comment out the imports in `__init__.py` for now:

Edit `tradingagents/dataflows/akshare/__init__.py`:

```python
"""akshare-backed vendor for Hong Kong and China A-share markets.

All public get_* functions mirror the signatures of the existing yfinance
vendor (tradingagents/dataflows/y_finance.py) so they slot directly into
VENDOR_METHODS in dataflows/interface.py.

Note: per-method imports added incrementally as tasks 4-7 land.
"""
__all__: list[str] = []
```

(Tasks 4-7 will populate this.)

```bash
python -m pytest tests/dataflows/test_akshare_common.py -v
```
Expected: PASS.

- [ ] **Step 3.5: Commit**

```bash
git add tradingagents/dataflows/akshare/__init__.py tradingagents/dataflows/akshare/common.py tests/dataflows/test_akshare_common.py
git commit -m "feat(akshare): add common utilities (retry, currency, headers)"
```

---

## Task 4: akshare stock OHLCV (`akshare/stock.py`)

**Files:**
- Create: `tradingagents/dataflows/akshare/stock.py`
- Create: `tests/fixtures/akshare/stock_zh_a_hist_600519.csv`
- Create: `tests/fixtures/akshare/stock_hk_hist_00700.csv`
- Test: `tests/dataflows/test_akshare_stock.py`

- [ ] **Step 4.1: Create fixture files**

`tests/fixtures/akshare/stock_zh_a_hist_600519.csv`:

```csv
日期,股票代码,开盘,收盘,最高,最低,成交量,成交额,振幅,涨跌幅,涨跌额,换手率
2026-04-10,600519,1680.00,1695.50,1702.00,1675.00,2300000,3895850000,1.61,1.23,20.50,0.18
2026-04-11,600519,1695.00,1710.20,1715.00,1690.00,2150000,3661450000,1.47,0.87,14.70,0.17
2026-04-12,600519,1710.00,1705.80,1718.00,1700.00,1980000,3373420000,1.05,-0.26,-4.40,0.16
2026-04-13,600519,1705.00,1722.50,1725.00,1700.50,2280000,3884630000,1.43,0.98,16.70,0.18
2026-04-14,600519,1722.00,1738.00,1745.00,1720.00,2520000,4380960000,1.45,0.90,15.50,0.20
```

`tests/fixtures/akshare/stock_hk_hist_00700.csv`:

```csv
日期,开盘,收盘,最高,最低,成交量,成交额,振幅,涨跌幅,涨跌额,换手率
2026-04-10,395.00,398.20,400.50,393.00,15800000,6280200000,1.90,0.81,3.20,0.17
2026-04-11,398.00,402.40,403.50,396.50,14200000,5710400000,1.76,1.05,4.20,0.15
2026-04-12,402.00,400.80,405.00,399.00,12500000,5012500000,1.49,-0.40,-1.60,0.13
2026-04-13,401.00,406.20,407.00,400.00,13800000,5602800000,1.75,1.35,5.40,0.15
2026-04-14,406.00,410.40,412.00,404.50,15200000,6238400000,1.85,1.03,4.20,0.16
```

- [ ] **Step 4.2: Write failing tests**

Create `tests/dataflows/test_akshare_stock.py`:

```python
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
```

- [ ] **Step 4.3: Run tests to verify they fail**

```bash
python -m pytest tests/dataflows/test_akshare_stock.py -v
```
Expected: FAIL with `ImportError` (`stock` module doesn't exist).

- [ ] **Step 4.4: Implement stock.py**

Create `tradingagents/dataflows/akshare/stock.py`:

```python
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
    csv = df.to_csv(index=False)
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
```

- [ ] **Step 4.5: Update akshare/__init__.py to expose new functions**

Edit `tradingagents/dataflows/akshare/__init__.py`:

```python
"""akshare-backed vendor for Hong Kong and China A-share markets."""
from .stock import get_stock_data, get_indicator_window

__all__ = ["get_stock_data", "get_indicator_window"]
```

- [ ] **Step 4.6: Run tests to verify they pass**

The new tests for `get_indicator_window` reference `calendars.previous_trading_days` which doesn't exist yet. Tests in this task only cover `get_stock_data`, so they should pass.

```bash
python -m pytest tests/dataflows/test_akshare_stock.py -v
```
Expected: PASS — all OHLCV-related tests green. (`get_indicator_window` will be tested in Task 8 once calendars exists.)

- [ ] **Step 4.7: Commit**

```bash
git add tradingagents/dataflows/akshare/__init__.py tradingagents/dataflows/akshare/stock.py tests/dataflows/test_akshare_stock.py tests/fixtures/akshare/stock_zh_a_hist_600519.csv tests/fixtures/akshare/stock_hk_hist_00700.csv
git commit -m "feat(akshare): add OHLCV and indicator window for HK/A-share"
```

---

## Task 5: akshare fundamentals (`akshare/fundamentals.py`)

**Files:**
- Create: `tradingagents/dataflows/akshare/fundamentals.py`
- Create: `tests/fixtures/akshare/stock_individual_info_em_600519.csv`
- Create: `tests/fixtures/akshare/stock_a_indicator_lg_600519.csv`
- Create: `tests/fixtures/akshare/stock_balance_sheet_em_600519.csv`
- Create: `tests/fixtures/akshare/stock_hk_security_profile_00700.csv`
- Create: `tests/fixtures/akshare/stock_financial_hk_report_00700_balance.csv`
- Test: `tests/dataflows/test_akshare_fundamentals.py`

- [ ] **Step 5.1: Create fixture files**

`tests/fixtures/akshare/stock_individual_info_em_600519.csv`:

```csv
item,value
股票代码,600519
股票简称,贵州茅台
总市值,2125000000000
流通市值,2125000000000
所处行业,白酒
市盈率(动),28.5
市净率,9.8
所属板块,沪深主板
最新,1738.00
```

`tests/fixtures/akshare/stock_a_indicator_lg_600519.csv`:

```csv
trade_date,pe,pe_ttm,pb,ps,ps_ttm,dv_ratio,dv_ttm,total_mv
2026-04-14,28.50,28.50,9.80,16.20,16.20,1.45,1.45,2125000000000
```

`tests/fixtures/akshare/stock_balance_sheet_em_600519.csv`:

```csv
报告日,资产总计,负债合计,股东权益合计,货币资金,存货,应付账款
2025-12-31,290000000000,38000000000,252000000000,165000000000,42000000000,4500000000
2025-09-30,275000000000,35000000000,240000000000,150000000000,40000000000,4200000000
2025-06-30,260000000000,33000000000,227000000000,140000000000,38000000000,4000000000
2025-03-31,245000000000,32000000000,213000000000,130000000000,36000000000,3800000000
```

`tests/fixtures/akshare/stock_hk_security_profile_00700.csv`:

```csv
item,value
股票代码,00700
股票名称,腾讯控股
所属行业,资讯科技业
总市值港元,3800000000000
市盈率,18.5
市净率,4.2
```

`tests/fixtures/akshare/stock_financial_hk_report_00700_balance.csv`:

```csv
报告日,资产总计,负债合计,股东权益合计,现金及现金等价物
2025-12-31,1850000000000,520000000000,1330000000000,180000000000
2025-06-30,1750000000000,500000000000,1250000000000,170000000000
2024-12-31,1680000000000,490000000000,1190000000000,165000000000
2024-06-30,1620000000000,485000000000,1135000000000,160000000000
```

- [ ] **Step 5.2: Write failing tests**

Create `tests/dataflows/test_akshare_fundamentals.py`:

```python
from pathlib import Path
import pandas as pd
import pytest

from tradingagents.dataflows.akshare import fundamentals as ak_fund

FIXTURES = Path(__file__).parent.parent / "fixtures" / "akshare"


class TestGetFundamentalsAShare:
    def test_returns_text_with_currency_label(self, monkeypatch):
        info_df = pd.read_csv(FIXTURES / "stock_individual_info_em_600519.csv")
        ind_df = pd.read_csv(FIXTURES / "stock_a_indicator_lg_600519.csv")
        monkeypatch.setattr("akshare.stock_individual_info_em", lambda symbol: info_df.copy())
        monkeypatch.setattr("akshare.stock_a_indicator_lg", lambda symbol: ind_df.copy())

        result = ak_fund.get_fundamentals("600519.SH", "2026-04-15")

        assert "Currency: CNY" in result
        assert "Market: CN" in result
        assert "贵州茅台" in result
        assert "28.5" in result  # PE ratio appears

    def test_calls_with_raw_6digit(self, monkeypatch):
        captured = {}
        info_df = pd.read_csv(FIXTURES / "stock_individual_info_em_600519.csv")
        ind_df = pd.read_csv(FIXTURES / "stock_a_indicator_lg_600519.csv")

        def fake_info(symbol):
            captured["symbol"] = symbol
            return info_df.copy()

        monkeypatch.setattr("akshare.stock_individual_info_em", fake_info)
        monkeypatch.setattr("akshare.stock_a_indicator_lg", lambda s: ind_df.copy())

        ak_fund.get_fundamentals("600519.SH", "2026-04-15")
        assert captured["symbol"] == "600519"


class TestGetFundamentalsHK:
    def test_returns_text_with_hkd_label(self, monkeypatch):
        profile_df = pd.read_csv(FIXTURES / "stock_hk_security_profile_00700.csv")
        monkeypatch.setattr("akshare.stock_hk_security_profile_em", lambda symbol: profile_df.copy())

        result = ak_fund.get_fundamentals("00700.HK", "2026-04-15")

        assert "Currency: HKD" in result
        assert "Market: HK" in result
        assert "腾讯控股" in result


class TestBalanceSheetAShare:
    def test_filters_by_curr_date(self, monkeypatch):
        bs_df = pd.read_csv(FIXTURES / "stock_balance_sheet_em_600519.csv")
        monkeypatch.setattr(
            "akshare.stock_balance_sheet_by_report_em",
            lambda symbol: bs_df.copy(),
        )

        # curr_date = 2025-09-30 → only rows on/before should appear
        result = ak_fund.get_balance_sheet("600519.SH", "quarterly", "2025-09-30")

        assert "Currency: CNY" in result
        assert "2025-09-30" in result
        assert "2025-06-30" in result
        assert "2025-12-31" not in result   # filtered out (after curr_date)


class TestBalanceSheetHK:
    def test_calls_with_chinese_indicator(self, monkeypatch):
        captured = {}
        bs_df = pd.read_csv(FIXTURES / "stock_financial_hk_report_00700_balance.csv")

        def fake(stock, symbol, indicator):
            captured["stock"] = stock
            captured["symbol"] = symbol
            captured["indicator"] = indicator
            return bs_df.copy()

        monkeypatch.setattr("akshare.stock_financial_hk_report_em", fake)

        result = ak_fund.get_balance_sheet("00700.HK", "annual", "2025-12-31")

        assert captured["stock"] == "00700"
        assert captured["symbol"] == "资产负债表"
        assert captured["indicator"] == "年度"
        assert "Currency: HKD" in result


class TestInsiderTransactionsCN:
    def test_returns_explanatory_string_not_exception(self):
        result = ak_fund.get_insider_transactions("600519.SH")
        assert "A-share" in result or "A 股" in result
        assert "shareholders" in result.lower() or "股东" in result
```

- [ ] **Step 5.3: Run tests to verify they fail**

```bash
python -m pytest tests/dataflows/test_akshare_fundamentals.py -v
```
Expected: FAIL — `fundamentals` module doesn't exist.

- [ ] **Step 5.4: Implement fundamentals.py**

Create `tradingagents/dataflows/akshare/fundamentals.py`:

```python
"""akshare-backed fundamentals for HK & A-share markets."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Annotated

import akshare as ak
import pandas as pd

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


def _filter_by_report_date(df: pd.DataFrame, curr_date: str) -> pd.DataFrame:
    """Keep only rows whose report date column is <= curr_date.

    Looks for the first column matching '报告日' / '日期' / 'date' (case-insensitive).
    """
    if df.empty or not curr_date:
        return df
    cutoff = pd.Timestamp(curr_date)
    candidates = [c for c in df.columns if c in ("报告日", "报告期", "日期", "date") or c.lower() == "date"]
    if not candidates:
        return df
    date_col = candidates[0]
    df = df.copy()
    df["_dt"] = pd.to_datetime(df[date_col], errors="coerce")
    df = df[df["_dt"] <= cutoff].drop(columns=["_dt"])
    return df


def get_fundamentals(
    ticker: Annotated[str, "ticker symbol"],
    curr_date: Annotated[str, "current date yyyy-mm-dd"] = None,
) -> str:
    """Company-level fundamentals overview (sector, PE, PB, market cap, etc)."""
    market = detect_market(ticker)
    ak_symbol = to_vendor_symbol(ticker, "akshare")

    if market == Market.CN:
        info_df = akshare_retry(lambda: ak.stock_individual_info_em(symbol=ak_symbol))
        try:
            ind_df = akshare_retry(lambda: ak.stock_a_indicator_lg(symbol=ak_symbol))
            ind_text = "\n## Latest valuation indicators (lixinger):\n" + ind_df.tail(1).to_string(index=False)
        except (AkshareEmptyDataError, Exception) as e:
            logger.warning("Failed to fetch A-share valuation indicators for %s: %s", ticker, e)
            ind_text = ""
        body = info_df.to_string(index=False) + ind_text

    elif market == Market.HK:
        profile_df = akshare_retry(lambda: ak.stock_hk_security_profile_em(symbol=ak_symbol))
        body = profile_df.to_string(index=False)

    else:
        raise AkshareEmptyDataError(f"akshare doesn't serve market {market}")

    header = format_data_header(ticker, "Company Fundamentals", market)
    return header + body


def get_balance_sheet(
    ticker: Annotated[str, "ticker symbol"],
    freq: Annotated[str, "annual / quarterly"] = "quarterly",
    curr_date: Annotated[str, "current date yyyy-mm-dd"] = None,
) -> str:
    return _get_financial_statement(ticker, freq, curr_date, "balance")


def get_cashflow(
    ticker: Annotated[str, "ticker symbol"],
    freq: Annotated[str, "annual / quarterly"] = "quarterly",
    curr_date: Annotated[str, "current date yyyy-mm-dd"] = None,
) -> str:
    return _get_financial_statement(ticker, freq, curr_date, "cashflow")


def get_income_statement(
    ticker: Annotated[str, "ticker symbol"],
    freq: Annotated[str, "annual / quarterly"] = "quarterly",
    curr_date: Annotated[str, "current date yyyy-mm-dd"] = None,
) -> str:
    return _get_financial_statement(ticker, freq, curr_date, "income")


_HK_STATEMENT_NAMES = {
    "balance": "资产负债表",
    "cashflow": "现金流量表",
    "income": "利润表",
}

_HK_FREQ_NAMES = {
    "quarterly": "报告期",
    "annual": "年度",
}


def _get_financial_statement(ticker: str, freq: str, curr_date: str | None, statement: str) -> str:
    market = detect_market(ticker)
    ak_symbol = to_vendor_symbol(ticker, "akshare")

    if market == Market.CN:
        api = {
            "balance": ak.stock_balance_sheet_by_report_em,
            "cashflow": ak.stock_cash_flow_sheet_by_report_em,
            "income": ak.stock_profit_sheet_by_report_em,
        }[statement]
        df = akshare_retry(lambda: api(symbol=ak_symbol))

    elif market == Market.HK:
        symbol_zh = _HK_STATEMENT_NAMES[statement]
        indicator_zh = _HK_FREQ_NAMES.get(freq, "报告期")
        df = akshare_retry(lambda: ak.stock_financial_hk_report_em(
            stock=ak_symbol, symbol=symbol_zh, indicator=indicator_zh,
        ))

    else:
        raise AkshareEmptyDataError(f"akshare doesn't serve market {market}")

    df = _filter_by_report_date(df, curr_date) if curr_date else df

    if df.empty:
        return f"No {statement} data on or before {curr_date} for {ticker}"

    header = format_data_header(
        ticker,
        f"{statement.capitalize()} statement",
        market,
        freq=freq,
    )
    return header + df.to_csv(index=False)


def get_insider_transactions(
    ticker: Annotated[str, "ticker symbol"]
) -> str:
    """Insider transactions are not disclosed at individual level for CN/HK.

    Returns an explanatory string instead of raising — so the LLM can note
    this in its analysis without aborting the analyst node.
    """
    market = detect_market(ticker)
    if market == Market.CN:
        return (
            f"## Insider Transactions for {ticker}\n\n"
            "Note: China A-share market does not publicly disclose individual "
            "insider transactions in the same format as US markets. "
            "市场惯例是参考十大流通股东季度变动 (top circulating shareholders' "
            "changes) instead. This data is not exposed via the current vendor."
        )
    if market == Market.HK:
        return (
            f"## Insider Transactions for {ticker}\n\n"
            "Note: Hong Kong market discloses Substantial Shareholder Notices "
            "(SDI) under the SFO, but per-individual transactions are not "
            "available via the current akshare vendor. Refer to HKEX Disclosure "
            "of Interests filings for a full picture."
        )
    return f"## Insider Transactions for {ticker}\n\nNo data available via akshare vendor for this market."
```

- [ ] **Step 5.5: Update akshare/__init__.py**

Edit `tradingagents/dataflows/akshare/__init__.py`:

```python
"""akshare-backed vendor for Hong Kong and China A-share markets."""
from .stock import get_stock_data, get_indicator_window
from .fundamentals import (
    get_fundamentals,
    get_balance_sheet,
    get_cashflow,
    get_income_statement,
    get_insider_transactions,
)

__all__ = [
    "get_stock_data", "get_indicator_window",
    "get_fundamentals", "get_balance_sheet", "get_cashflow", "get_income_statement",
    "get_insider_transactions",
]
```

- [ ] **Step 5.6: Run tests to verify they pass**

```bash
python -m pytest tests/dataflows/test_akshare_fundamentals.py -v
```
Expected: PASS.

- [ ] **Step 5.7: Commit**

```bash
git add tradingagents/dataflows/akshare/__init__.py tradingagents/dataflows/akshare/fundamentals.py tests/dataflows/test_akshare_fundamentals.py tests/fixtures/akshare/
git commit -m "feat(akshare): add fundamentals (profile, statements, insider) for HK/A-share"
```

---

## Task 6: akshare news (`akshare/news.py`)

**Files:**
- Create: `tradingagents/dataflows/akshare/news.py`
- Create: `tests/fixtures/akshare/stock_news_em_600519.csv`
- Create: `tests/fixtures/akshare/stock_news_main_cx.csv`
- Test: `tests/dataflows/test_akshare_news.py`

- [ ] **Step 6.1: Create fixture files**

`tests/fixtures/akshare/stock_news_em_600519.csv`:

```csv
关键词,新闻标题,新闻内容,发布时间,文章来源,新闻链接
600519,贵州茅台一季度业绩超预期,贵州茅台公布2026年一季报,营业收入同比增长12.3%,2026-04-13 09:30:00,东方财富网,https://example.com/news/1
600519,白酒行业景气度回升,行业研究报告显示白酒板块估值修复,2026-04-12 14:20:00,中证报,https://example.com/news/2
600519,茅台经销商大会召开,公司召开2026年度经销商大会,2026-04-11 16:45:00,新浪财经,https://example.com/news/3
600519,机构调研贵州茅台,多家机构上调评级,2026-04-10 11:15:00,证券日报,https://example.com/news/4
```

`tests/fixtures/akshare/stock_news_main_cx.csv`:

```csv
tag,summary,interval_time,pub_time,url
财经,央行上调LPR利率10个基点,刚刚,2026-04-14 09:00:00,https://example.com/macro/1
公司,小米发布新品手机,2小时前,2026-04-14 07:00:00,https://example.com/macro/2
宏观,国家统计局公布3月经济数据,3小时前,2026-04-14 06:30:00,https://example.com/macro/3
行业,新能源车销量再创新高,5小时前,2026-04-14 04:00:00,https://example.com/macro/4
```

- [ ] **Step 6.2: Write failing tests**

Create `tests/dataflows/test_akshare_news.py`:

```python
from pathlib import Path
import pandas as pd
import pytest

from tradingagents.dataflows.akshare import news as ak_news

FIXTURES = Path(__file__).parent.parent / "fixtures" / "akshare"


class TestGetNewsAShare:
    def test_returns_filtered_news(self, monkeypatch):
        df = pd.read_csv(FIXTURES / "stock_news_em_600519.csv")
        monkeypatch.setattr("akshare.stock_news_em", lambda symbol: df.copy())

        result = ak_news.get_news("600519.SH", "2026-04-12", "2026-04-14")

        # within range
        assert "贵州茅台一季度业绩超预期" in result   # 04-13
        assert "白酒行业景气度回升" in result         # 04-12
        # out of range
        assert "茅台经销商大会召开" not in result      # 04-11
        assert "机构调研贵州茅台" not in result        # 04-10

    def test_calls_with_raw_6digit(self, monkeypatch):
        captured = {}
        df = pd.read_csv(FIXTURES / "stock_news_em_600519.csv")

        def fake(symbol):
            captured["symbol"] = symbol
            return df.copy()

        monkeypatch.setattr("akshare.stock_news_em", fake)
        ak_news.get_news("600519.SH", "2026-04-12", "2026-04-14")
        assert captured["symbol"] == "600519"

    def test_returns_message_when_no_news_in_range(self, monkeypatch):
        df = pd.read_csv(FIXTURES / "stock_news_em_600519.csv")
        monkeypatch.setattr("akshare.stock_news_em", lambda symbol: df.copy())
        result = ak_news.get_news("600519.SH", "2026-05-01", "2026-05-10")
        assert "No news" in result or "无新闻" in result


class TestGetGlobalNews:
    def test_returns_macro_summary(self, monkeypatch):
        df = pd.read_csv(FIXTURES / "stock_news_main_cx.csv")
        monkeypatch.setattr("akshare.stock_news_main_cx", lambda: df.copy())

        result = ak_news.get_global_news("2026-04-14", look_back_days=2, limit=5)

        assert "央行上调LPR利率10个基点" in result
        assert "国家统计局公布3月经济数据" in result

    def test_respects_limit(self, monkeypatch):
        df = pd.read_csv(FIXTURES / "stock_news_main_cx.csv")
        monkeypatch.setattr("akshare.stock_news_main_cx", lambda: df.copy())
        result = ak_news.get_global_news("2026-04-14", look_back_days=7, limit=2)
        # The third and fourth headlines should be omitted; check at most 2 '###' headers
        assert result.count("###") <= 2
```

- [ ] **Step 6.3: Run tests to verify they fail**

```bash
python -m pytest tests/dataflows/test_akshare_news.py -v
```
Expected: FAIL — `news` module doesn't exist.

- [ ] **Step 6.4: Implement news.py**

Create `tradingagents/dataflows/akshare/news.py`:

```python
"""akshare-backed news for HK & A-share markets (Chinese sources)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Annotated

import akshare as ak
import pandas as pd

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


def _to_dt(s) -> datetime | None:
    try:
        return pd.to_datetime(s).to_pydatetime()
    except (ValueError, TypeError):
        return None


def get_news(
    ticker: Annotated[str, "ticker symbol"],
    start_date: Annotated[str, "Start date yyyy-mm-dd"],
    end_date: Annotated[str, "End date yyyy-mm-dd"],
) -> str:
    market = detect_market(ticker)
    ak_symbol = to_vendor_symbol(ticker, "akshare")

    if market == Market.CN:
        df = akshare_retry(lambda: ak.stock_news_em(symbol=ak_symbol))
    elif market == Market.HK:
        # akshare's HK stock-specific news endpoint exists but is unreliable;
        # fall back to global Caixin headlines tagged with the ticker.
        try:
            df = akshare_retry(lambda: ak.stock_hk_news_em(symbol=ak_symbol))
        except (AkshareEmptyDataError, AttributeError, Exception) as e:
            logger.warning("HK ticker-specific news failed for %s, using main: %s", ticker, e)
            df = akshare_retry(lambda: ak.stock_news_main_cx())
    else:
        raise AkshareEmptyDataError(f"akshare doesn't serve market {market}")

    if df.empty:
        return f"No news found for {ticker}"

    # akshare em columns (CN A-share): 关键词 / 新闻标题 / 新闻内容 / 发布时间 / 文章来源 / 新闻链接
    # akshare em columns (HK):         tag / summary / pub_time / url        (varies by version)
    title_col = next((c for c in df.columns if c in ("新闻标题", "title", "summary")), None)
    content_col = next((c for c in df.columns if c in ("新闻内容", "content", "summary")), None)
    time_col = next((c for c in df.columns if c in ("发布时间", "pub_time", "datetime")), None)
    source_col = next((c for c in df.columns if c in ("文章来源", "source", "tag")), None)
    url_col = next((c for c in df.columns if c in ("新闻链接", "url", "link")), None)

    if not title_col or not time_col:
        return f"News data for {ticker} returned in unexpected format; columns: {list(df.columns)}"

    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)

    items = []
    for _, row in df.iterrows():
        pub = _to_dt(row[time_col])
        if pub is None or not (start_dt <= pub <= end_dt):
            continue
        title = str(row[title_col]).strip()
        source = str(row[source_col]).strip() if source_col else "Unknown"
        item = f"### {title} (source: {source}, {pub.strftime('%Y-%m-%d %H:%M')})\n"
        if content_col and content_col != title_col:
            content = str(row[content_col]).strip()
            if content and content != "nan":
                item += content + "\n"
        if url_col and pd.notna(row[url_col]):
            item += f"Link: {row[url_col]}\n"
        items.append(item)

    if not items:
        return f"No news found for {ticker} between {start_date} and {end_date}"

    header = format_data_header(ticker, f"News from {start_date} to {end_date}", market)
    return header + "\n".join(items)


def get_global_news(
    curr_date: Annotated[str, "Current date yyyy-mm-dd"],
    look_back_days: Annotated[int, "Days to look back"] = 7,
    limit: Annotated[int, "Max articles"] = 10,
) -> str:
    df = akshare_retry(lambda: ak.stock_news_main_cx())

    if df.empty:
        return f"No global news found for {curr_date}"

    # Caixin-Express columns: tag / summary / interval_time / pub_time / url
    title_col = "summary" if "summary" in df.columns else df.columns[1]
    time_col = "pub_time" if "pub_time" in df.columns else df.columns[3]
    tag_col = "tag" if "tag" in df.columns else df.columns[0]
    url_col = "url" if "url" in df.columns else df.columns[-1]

    end_dt = datetime.strptime(curr_date, "%Y-%m-%d") + timedelta(days=1)
    start_dt = end_dt - timedelta(days=look_back_days + 1)

    items = []
    for _, row in df.iterrows():
        pub = _to_dt(row[time_col])
        if pub is None or not (start_dt <= pub <= end_dt):
            continue
        items.append(
            f"### {row[title_col]} (tag: {row[tag_col]}, {pub.strftime('%Y-%m-%d %H:%M')})\n"
            f"Link: {row[url_col]}\n"
        )
        if len(items) >= limit:
            break

    if not items:
        return f"No global news in the last {look_back_days} days before {curr_date}"

    header = f"## Global Macro News (last {look_back_days} days before {curr_date})\n\n"
    return header + "\n".join(items)
```

- [ ] **Step 6.5: Update akshare/__init__.py**

Edit `tradingagents/dataflows/akshare/__init__.py`:

```python
"""akshare-backed vendor for Hong Kong and China A-share markets."""
from .stock import get_stock_data, get_indicator_window
from .fundamentals import (
    get_fundamentals,
    get_balance_sheet,
    get_cashflow,
    get_income_statement,
    get_insider_transactions,
)
from .news import get_news, get_global_news

__all__ = [
    "get_stock_data", "get_indicator_window",
    "get_fundamentals", "get_balance_sheet", "get_cashflow", "get_income_statement",
    "get_insider_transactions",
    "get_news", "get_global_news",
]
```

- [ ] **Step 6.6: Run tests**

```bash
python -m pytest tests/dataflows/test_akshare_news.py -v
```
Expected: PASS.

- [ ] **Step 6.7: Commit**

```bash
git add tradingagents/dataflows/akshare/__init__.py tradingagents/dataflows/akshare/news.py tests/dataflows/test_akshare_news.py tests/fixtures/akshare/stock_news_em_600519.csv tests/fixtures/akshare/stock_news_main_cx.csv
git commit -m "feat(akshare): add Chinese news (per-ticker + global macro) for HK/A-share"
```

---

## Task 7: Trade calendars (`dataflows/calendars.py`)

**Files:**
- Create: `tradingagents/dataflows/calendars.py`
- Create: `tests/fixtures/akshare/tool_trade_date_hist_sina.csv`
- Test: `tests/dataflows/test_calendars.py`

- [ ] **Step 7.1: Create fixture file**

`tests/fixtures/akshare/tool_trade_date_hist_sina.csv` (covers a multi-week window with weekends and a holiday):

```csv
trade_date
2026-04-01
2026-04-02
2026-04-03
2026-04-07
2026-04-08
2026-04-09
2026-04-10
2026-04-13
2026-04-14
2026-04-15
2026-04-16
2026-04-17
2026-04-20
2026-04-21
2026-04-22
2026-04-23
2026-04-24
2026-04-27
2026-04-28
2026-04-29
2026-04-30
```

(Weekends 4/4-4/5, 4/11-4/12, 4/18-4/19, 4/25-4/26 absent. 4/6 absent as Tomb-Sweeping holiday.)

- [ ] **Step 7.2: Write failing tests**

Create `tests/dataflows/test_calendars.py`:

```python
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from tradingagents.dataflows.calendars import (
    previous_trading_days,
    _refresh_trade_dates,
    _cache_path,
)
from tradingagents.dataflows.markets import Market

FIXTURES = Path(__file__).parent.parent / "fixtures" / "akshare"


@pytest.fixture
def isolated_cache_dir(tmp_path, monkeypatch):
    """Isolate calendar cache to a tmp dir, seed with fixture content."""
    monkeypatch.setattr(
        "tradingagents.dataflows.config.get_config",
        lambda: {"data_cache_dir": str(tmp_path)},
    )
    return tmp_path


def _seed_cn_calendar(tmp_path):
    src = pd.read_csv(FIXTURES / "tool_trade_date_hist_sina.csv")
    dest = tmp_path / "cn_trade_dates.csv"
    src.to_csv(dest, index=False)
    return dest


class TestPreviousTradingDaysCN:
    def test_skips_weekends(self, isolated_cache_dir):
        _seed_cn_calendar(isolated_cache_dir)
        # End on Mon 2026-04-13, look back 5 trading days
        # → Mon 4/13, Fri 4/10, Thu 4/9, Wed 4/8, Tue 4/7
        result = previous_trading_days(Market.CN, "2026-04-13", 5)
        assert result == ["2026-04-13", "2026-04-10", "2026-04-09",
                          "2026-04-08", "2026-04-07"]

    def test_skips_qingming_holiday(self, isolated_cache_dir):
        _seed_cn_calendar(isolated_cache_dir)
        # End 2026-04-08, look back 4 → 4/8, 4/7, 4/3, 4/2 (no 4/4 4/5 4/6)
        result = previous_trading_days(Market.CN, "2026-04-08", 4)
        assert result == ["2026-04-08", "2026-04-07", "2026-04-03", "2026-04-02"]

    def test_returns_n_or_fewer_days(self, isolated_cache_dir):
        _seed_cn_calendar(isolated_cache_dir)
        # Ask for 100, only have ~21 in fixture
        result = previous_trading_days(Market.CN, "2026-04-30", 100)
        assert len(result) > 0
        assert len(result) <= 21

    def test_excludes_dates_after_end(self, isolated_cache_dir):
        _seed_cn_calendar(isolated_cache_dir)
        result = previous_trading_days(Market.CN, "2026-04-15", 3)
        # Should be 4/15, 4/14, 4/13 — not 4/16/4/17
        assert "2026-04-16" not in result
        assert "2026-04-17" not in result
        assert result == ["2026-04-15", "2026-04-14", "2026-04-13"]


class TestPreviousTradingDaysUS:
    def test_us_raises_not_implemented(self, isolated_cache_dir):
        with pytest.raises(NotImplementedError):
            previous_trading_days(Market.US, "2026-04-15", 5)


class TestRefreshTradeDates:
    def test_cn_calls_correct_akshare_endpoint(self, isolated_cache_dir, monkeypatch):
        called = {"yes": False}

        def fake_sina():
            called["yes"] = True
            return pd.read_csv(FIXTURES / "tool_trade_date_hist_sina.csv")

        monkeypatch.setattr("akshare.tool_trade_date_hist_sina", fake_sina)
        path = _cache_path(Market.CN)
        _refresh_trade_dates(Market.CN, path)
        assert called["yes"]
        assert path.exists()

    def test_hk_uses_index_history(self, isolated_cache_dir, monkeypatch):
        captured = {}
        df = pd.DataFrame({
            "date": ["2026-04-13", "2026-04-14", "2026-04-15", "2026-04-16", "2026-04-17"],
            "close": [25000, 25100, 25200, 25300, 25400],
        })

        def fake_hk_index(symbol, start_date, end_date):
            captured["symbol"] = symbol
            return df.copy()

        monkeypatch.setattr("akshare.stock_hk_index_daily_em", fake_hk_index)
        path = _cache_path(Market.HK)
        _refresh_trade_dates(Market.HK, path)
        assert captured["symbol"] == "HSI"
        assert path.exists()
        loaded = pd.read_csv(path)
        assert "trade_date" in loaded.columns
        assert len(loaded) == 5
```

- [ ] **Step 7.3: Run tests to verify they fail**

```bash
python -m pytest tests/dataflows/test_calendars.py -v
```
Expected: FAIL — `calendars` module doesn't exist.

- [ ] **Step 7.4: Implement calendars.py**

Create `tradingagents/dataflows/calendars.py`:

```python
"""Trading calendars for HK and A-share markets (US continues to use yfinance native filtering).

Caches per-market trading-day lists in the data_cache_dir, refreshed every 24h.

For A-share: directly uses akshare.tool_trade_date_hist_sina().
For HK:      uses ^HSI (Hang Seng Index) historical daily data; trading days
             are derived from the unique dates that appear (indexes only trade
             on actual market days).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from tradingagents.dataflows.config import get_config
from tradingagents.dataflows.markets import Market

logger = logging.getLogger(__name__)

_CACHE_TTL_HOURS = 24


def _cache_path(market: Market) -> Path:
    cache_dir = Path(get_config()["data_cache_dir"])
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
        ohlcv = ak.stock_hk_index_daily_em(symbol="HSI", start_date=start, end_date=end)
        date_col = "date" if "date" in ohlcv.columns else ohlcv.columns[0]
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
            logger.warning("calendar refresh failed for %s: %s; using stale cache if present", market, e)
            if not path.exists():
                raise
    df = pd.read_csv(path)
    return df["trade_date"].tolist()


def previous_trading_days(market: Market, end_date: str, n: int) -> list[str]:
    """Return up to N most-recent trading days <= end_date as 'yyyy-mm-dd' strings.

    Order: descending (most recent first).

    US is not supported here — call yfinance directly which uses calendar-day
    fetches naturally filtered by the exchange.
    """
    if market == Market.US:
        raise NotImplementedError(
            "US market uses yfinance native date filtering; do not call previous_trading_days for US."
        )
    end_dt = pd.Timestamp(end_date).date()
    all_dates = [pd.Timestamp(d).date() for d in _load_trade_dates(market)]
    eligible = sorted([d for d in all_dates if d <= end_dt], reverse=True)
    selected = eligible[:n]
    return [d.strftime("%Y-%m-%d") for d in selected]
```

- [ ] **Step 7.5: Run tests to verify they pass**

```bash
python -m pytest tests/dataflows/test_calendars.py -v
```
Expected: PASS.

- [ ] **Step 7.6: Now also re-run Task 4's indicator window tests, which depend on calendars**

Add to `tests/dataflows/test_akshare_stock.py`:

```python
class TestGetIndicatorWindow:
    def test_returns_indicator_for_trading_days(self, monkeypatch, tmp_path):
        # Seed CN trade calendar
        monkeypatch.setattr(
            "tradingagents.dataflows.config.get_config",
            lambda: {"data_cache_dir": str(tmp_path)},
        )
        cal_src = Path(__file__).parent.parent / "fixtures" / "akshare" / "tool_trade_date_hist_sina.csv"
        (tmp_path / "cn_trade_dates.csv").write_text(cal_src.read_text())

        # Provide enough OHLCV data for stockstats to compute (min 30 days for RSI, more for MACD)
        # Synthesize 60 days of data ending 2026-04-15
        import numpy as np
        np.random.seed(42)
        dates = pd.bdate_range(end="2026-04-15", periods=60)
        df = pd.DataFrame({
            "日期": dates,
            "股票代码": "600519",
            "开盘": 1700 + np.random.randn(60) * 5,
            "收盘": 1700 + np.random.randn(60) * 5,
            "最高": 1710 + np.random.randn(60) * 5,
            "最低": 1690 + np.random.randn(60) * 5,
            "成交量": 2000000 + np.random.randint(-200000, 200000, 60),
            "成交额": 0,
            "振幅": 0,
            "涨跌幅": 0,
            "涨跌额": 0,
            "换手率": 0,
        })
        monkeypatch.setattr("akshare.stock_zh_a_hist", lambda **kw: df.copy())

        result = ak_stock.get_indicator_window("600519.SH", "rsi", "2026-04-15", look_back_days=3)

        # Should report 3 trading days (descending). Per fixture: 4/15 4/14 4/13
        assert "2026-04-15" in result
        assert "2026-04-14" in result
        assert "2026-04-13" in result
```

```bash
python -m pytest tests/dataflows/test_akshare_stock.py::TestGetIndicatorWindow -v
```
Expected: PASS.

- [ ] **Step 7.7: Commit**

```bash
git add tradingagents/dataflows/calendars.py tests/dataflows/test_calendars.py tests/fixtures/akshare/tool_trade_date_hist_sina.csv tests/dataflows/test_akshare_stock.py
git commit -m "feat(dataflows): add HK/A-share trade calendars and indicator window"
```

---

## Task 8: Wire akshare into route_to_vendor + add market_vendors config

**Files:**
- Modify: `tradingagents/default_config.py`
- Modify: `tradingagents/dataflows/interface.py`
- Test: `tests/dataflows/test_interface_routing.py`

- [ ] **Step 8.1: Write failing routing tests**

Create `tests/dataflows/test_interface_routing.py`:

```python
import pytest
from unittest.mock import MagicMock

from tradingagents.dataflows.interface import (
    route_to_vendor,
    get_market_vendor_chain,
    VENDOR_METHODS,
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
            "tradingagents.dataflows.config.get_config",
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
            "tradingagents.dataflows.config.get_config",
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
            "tradingagents.dataflows.config.get_config",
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
            "tradingagents.dataflows.config.get_config",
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
            "tradingagents.dataflows.config.get_config",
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
            "tradingagents.dataflows.config.get_config",
            lambda: {
                "data_vendors": {"core_stock_apis": "alpha_vantage,yfinance"},
                "market_vendors": {"CN": {}, "HK": {}, "US": {}},
            },
        )
        chain = get_market_vendor_chain("get_stock_data", Market.US)
        assert chain == ["alpha_vantage", "yfinance"]
```

- [ ] **Step 8.2: Run tests to verify they fail**

```bash
python -m pytest tests/dataflows/test_interface_routing.py -v
```
Expected: FAIL — `get_market_vendor_chain` doesn't exist; current `route_to_vendor` doesn't dispatch by market.

- [ ] **Step 8.3: Update `default_config.py` with `market_vendors`**

Edit `tradingagents/default_config.py`. Replace the file with:

```python
import os

_TRADINGAGENTS_HOME = os.path.join(os.path.expanduser("~"), ".tradingagents")

DEFAULT_CONFIG = {
    "project_dir": os.path.abspath(os.path.join(os.path.dirname(__file__), ".")),
    "results_dir": os.getenv("TRADINGAGENTS_RESULTS_DIR", os.path.join(_TRADINGAGENTS_HOME, "logs")),
    "data_cache_dir": os.getenv("TRADINGAGENTS_CACHE_DIR", os.path.join(_TRADINGAGENTS_HOME, "cache")),
    # LLM settings
    "llm_provider": "openai",
    "deep_think_llm": "gpt-5.4",
    "quick_think_llm": "gpt-5.4-mini",
    "backend_url": "https://api.openai.com/v1",
    # Provider-specific thinking configuration
    "google_thinking_level": None,
    "openai_reasoning_effort": None,
    "anthropic_effort": None,
    # Output language for analyst reports and final decision
    "output_language": "English",
    # Debate and discussion settings
    "max_debate_rounds": 1,
    "max_risk_discuss_rounds": 1,
    "max_recur_limit": 100,
    # Data vendor configuration
    # Legacy / global default vendor per category. Used when market_vendors
    # has no override for the current market+category.
    "data_vendors": {
        "core_stock_apis": "yfinance",
        "technical_indicators": "yfinance",
        "fundamental_data": "yfinance",
        "news_data": "yfinance",
    },
    # Per-market vendor chain overrides. Empty dict {} for a market means
    # "use legacy data_vendors". Comma-separated values inside the strings
    # define a fallback chain (e.g. "akshare,yfinance" tries akshare first).
    "market_vendors": {
        "CN": {
            "core_stock_apis": "akshare",
            "technical_indicators": "akshare",
            "fundamental_data": "akshare",
            "news_data": "akshare",
        },
        "HK": {
            "core_stock_apis": "akshare,yfinance",
            "technical_indicators": "akshare,yfinance",
            "fundamental_data": "akshare,yfinance",
            "news_data": "akshare",
        },
        "US": {},
    },
    # Tool-level configuration (takes precedence over category-level).
    "tool_vendors": {},
}
```

- [ ] **Step 8.4: Update `dataflows/interface.py`**

Replace the routing section of `tradingagents/dataflows/interface.py`:

```python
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

VENDOR_LIST = ["yfinance", "alpha_vantage", "akshare"]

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
        except (AlphaVantageRateLimitError, AkshareEmptyDataError) as e:
            last_exc = e
            continue
        except UnsupportedMarketError as e:
            last_exc = e
            continue

    if last_exc:
        raise RuntimeError(f"All vendors exhausted for '{method}' on market {market.value}: {last_exc}")
    raise RuntimeError(f"No available vendor for '{method}' on market {market.value}")
```

- [ ] **Step 8.5: Run all routing tests**

```bash
python -m pytest tests/dataflows/test_interface_routing.py -v
```
Expected: PASS.

- [ ] **Step 8.6: Run the full dataflows + agents existing test suite to confirm no regression**

```bash
python -m pytest tests/ -v
```
Expected: PASS, including legacy `tests/test_ticker_symbol_handling.py`. **Note**: that legacy test calls `build_instrument_context("7203.T")` and asserts `"exchange suffix" in context`. Since we haven't changed `build_instrument_context` yet (Phase 2), it should still pass.

- [ ] **Step 8.7: Commit**

```bash
git add tradingagents/default_config.py tradingagents/dataflows/interface.py tests/dataflows/test_interface_routing.py
git commit -m "feat(dataflows): per-market vendor routing in route_to_vendor"
```

---

# Phase 2 — Agent Localization

## Task 9: Localize `build_instrument_context` for HK/CN

**Files:**
- Modify: `tradingagents/agents/utils/agent_utils.py`
- Modify: `tests/test_ticker_symbol_handling.py` (update legacy assertion)
- Test: `tests/agents/test_instrument_context.py`

- [ ] **Step 9.1: Write failing tests for new market-aware behavior**

Create `tests/agents/test_instrument_context.py`:

```python
import pytest

from tradingagents.agents.utils.agent_utils import build_instrument_context


class TestUSContext:
    def test_aapl_preserves_existing_format(self):
        ctx = build_instrument_context("AAPL")
        assert "AAPL" in ctx
        # US bucket must NOT include CN/HK-only terms
        assert "CSRC" not in ctx
        assert "SFC" not in ctx
        assert "CNY" not in ctx
        assert "HKD" not in ctx

    def test_jp_ticker_still_us_bucket(self):
        ctx = build_instrument_context("7203.T")
        assert "7203.T" in ctx
        assert "exchange suffix" in ctx  # legacy expectation


class TestCNContext:
    def test_cn_includes_csrc_currency_regulators(self):
        ctx = build_instrument_context("600519.SH")
        assert "600519.SH" in ctx
        assert "CSRC" in ctx
        assert "中国证监会" in ctx
        assert "CNY" in ctx
        assert "Shanghai" in ctx or "Shenzhen" in ctx
        assert "涨跌停" in ctx or "price limit" in ctx.lower()

    def test_cn_mentions_chinese_news_keywords(self):
        ctx = build_instrument_context("000858.SZ")
        # Hint that news keywords should be Chinese
        assert "Chinese" in ctx or "中文" in ctx


class TestHKContext:
    def test_hk_includes_hkex_sfc_hkd(self):
        ctx = build_instrument_context("00700.HK")
        assert "00700.HK" in ctx
        assert "HKEX" in ctx
        assert "SFC" in ctx
        assert "HKD" in ctx

    def test_hk_mentions_bilingual_news(self):
        ctx = build_instrument_context("00700.HK")
        assert "中文" in ctx or "Chinese" in ctx


class TestCompanyNameInjection:
    def test_resolved_name_appears_in_context(self, monkeypatch):
        monkeypatch.setattr(
            "tradingagents.dataflows.markets.resolve_company_name",
            lambda t: "贵州茅台" if t == "600519.SH" else None,
        )
        ctx = build_instrument_context("600519.SH")
        assert "贵州茅台" in ctx

    def test_no_name_resolved_does_not_break(self, monkeypatch):
        monkeypatch.setattr(
            "tradingagents.dataflows.markets.resolve_company_name",
            lambda t: None,
        )
        ctx = build_instrument_context("600519.SH")
        # Should still produce valid context
        assert "600519.SH" in ctx
```

- [ ] **Step 9.2: Run tests to verify they fail**

```bash
python -m pytest tests/agents/test_instrument_context.py -v
```
Expected: FAIL — current `build_instrument_context` returns the same string for all tickers, so CN/HK-specific assertions fail.

- [ ] **Step 9.3: Update `tests/test_ticker_symbol_handling.py` to be market-aware**

Replace `tests/test_ticker_symbol_handling.py`:

```python
import unittest

from cli.utils import normalize_ticker_symbol
from tradingagents.agents.utils.agent_utils import build_instrument_context


class TickerSymbolHandlingTests(unittest.TestCase):
    def test_normalize_ticker_symbol_preserves_exchange_suffix(self):
        self.assertEqual(normalize_ticker_symbol(" cnc.to "), "CNC.TO")

    def test_build_instrument_context_us_bucket_keeps_legacy_text(self):
        # Non-CN/HK tickers (e.g. .T Tokyo) fall into US bucket and
        # use the legacy guidance about preserving the exchange suffix.
        context = build_instrument_context("7203.T")
        self.assertIn("7203.T", context)
        self.assertIn("exchange suffix", context)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 9.4: Implement market-aware `build_instrument_context`**

Edit `tradingagents/agents/utils/agent_utils.py`. Replace the `build_instrument_context` function:

```python
def build_instrument_context(ticker: str) -> str:
    """Describe the instrument so agents preserve exchange-qualified tickers and use market-specific vocabulary."""
    from tradingagents.dataflows.markets import (
        Market,
        detect_market,
        normalize_ticker,
        resolve_company_name,
    )

    try:
        canonical = normalize_ticker(ticker)
    except ValueError:
        canonical = ticker

    try:
        market = detect_market(canonical)
    except ValueError:
        market = Market.US

    name = resolve_company_name(canonical) if market in (Market.CN, Market.HK) else None
    name_clause = f" Company name: {name}." if name else ""

    if market == Market.CN:
        return (
            f"The instrument is `{canonical}`, listed on China A-share market "
            f"(Shanghai/Shenzhen Stock Exchange).{name_clause} "
            f"Currency: CNY. Regulator: CSRC (中国证监会). "
            f"News and disclosures are primarily in Chinese; prefer Chinese keywords "
            f"(e.g. 央行/证监会/A股/北向资金) when searching news. "
            f"Daily price limits apply (±10% main board, ±5% ST, ±20% STAR/创业板; 涨跌停制度). "
            f"Use this exact ticker `{canonical}` in every tool call, report, and recommendation."
        )

    if market == Market.HK:
        return (
            f"The instrument is `{canonical}`, listed on Hong Kong Stock Exchange (HKEX)."
            f"{name_clause} Currency: HKD. Regulator: SFC (香港证监会). "
            f"Earnings reports follow HK standards (interim & annual). "
            f"News blends English and Chinese sources; use both English and 中文 keywords. "
            f"Use this exact ticker `{canonical}` in every tool call."
        )

    # US bucket (including .T, .TO, .L, etc.)
    return (
        f"The instrument to analyze is `{canonical}`. "
        f"Use this exact ticker in every tool call, report, and recommendation, "
        f"preserving any exchange suffix (e.g. `.TO`, `.L`, `.HK`, `.T`)."
    )
```

- [ ] **Step 9.5: Run all tests to verify they pass**

```bash
python -m pytest tests/ -v
```
Expected: PASS — both new `test_instrument_context.py` and updated legacy test.

- [ ] **Step 9.6: Commit**

```bash
git add tradingagents/agents/utils/agent_utils.py tests/agents/test_instrument_context.py tests/test_ticker_symbol_handling.py tests/agents/__init__.py
git commit -m "feat(agents): localize instrument_context for HK/CN markets"
```

---

## Task 10: News analyst — market-specific search hints

**Files:**
- Modify: `tradingagents/agents/analysts/news_analyst.py`
- Test: `tests/agents/test_news_analyst_prompt.py`

- [ ] **Step 10.1: Write failing test for prompt content**

Create `tests/agents/test_news_analyst_prompt.py`:

```python
"""Test that news_analyst's system_message includes market-specific hints.

We don't run the full LLM chain — we extract the system_message text the
node would build for a given ticker, by introspecting the prompt template.
"""
import re
from unittest.mock import MagicMock

import pytest

from tradingagents.agents.analysts.news_analyst import create_news_analyst


def _extract_system_text(llm_mock, state):
    """Run the analyst node, capture the prompt that gets passed to llm.bind_tools."""
    captured = {}

    fake_chain_result = MagicMock()
    fake_chain_result.tool_calls = []
    fake_chain_result.content = "ok"

    def fake_invoke(messages):
        return fake_chain_result

    fake_bound = MagicMock()
    fake_bound.invoke = fake_invoke
    llm_mock.bind_tools.return_value = fake_bound

    # Capture the partial template
    real_partial = None
    def patched_or(self, other):
        # Capture the prompt before binding
        captured["prompt"] = self
        return fake_bound

    from langchain_core.prompts import ChatPromptTemplate
    monkey_target = ChatPromptTemplate.__or__
    ChatPromptTemplate.__or__ = patched_or
    try:
        node = create_news_analyst(llm_mock)
        node(state)
    finally:
        ChatPromptTemplate.__or__ = monkey_target

    prompt = captured["prompt"]
    # The system message is the first message; render it with .partial state
    return str(prompt.messages[0].prompt.template) + " " + str(prompt.messages[0].prompt.partial_variables.get("system_message", ""))


class TestNewsAnalystMarketHints:
    def test_cn_ticker_includes_chinese_keywords(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "600519.SH", "messages": []}
        text = _extract_system_text(llm, state)
        assert "央行" in text or "证监会" in text or "北向资金" in text

    def test_hk_ticker_includes_hk_keywords(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "00700.HK", "messages": []}
        text = _extract_system_text(llm, state)
        assert "南向资金" in text or "恒生指数" in text or "金管局" in text

    def test_us_ticker_keeps_english_keywords(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "AAPL", "messages": []}
        text = _extract_system_text(llm, state)
        # US prompt should not have CN-specific Chinese keywords
        assert "央行" not in text
        assert "南向资金" not in text
```

- [ ] **Step 10.2: Run test to verify failure**

```bash
python -m pytest tests/agents/test_news_analyst_prompt.py -v
```
Expected: FAIL — current prompt has no market-specific hints.

- [ ] **Step 10.3: Update `news_analyst.py`**

Replace `tradingagents/agents/analysts/news_analyst.py`:

```python
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from tradingagents.agents.utils.agent_utils import (
    build_instrument_context,
    get_global_news,
    get_language_instruction,
    get_news,
)
from tradingagents.dataflows.config import get_config
from tradingagents.dataflows.markets import Market, detect_market


_MARKET_NEWS_HINTS = {
    Market.US: (
        " Search keywords: 'Federal Reserve', 'inflation', 'earnings',"
        " the company's English name."
    ),
    Market.CN: (
        " 搜索关键词建议: 央行、证监会、外资流入、北向资金、行业政策、公司中文名 (if available)."
        " Pay attention to A-share specific events: 涨跌停、停牌、分红送转、ST 风险预警."
    ),
    Market.HK: (
        " 搜索关键词建议: 香港金管局、南向资金、恒生指数成分股变动、公司中英文名."
        " Pay attention to HK-specific events: 配股、回购、股权激励、Stock Connect 资金流向."
    ),
}


def create_news_analyst(llm):
    def news_analyst_node(state):
        current_date = state["trade_date"]
        ticker = state["company_of_interest"]
        instrument_context = build_instrument_context(ticker)
        try:
            market = detect_market(ticker)
        except ValueError:
            market = Market.US
        market_hint = _MARKET_NEWS_HINTS.get(market, _MARKET_NEWS_HINTS[Market.US])

        tools = [get_news, get_global_news]

        system_message = (
            "You are a news researcher tasked with analyzing recent news and trends "
            "over the past week. Please write a comprehensive report of the current "
            "state of the world that is relevant for trading and macroeconomics. "
            "Use the available tools: get_news(query, start_date, end_date) for "
            "company-specific or targeted news searches, and get_global_news("
            "curr_date, look_back_days, limit) for broader macroeconomic news. "
            "Provide specific, actionable insights with supporting evidence to help "
            "traders make informed decisions."
            + market_hint
            + " Make sure to append a Markdown table at the end of the report to "
            "organize key points in the report, organized and easy to read."
            + get_language_instruction()
        )

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a helpful AI assistant, collaborating with other assistants."
                    " Use the provided tools to progress towards answering the question."
                    " If you are unable to fully answer, that's OK; another assistant with different tools"
                    " will help where you left off. Execute what you can to make progress."
                    " If you or any other assistant has the FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL** or deliverable,"
                    " prefix your response with FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL** so the team knows to stop."
                    " You have access to the following tools: {tool_names}.\n{system_message}"
                    "For your reference, the current date is {current_date}. {instrument_context}",
                ),
                MessagesPlaceholder(variable_name="messages"),
            ]
        )

        prompt = prompt.partial(system_message=system_message)
        prompt = prompt.partial(tool_names=", ".join([tool.name for tool in tools]))
        prompt = prompt.partial(current_date=current_date)
        prompt = prompt.partial(instrument_context=instrument_context)

        chain = prompt | llm.bind_tools(tools)
        result = chain.invoke(state["messages"])

        report = ""
        if len(result.tool_calls) == 0:
            report = result.content

        return {"messages": [result], "news_report": report}

    return news_analyst_node
```

- [ ] **Step 10.4: Verify tests pass**

```bash
python -m pytest tests/agents/test_news_analyst_prompt.py -v
```
Expected: PASS.

- [ ] **Step 10.5: Commit**

```bash
git add tradingagents/agents/analysts/news_analyst.py tests/agents/test_news_analyst_prompt.py
git commit -m "feat(news_analyst): add market-specific search keyword hints"
```

---

## Task 11: Market analyst — A-share/HK trading rules hint

**Files:**
- Modify: `tradingagents/agents/analysts/market_analyst.py`
- Test: extend `tests/agents/test_market_analyst_prompt.py` (new file)

- [ ] **Step 11.1: Write failing test**

Create `tests/agents/test_market_analyst_prompt.py`:

```python
from unittest.mock import MagicMock

import pytest
from langchain_core.prompts import ChatPromptTemplate

from tradingagents.agents.analysts.market_analyst import create_market_analyst


def _capture_system_text(llm, state):
    captured = {}
    real_or = ChatPromptTemplate.__or__

    fake_result = MagicMock()
    fake_result.tool_calls = []
    fake_result.content = "ok"

    fake_bound = MagicMock()
    fake_bound.invoke = lambda messages: fake_result
    llm.bind_tools.return_value = fake_bound

    def patched_or(self, other):
        captured["prompt"] = self
        return fake_bound

    ChatPromptTemplate.__or__ = patched_or
    try:
        node = create_market_analyst(llm)
        node(state)
    finally:
        ChatPromptTemplate.__or__ = real_or

    prompt = captured["prompt"]
    sys_msg = prompt.messages[0].prompt.partial_variables.get("system_message", "")
    return str(sys_msg) + " " + str(prompt.messages[0].prompt.template)


class TestMarketAnalystTradingHints:
    def test_cn_includes_price_limit_hint(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "600519.SH", "messages": []}
        text = _capture_system_text(llm, state)
        assert "price limit" in text.lower() or "涨跌停" in text or "±10%" in text

    def test_hk_includes_lot_size_hint(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "00700.HK", "messages": []}
        text = _capture_system_text(llm, state)
        assert "lot" in text.lower() or "T+2" in text

    def test_us_omits_china_specific_hints(self):
        llm = MagicMock()
        state = {"trade_date": "2026-04-15", "company_of_interest": "AAPL", "messages": []}
        text = _capture_system_text(llm, state)
        assert "涨跌停" not in text
        assert "T+1" not in text
```

- [ ] **Step 11.2: Run to verify fail**

```bash
python -m pytest tests/agents/test_market_analyst_prompt.py -v
```
Expected: FAIL.

- [ ] **Step 11.3: Update `market_analyst.py`**

Replace `tradingagents/agents/analysts/market_analyst.py`:

```python
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from tradingagents.agents.utils.agent_utils import (
    build_instrument_context,
    get_indicators,
    get_language_instruction,
    get_stock_data,
)
from tradingagents.dataflows.config import get_config
from tradingagents.dataflows.markets import Market, detect_market


_MARKET_TRADING_HINTS = {
    Market.US: "",
    Market.CN: (
        " Note: A-share has daily price limits (±10% main board, ±5% ST, "
        "±20% STAR/创业板; 涨跌停制度), 100 shares per lot, T+1 settlement. "
        "Mention these constraints if relevant to entry timing or stop-loss design."
    ),
    Market.HK: (
        " Note: HK has variable lot sizes (board lot per stock; commonly 100, "
        "200, 500, or 1000). T+2 settlement. No daily price limit but trading "
        "halts apply. Mention lot-size impact for small accounts if relevant."
    ),
}

_BASE_SYSTEM_MESSAGE = """You are a trading assistant tasked with analyzing financial markets. Your role is to select the **most relevant indicators** for a given market condition or trading strategy from the following list. The goal is to choose up to **8 indicators** that provide complementary insights without redundancy. Categories and each category's indicators are:

Moving Averages:
- close_50_sma: 50 SMA: A medium-term trend indicator. Usage: Identify trend direction and serve as dynamic support/resistance. Tips: It lags price; combine with faster indicators for timely signals.
- close_200_sma: 200 SMA: A long-term trend benchmark. Usage: Confirm overall market trend and identify golden/death cross setups. Tips: It reacts slowly; best for strategic trend confirmation rather than frequent trading entries.
- close_10_ema: 10 EMA: A responsive short-term average. Usage: Capture quick shifts in momentum and potential entry points. Tips: Prone to noise in choppy markets; use alongside longer averages for filtering false signals.

MACD Related:
- macd: MACD: Computes momentum via differences of EMAs. Usage: Look for crossovers and divergence as signals of trend changes. Tips: Confirm with other indicators in low-volatility or sideways markets.
- macds: MACD Signal: An EMA smoothing of the MACD line. Usage: Use crossovers with the MACD line to trigger trades. Tips: Should be part of a broader strategy to avoid false positives.
- macdh: MACD Histogram: Shows the gap between the MACD line and its signal. Usage: Visualize momentum strength and spot divergence early. Tips: Can be volatile; complement with additional filters in fast-moving markets.

Momentum Indicators:
- rsi: RSI: Measures momentum to flag overbought/oversold conditions. Usage: Apply 70/30 thresholds and watch for divergence to signal reversals. Tips: In strong trends, RSI may remain extreme; always cross-check with trend analysis.

Volatility Indicators:
- boll: Bollinger Middle: A 20 SMA serving as the basis for Bollinger Bands. Usage: Acts as a dynamic benchmark for price movement. Tips: Combine with the upper and lower bands to effectively spot breakouts or reversals.
- boll_ub: Bollinger Upper Band: Typically 2 standard deviations above the middle line. Usage: Signals potential overbought conditions and breakout zones. Tips: Confirm signals with other tools; prices may ride the band in strong trends.
- boll_lb: Bollinger Lower Band: Typically 2 standard deviations below the middle line. Usage: Indicates potential oversold conditions. Tips: Use additional analysis to avoid false reversal signals.
- atr: ATR: Averages true range to measure volatility. Usage: Set stop-loss levels and adjust position sizes based on current market volatility. Tips: It's a reactive measure, so use it as part of a broader risk management strategy.

Volume-Based Indicators:
- vwma: VWMA: A moving average weighted by volume. Usage: Confirm trends by integrating price action with volume data. Tips: Watch for skewed results from volume spikes; use in combination with other volume analyses.

- Select indicators that provide diverse and complementary information. Avoid redundancy (e.g., do not select both rsi and stochrsi). Also briefly explain why they are suitable for the given market context. When you tool call, please use the exact name of the indicators provided above as they are defined parameters, otherwise your call will fail. Please make sure to call get_stock_data first to retrieve the CSV that is needed to generate indicators. Then use get_indicators with the specific indicator names. Write a very detailed and nuanced report of the trends you observe. Provide specific, actionable insights with supporting evidence to help traders make informed decisions."""


def create_market_analyst(llm):

    def market_analyst_node(state):
        current_date = state["trade_date"]
        ticker = state["company_of_interest"]
        instrument_context = build_instrument_context(ticker)
        try:
            market = detect_market(ticker)
        except ValueError:
            market = Market.US

        tools = [get_stock_data, get_indicators]

        system_message = (
            _BASE_SYSTEM_MESSAGE
            + _MARKET_TRADING_HINTS.get(market, "")
            + " Make sure to append a Markdown table at the end of the report to organize key points in the report, organized and easy to read."
            + get_language_instruction()
        )

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a helpful AI assistant, collaborating with other assistants."
                    " Use the provided tools to progress towards answering the question."
                    " If you are unable to fully answer, that's OK; another assistant with different tools"
                    " will help where you left off. Execute what you can to make progress."
                    " If you or any other assistant has the FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL** or deliverable,"
                    " prefix your response with FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL** so the team knows to stop."
                    " You have access to the following tools: {tool_names}.\n{system_message}"
                    "For your reference, the current date is {current_date}. {instrument_context}",
                ),
                MessagesPlaceholder(variable_name="messages"),
            ]
        )

        prompt = prompt.partial(system_message=system_message)
        prompt = prompt.partial(tool_names=", ".join([tool.name for tool in tools]))
        prompt = prompt.partial(current_date=current_date)
        prompt = prompt.partial(instrument_context=instrument_context)

        chain = prompt | llm.bind_tools(tools)
        result = chain.invoke(state["messages"])

        report = ""
        if len(result.tool_calls) == 0:
            report = result.content

        return {"messages": [result], "market_report": report}

    return market_analyst_node
```

- [ ] **Step 11.4: Verify tests pass**

```bash
python -m pytest tests/agents/test_market_analyst_prompt.py -v
```
Expected: PASS.

- [ ] **Step 11.5: Commit**

```bash
git add tradingagents/agents/analysts/market_analyst.py tests/agents/test_market_analyst_prompt.py
git commit -m "feat(market_analyst): add HK/A-share trading rules hints"
```

---

# Phase 3 — UI Changes

## Task 12: Backend `markets` API (`server/api/routes/markets.py`)

**Files:**
- Create: `server/api/routes/markets.py`
- Modify: `server/main.py` (register router)
- Test: `tests/server/test_markets_api.py`

- [ ] **Step 12.1: Write failing test**

Create `tests/server/test_markets_api.py`:

```python
from fastapi.testclient import TestClient
import pytest

from server.main import app


client = TestClient(app)


class TestDetectEndpoint:
    def test_a_share_6digit(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": "600519"})
        assert r.status_code == 200
        body = r.json()
        assert body["market"] == "CN"
        assert body["ticker"] == "600519.SH"

    def test_hk_4digit(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": "0700"})
        assert r.status_code == 200
        body = r.json()
        assert body["market"] == "HK"
        assert body["ticker"] == "00700.HK"

    def test_us_aapl(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": "aapl"})
        assert r.status_code == 200
        body = r.json()
        assert body["market"] == "US"
        assert body["ticker"] == "AAPL"

    def test_invalid_ticker_returns_400(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": ""})
        # FastAPI validates min_length → 422
        assert r.status_code == 422

    def test_invalid_a_share_first_char_returns_400(self):
        r = client.get("/api/v1/markets/detect", params={"ticker": "500000"})
        assert r.status_code == 400


class TestPopularEndpoint:
    @pytest.mark.parametrize("market", ["US", "HK", "CN"])
    def test_returns_list(self, market):
        r = client.get("/api/v1/markets/popular", params={"market": market})
        assert r.status_code == 200
        items = r.json()
        assert isinstance(items, list)
        assert len(items) >= 5
        for item in items:
            assert "ticker" in item
            assert "name" in item

    def test_invalid_market_returns_422(self):
        r = client.get("/api/v1/markets/popular", params={"market": "INVALID"})
        assert r.status_code == 422

    def test_cn_popular_includes_known_ticker(self):
        r = client.get("/api/v1/markets/popular", params={"market": "CN"})
        tickers = [it["ticker"] for it in r.json()]
        assert "600519.SH" in tickers
```

- [ ] **Step 12.2: Run test to verify fail**

```bash
python -m pytest tests/server/test_markets_api.py -v
```
Expected: FAIL — `/api/v1/markets/*` endpoints don't exist.

- [ ] **Step 12.3: Implement the markets router**

Create `server/api/routes/markets.py`:

```python
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from tradingagents.dataflows.markets import (
    Market,
    detect_market,
    normalize_ticker,
    resolve_company_name,
)

router = APIRouter(prefix="/api/v1/markets", tags=["markets"])


class DetectResponse(BaseModel):
    market: str
    ticker: str
    company_name: str | None = None


class PopularItem(BaseModel):
    ticker: str
    name: str


# Curated popular tickers per market. Names will be displayed in the UI button labels.
_POPULAR: dict[str, list[tuple[str, str]]] = {
    "US": [
        ("SPY", "S&P 500 ETF"),
        ("NVDA", "NVIDIA"),
        ("AAPL", "Apple"),
        ("TSLA", "Tesla"),
        ("MSFT", "Microsoft"),
        ("GOOGL", "Alphabet"),
        ("AMZN", "Amazon"),
        ("META", "Meta"),
    ],
    "HK": [
        ("00700.HK", "腾讯控股"),
        ("09988.HK", "阿里巴巴"),
        ("03690.HK", "美团"),
        ("01810.HK", "小米集团"),
        ("02318.HK", "中国平安"),
        ("00388.HK", "香港交易所"),
        ("01024.HK", "快手"),
    ],
    "CN": [
        ("600519.SH", "贵州茅台"),
        ("000858.SZ", "五粮液"),
        ("300750.SZ", "宁德时代"),
        ("601318.SH", "中国平安"),
        ("000333.SZ", "美的集团"),
        ("002594.SZ", "比亚迪"),
        ("688981.SH", "中芯国际"),
    ],
}


@router.get("/detect", response_model=DetectResponse)
async def detect(ticker: str = Query(..., min_length=1)):
    try:
        normalized = normalize_ticker(ticker)
        market = detect_market(normalized)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    name = resolve_company_name(normalized)
    return DetectResponse(market=market.value, ticker=normalized, company_name=name)


@router.get("/popular", response_model=list[PopularItem])
async def popular(market: str = Query(..., regex="^(US|HK|CN)$")):
    items = _POPULAR.get(market, [])
    return [PopularItem(ticker=t, name=n) for t, n in items]
```

- [ ] **Step 12.4: Register router in `server/main.py`**

Edit `server/main.py`. In the `from server.api.routes import ...` line, add `markets`:

```python
from server.api.routes import analyses, settings, models, markets
```

And in the router-include block:

```python
app.include_router(analyses.router)
app.include_router(settings.router)
app.include_router(models.router)
app.include_router(markets.router)
```

- [ ] **Step 12.5: Run tests**

```bash
python -m pytest tests/server/test_markets_api.py -v
```
Expected: PASS.

- [ ] **Step 12.6: Commit**

```bash
git add server/api/routes/markets.py server/main.py tests/server/test_markets_api.py tests/server/__init__.py
git commit -m "feat(server): add /api/v1/markets/detect and /popular endpoints"
```

---

## Task 13: Normalize ticker on `AnalysisCreate`

**Files:**
- Modify: `server/api/schemas.py`
- Modify: `server/api/routes/analyses.py`
- Test: `tests/server/test_analyses_normalization.py`

- [ ] **Step 13.1: Write failing test**

Create `tests/server/test_analyses_normalization.py`:

```python
from datetime import date
from fastapi.testclient import TestClient
import pytest

from server.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def stub_taskmanager(monkeypatch):
    """Avoid actually launching the analysis task during these schema tests."""
    monkeypatch.setattr("server.core.task_manager.task_manager.start_analysis", lambda *a, **kw: None)


class TestTickerNormalization:
    def test_create_with_6digit_normalizes_to_sh(self, client):
        r = client.post(
            "/api/v1/analyses",
            json={
                "ticker": "600519",
                "analysis_date": str(date.today()),
                "analysts": ["market"],
                "research_depth": 1,
            },
        )
        assert r.status_code == 201
        assert r.json()["ticker"] == "600519.SH"

    def test_create_with_4digit_normalizes_to_hk(self, client):
        r = client.post(
            "/api/v1/analyses",
            json={
                "ticker": "0700",
                "analysis_date": str(date.today()),
                "analysts": ["market"],
                "research_depth": 1,
            },
        )
        assert r.status_code == 201
        assert r.json()["ticker"] == "00700.HK"

    def test_create_with_invalid_ticker_returns_422(self, client):
        r = client.post(
            "/api/v1/analyses",
            json={
                "ticker": "500000",  # invalid first char for A-share
                "analysis_date": str(date.today()),
                "analysts": ["market"],
                "research_depth": 1,
            },
        )
        assert r.status_code == 422 or r.status_code == 400
```

- [ ] **Step 13.2: Run test (fail)**

```bash
python -m pytest tests/server/test_analyses_normalization.py -v
```
Expected: FAIL — `ticker` is currently just `.upper()`'d without market normalization.

- [ ] **Step 13.3: Update `server/api/schemas.py`**

Edit `server/api/schemas.py`. Update `AnalysisCreate`:

```python
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class AnalysisCreate(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=20)
    analysis_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    analysts: list[str] = Field(default=["market", "social", "news", "fundamentals"])
    research_depth: int = Field(default=1, ge=1, le=5)
    llm_provider: Optional[str] = None
    deep_think_llm: Optional[str] = None
    quick_think_llm: Optional[str] = None
    backend_url: Optional[str] = None
    output_language: Optional[str] = None

    @field_validator("ticker")
    @classmethod
    def _normalize_ticker(cls, v: str) -> str:
        from tradingagents.dataflows.markets import normalize_ticker
        try:
            return normalize_ticker(v)
        except ValueError as e:
            raise ValueError(f"Invalid ticker: {e}")
```

- [ ] **Step 13.4: Update `server/api/routes/analyses.py`** to remove the now-redundant `.upper()`

Edit `server/api/routes/analyses.py`. Find:

```python
analysis = await repo.create(
    ticker=body.ticker.upper(),
    analysis_date=body.analysis_date,
    config_snapshot=config_snapshot,
)
```

Replace with:

```python
analysis = await repo.create(
    ticker=body.ticker,
    analysis_date=body.analysis_date,
    config_snapshot=config_snapshot,
)
```

(`body.ticker` is already normalized by the validator.)

- [ ] **Step 13.5: Run tests**

```bash
python -m pytest tests/server/test_analyses_normalization.py -v
```
Expected: PASS.

- [ ] **Step 13.6: Run full test suite to confirm no regression**

```bash
python -m pytest tests/ -v
```
Expected: all green.

- [ ] **Step 13.7: Commit**

```bash
git add server/api/schemas.py server/api/routes/analyses.py tests/server/test_analyses_normalization.py
git commit -m "feat(server): normalize ticker in AnalysisCreate via field_validator"
```

---

## Task 14: Web — markets API client + types

**Files:**
- Create: `web/src/api/markets.ts`
- Modify: `web/src/types/index.ts` (or wherever types are declared)

- [ ] **Step 14.1: Inspect type definitions to find the right file**

```bash
ls web/src/types/
```
Expected: shows existing types module(s). Add Market types to the existing `index.ts`.

- [ ] **Step 14.2: Add types**

Edit `web/src/types/index.ts`. Append:

```typescript
export type MarketCode = "US" | "HK" | "CN";

export interface MarketDetectResponse {
  market: MarketCode;
  ticker: string;
  company_name: string | null;
}

export interface MarketPopularItem {
  ticker: string;
  name: string;
}
```

- [ ] **Step 14.3: Create `web/src/api/markets.ts`**

```typescript
import client from "./client";
import type { MarketCode, MarketDetectResponse, MarketPopularItem } from "@/types";

export async function detectMarket(ticker: string): Promise<MarketDetectResponse> {
  const res = await client.get("/markets/detect", { params: { ticker } });
  return res.data;
}

export async function getPopularTickers(market: MarketCode): Promise<MarketPopularItem[]> {
  const res = await client.get("/markets/popular", { params: { market } });
  return res.data;
}
```

- [ ] **Step 14.4: Smoke-verify build**

```bash
cd web && npm run build
```
Expected: Vite build succeeds without TypeScript errors.

- [ ] **Step 14.5: Commit**

```bash
cd .. && git add web/src/api/markets.ts web/src/types/index.ts
git commit -m "feat(web): add markets API client (detect, popular)"
```

---

## Task 15: Web — NewAnalysis market Tab + live detection

**Files:**
- Modify: `web/src/pages/NewAnalysis.tsx`

- [ ] **Step 15.1: Replace `NewAnalysis.tsx` Step 0**

Edit `web/src/pages/NewAnalysis.tsx`. Replace the entire file:

```tsx
import { useState, useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { ContextPanel } from "@/components/layout/ContextPanel";
import { useAnalysisStore } from "@/stores/analysisStore";
import * as analysisApi from "@/api/analyses";
import * as marketsApi from "@/api/markets";
import { cn } from "@/lib/utils";
import type { MarketCode, MarketPopularItem, MarketDetectResponse } from "@/types";

const MARKETS: { id: MarketCode; label: string }[] = [
  { id: "US", label: "US 美股" },
  { id: "HK", label: "HK 港股" },
  { id: "CN", label: "CN A股" },
];

const ANALYSTS = [
  { id: "market", label: "Market (Technical) 市场(技术)" },
  { id: "social", label: "Social (Sentiment) 社交(情绪)" },
  { id: "news", label: "News 新闻" },
  { id: "fundamentals", label: "Fundamentals 基本面" },
];

const DEPTHS = [
  { value: 1, label: "Quick 快速", desc: "1 debate round 1轮辩论" },
  { value: 3, label: "Standard 标准", desc: "3 debate rounds 3轮辩论" },
  { value: 5, label: "Deep 深度", desc: "5 debate rounds 5轮辩论" },
];

const MARKET_LABEL_MAP: Record<MarketCode, string> = {
  US: "美股",
  HK: "港股·港交所",
  CN: "A股·沪深",
};

export default function NewAnalysis() {
  const navigate = useNavigate();
  const { addAnalysis, setActiveAnalysis, resetStream } = useAnalysisStore();
  const [step, setStep] = useState(0);

  const initialMarket = (typeof window !== "undefined"
    ? (localStorage.getItem("ta:lastMarket") as MarketCode | null)
    : null) ?? "US";
  const [market, setMarket] = useState<MarketCode>(initialMarket);

  const [ticker, setTicker] = useState("");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [analysts, setAnalysts] = useState<string[]>(["market", "social", "news", "fundamentals"]);
  const [depth, setDepth] = useState(1);
  const [submitting, setSubmitting] = useState(false);

  const [popular, setPopular] = useState<MarketPopularItem[]>([]);
  const [detected, setDetected] = useState<MarketDetectResponse | null>(null);
  const [detectError, setDetectError] = useState<string | null>(null);

  // Load popular tickers for the active market tab
  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const items = await marketsApi.getPopularTickers(market);
        if (!cancelled) setPopular(items);
      } catch {
        if (!cancelled) setPopular([]);
      }
    })();
    return () => { cancelled = true; };
  }, [market]);

  // Debounced detection on ticker change
  useEffect(() => {
    if (!ticker.trim()) {
      setDetected(null);
      setDetectError(null);
      return;
    }
    const handle = setTimeout(async () => {
      try {
        const res = await marketsApi.detectMarket(ticker.trim());
        setDetected(res);
        setDetectError(null);
      } catch (e: unknown) {
        setDetected(null);
        setDetectError(e instanceof Error ? e.message : "detect failed");
      }
    }, 300);
    return () => clearTimeout(handle);
  }, [ticker]);

  const onSelectMarket = useCallback((id: MarketCode) => {
    setMarket(id);
    if (typeof window !== "undefined") {
      localStorage.setItem("ta:lastMarket", id);
    }
  }, []);

  const toggleAnalyst = (id: string) => {
    setAnalysts((prev) => prev.includes(id) ? prev.filter((a) => a !== id) : [...prev, id]);
  };

  const handleSubmit = async () => {
    setSubmitting(true);
    try {
      const finalTicker = detected?.ticker ?? ticker.trim();
      const analysis = await analysisApi.createAnalysis({
        ticker: finalTicker,
        analysis_date: date,
        analysts,
        research_depth: depth,
      });
      addAnalysis(analysis);
      resetStream();
      setActiveAnalysis(analysis.id);
      navigate("/");
    } finally {
      setSubmitting(false);
    }
  };

  const steps = ["Target 目标", "Analysts 分析师", "Configuration 配置", "Confirm 确认"];

  return (
    <>
      <ContextPanel title="Steps">
        {steps.map((s, i) => (
          <button
            type="button"
            key={s}
            onClick={() => i < step && setStep(i)}
            className={cn(
              "w-full text-left px-3 py-2 rounded-md text-sm",
              i === step ? "bg-[var(--color-bg-tertiary)] text-[var(--color-text-primary)]" :
              i < step ? "text-[var(--color-accent-green)] cursor-pointer" :
              "text-[var(--color-text-muted)]",
            )}
          >
            {i + 1}. {s}
          </button>
        ))}
      </ContextPanel>

      <div className="flex-1 flex items-start justify-center p-8 overflow-y-auto">
        <div className="w-full max-w-lg space-y-6">
          <h1 className="text-xl font-bold text-[var(--color-text-primary)]">New Analysis 新建分析</h1>

          {step === 0 && (
            <div className="space-y-4">
              {/* Market Tabs */}
              <div>
                <label className="block text-sm text-[var(--color-text-secondary)] mb-2">Market 市场</label>
                <div className="flex gap-2">
                  {MARKETS.map((m) => (
                    <button
                      type="button"
                      key={m.id}
                      onClick={() => onSelectMarket(m.id)}
                      className={cn(
                        "flex-1 px-3 py-2 text-sm rounded-lg border transition-colors",
                        market === m.id
                          ? "border-[var(--color-accent-blue)] bg-[var(--color-bg-secondary)] text-[var(--color-text-primary)]"
                          : "border-[var(--color-border)] text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]",
                      )}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* Ticker input */}
              <div>
                <label className="block text-sm text-[var(--color-text-secondary)] mb-2">Ticker Symbol 股票代码</label>
                <input
                  value={ticker}
                  onChange={(e) => setTicker(e.target.value.toUpperCase())}
                  placeholder={market === "CN" ? "e.g. 600519" : market === "HK" ? "e.g. 0700" : "e.g. NVDA"}
                  className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:border-[var(--color-accent-blue)]"
                />

                {/* Detection feedback */}
                {detected && (
                  <div className="mt-1 text-xs text-[var(--color-accent-green)]">
                    ✓ 识别为：{MARKET_LABEL_MAP[detected.market]} · <span className="font-mono">{detected.ticker}</span>
                    {detected.company_name ? <> · {detected.company_name}</> : null}
                  </div>
                )}
                {detectError && (
                  <div className="mt-1 text-xs text-[var(--color-accent-red)]">⚠ {detectError}</div>
                )}

                {/* Popular tickers (per market) */}
                {popular.length > 0 && (
                  <div className="mt-3">
                    <div className="text-xs text-[var(--color-text-muted)] mb-1">Popular 热门：</div>
                    <div className="flex flex-wrap gap-2">
                      {popular.map((p) => (
                        <button
                          type="button"
                          key={p.ticker}
                          onClick={() => setTicker(p.ticker)}
                          className={cn(
                            "px-2 py-1 text-xs rounded border transition-colors",
                            ticker === p.ticker
                              ? "border-[var(--color-accent-blue)] text-[var(--color-accent-blue)]"
                              : "border-[var(--color-border)] text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]",
                          )}
                          title={p.name}
                        >
                          {p.ticker}
                          <span className="ml-1 text-[var(--color-text-muted)]">{p.name}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <div>
                <label className="block text-sm text-[var(--color-text-secondary)] mb-2">Analysis Date 分析日期</label>
                <input
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  max={new Date().toISOString().slice(0, 10)}
                  className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] focus:outline-none focus:border-[var(--color-accent-blue)] [color-scheme:dark]"
                />
              </div>

              <button
                type="button"
                onClick={() => setStep(1)}
                disabled={!ticker || !!detectError}
                className="w-full py-2 bg-[var(--color-accent-blue)] text-white rounded-lg disabled:opacity-40"
              >
                Next 下一步
              </button>
            </div>
          )}

          {step === 1 && (
            <div className="space-y-4">
              <span className="block text-sm text-[var(--color-text-secondary)]">Select Analysts 选择分析师</span>
              {ANALYSTS.map((a) => (
                <label
                  key={a.id}
                  className={cn(
                    "flex items-center gap-3 p-3 rounded-lg border cursor-pointer transition-colors",
                    analysts.includes(a.id)
                      ? "border-[var(--color-accent-blue)] bg-[var(--color-bg-secondary)]"
                      : "border-[var(--color-border)]",
                  )}
                >
                  <input
                    type="checkbox"
                    checked={analysts.includes(a.id)}
                    onChange={() => toggleAnalyst(a.id)}
                    className="accent-[var(--color-accent-blue)]"
                  />
                  <span className="text-sm text-[var(--color-text-primary)]">{a.label}</span>
                </label>
              ))}
              <div className="flex gap-3">
                <button type="button" onClick={() => setStep(0)} className="flex-1 py-2 border border-[var(--color-border)] text-[var(--color-text-secondary)] rounded-lg">Back 上一步</button>
                <button type="button" onClick={() => setStep(2)} disabled={analysts.length === 0} className="flex-1 py-2 bg-[var(--color-accent-blue)] text-white rounded-lg disabled:opacity-40">Next 下一步</button>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <span className="block text-sm text-[var(--color-text-secondary)]">Research Depth 研究深度</span>
              <div className="grid grid-cols-3 gap-3">
                {DEPTHS.map((d) => (
                  <button
                    type="button"
                    key={d.value}
                    onClick={() => setDepth(d.value)}
                    className={cn(
                      "p-3 rounded-lg border text-center transition-colors",
                      depth === d.value
                        ? "border-[var(--color-accent-blue)] bg-[var(--color-bg-secondary)]"
                        : "border-[var(--color-border)] hover:border-[var(--color-text-muted)]",
                    )}
                  >
                    <div className="text-sm font-semibold text-[var(--color-text-primary)]">{d.label}</div>
                    <div className="text-xs text-[var(--color-text-muted)]">{d.desc}</div>
                  </button>
                ))}
              </div>
              <div className="flex gap-3">
                <button type="button" onClick={() => setStep(1)} className="flex-1 py-2 border border-[var(--color-border)] text-[var(--color-text-secondary)] rounded-lg">Back 上一步</button>
                <button type="button" onClick={() => setStep(3)} className="flex-1 py-2 bg-[var(--color-accent-blue)] text-white rounded-lg">Next 下一步</button>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <div className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Market 市场</span>
                  <span className="text-[var(--color-text-primary)]">{detected ? MARKET_LABEL_MAP[detected.market] : market}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Ticker 代码</span>
                  <span className="text-[var(--color-text-primary)] font-semibold">{detected?.ticker ?? ticker}</span>
                </div>
                {detected?.company_name && (
                  <div className="flex justify-between text-sm">
                    <span className="text-[var(--color-text-muted)]">Company 公司</span>
                    <span className="text-[var(--color-text-primary)]">{detected.company_name}</span>
                  </div>
                )}
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Date 日期</span>
                  <span className="text-[var(--color-text-primary)]">{date}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Analysts 分析师</span>
                  <span className="text-[var(--color-text-primary)]">{analysts.join(", ")}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Depth 深度</span>
                  <span className="text-[var(--color-text-primary)]">{DEPTHS.find((d) => d.value === depth)?.label}</span>
                </div>
              </div>
              <div className="flex gap-3">
                <button type="button" onClick={() => setStep(2)} className="flex-1 py-2 border border-[var(--color-border)] text-[var(--color-text-secondary)] rounded-lg">Back 上一步</button>
                <button type="button" onClick={handleSubmit} disabled={submitting} className="flex-1 py-2 bg-[var(--color-accent-green)] text-white rounded-lg disabled:opacity-60">
                  {submitting ? "Starting... 启动中..." : "Start Analysis 开始分析"}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
```

- [ ] **Step 15.2: Smoke-verify build**

```bash
cd web && npm run build
```
Expected: succeeds.

- [ ] **Step 15.3: Manual smoke (dev mode)**

```bash
cd web && npm run dev   # in one terminal
# In another terminal:
TRADINGAGENTS_DEV=1 tradingagents-server
```
Open `http://localhost:5173/new`. Verify:
- Three market Tab buttons work; clicking each updates the popular list.
- Typing `600519` shows "✓ 识别为：A股·沪深 · 600519.SH" within ~300ms.
- localStorage `ta:lastMarket` updates as you switch tabs (use DevTools).

- [ ] **Step 15.4: Commit**

```bash
cd .. && git add web/src/pages/NewAnalysis.tsx
git commit -m "feat(web): add Market tab + live detection in NewAnalysis"
```

---

## Task 16: CLI — detect/confirm step in `get_ticker`

**Files:**
- Modify: `cli/utils.py`
- Test: `tests/test_cli_get_ticker.py` (new)

- [ ] **Step 16.1: Write failing test**

Create `tests/test_cli_get_ticker.py`:

```python
from unittest.mock import patch, MagicMock
import pytest


class TestNormalizeTickerSymbol:
    def test_a_share_normalized(self):
        from cli.utils import normalize_ticker_symbol
        assert normalize_ticker_symbol("600519") == "600519.SH"

    def test_hk_normalized(self):
        from cli.utils import normalize_ticker_symbol
        assert normalize_ticker_symbol("0700") == "00700.HK"

    def test_us_uppercased(self):
        from cli.utils import normalize_ticker_symbol
        assert normalize_ticker_symbol("aapl") == "AAPL"

    def test_invalid_raises(self):
        from cli.utils import normalize_ticker_symbol
        with pytest.raises(ValueError):
            normalize_ticker_symbol("500000")


class TestGetTicker:
    def test_returns_normalized_after_confirmation(self):
        from cli import utils
        mock_text = MagicMock()
        mock_text.ask.return_value = "600519"
        mock_confirm = MagicMock()
        mock_confirm.ask.return_value = True

        with patch.object(utils.questionary, "text", return_value=mock_text), \
             patch.object(utils.questionary, "confirm", return_value=mock_confirm):
            result = utils.get_ticker()
            assert result == "600519.SH"

    def test_re_prompts_on_rejection(self):
        from cli import utils

        # First input "600519", user rejects → second input "AAPL", user confirms
        text_mock = MagicMock()
        text_mock.ask.side_effect = ["600519", "AAPL"]
        confirm_mock = MagicMock()
        confirm_mock.ask.side_effect = [False, True]

        with patch.object(utils.questionary, "text", return_value=text_mock), \
             patch.object(utils.questionary, "confirm", return_value=confirm_mock):
            result = utils.get_ticker()
            assert result == "AAPL"
```

- [ ] **Step 16.2: Run test (fail)**

```bash
python -m pytest tests/test_cli_get_ticker.py -v
```
Expected: FAIL — current `normalize_ticker_symbol` only `.upper()`s; current `get_ticker` doesn't confirm.

- [ ] **Step 16.3: Update `cli/utils.py`**

Edit `cli/utils.py`. Replace the `TICKER_INPUT_EXAMPLES`, `get_ticker`, and `normalize_ticker_symbol`:

```python
TICKER_INPUT_EXAMPLES = (
    "Examples: SPY (US), 0700.HK / 700 (HK), 600519 / 600519.SH (A-share)"
)


def normalize_ticker_symbol(ticker: str) -> str:
    """Normalize ticker input: market detection + canonical form.

    Falls back to legacy upper-case behavior only for non-CN/HK markets.
    Raises ValueError for invalid CN/HK candidates (caught by get_ticker).
    """
    from tradingagents.dataflows.markets import normalize_ticker
    return normalize_ticker(ticker)


def get_ticker() -> str:
    """Prompt the user for a ticker, detect the market, and confirm before returning."""
    from tradingagents.dataflows.markets import detect_market, resolve_company_name

    while True:
        raw = questionary.text(
            f"Enter the ticker symbol to analyze ({TICKER_INPUT_EXAMPLES}):",
            validate=lambda x: len(x.strip()) > 0 or "Please enter a valid ticker symbol.",
            style=questionary.Style([("text", "fg:green"), ("highlighted", "noinherit")]),
        ).ask()

        if not raw:
            console.print("\n[red]No ticker symbol provided. Exiting...[/red]")
            exit(1)

        try:
            normalized = normalize_ticker_symbol(raw)
            market = detect_market(normalized)
        except ValueError as e:
            console.print(f"[red]Invalid ticker '{raw}': {e}. Try again.[/red]")
            continue

        try:
            name = resolve_company_name(normalized)
        except Exception:
            name = None
        name_part = f" · {name}" if name else ""

        confirmed = questionary.confirm(
            f"Detected as: {market.value} · {normalized}{name_part}. Proceed?",
            default=True,
        ).ask()
        if confirmed:
            return normalized
```

- [ ] **Step 16.4: Run tests**

```bash
python -m pytest tests/test_cli_get_ticker.py -v
```
Expected: PASS.

- [ ] **Step 16.5: Run all tests to confirm no regression**

```bash
python -m pytest tests/ -v
```
Expected: all green (legacy `tests/test_ticker_symbol_handling.py::test_normalize_ticker_symbol_preserves_exchange_suffix` will still pass because `normalize_ticker(" cnc.to ")` returns `"CNC.TO"` — falls into the US bucket, uppercase as-is).

- [ ] **Step 16.6: Commit**

```bash
git add cli/utils.py tests/test_cli_get_ticker.py
git commit -m "feat(cli): detect-and-confirm step in get_ticker for HK/A-share"
```

---

# Phase 4 — Documentation & Wrap-up

## Task 17: Update README.md

**Files:**
- Modify: `README.md`

- [ ] **Step 17.1: Add "Supported Markets" section**

Edit `README.md`. Insert this block immediately above the "### Required APIs" section:

```markdown
### Supported Markets

TradingAgents currently supports analysis on three markets:

| Market | Ticker format | Examples | Data source |
|---|---|---|---|
| US 美股 | Plain symbol | `AAPL`, `SPY`, `BRK-B` | yfinance + alpha_vantage |
| HK 港股 | `<5-digit>.HK` | `00700.HK`, `09988.HK` | akshare (primary) + yfinance |
| CN A 股 | `<6-digit>.SH/.SZ` | `600519.SH`, `000858.SZ`, `300750.SZ` | akshare |

You may input a ticker as plain digits — TradingAgents auto-detects the market:

| Input | Detected | Normalized |
|---|---|---|
| `600519` | A-share Shanghai | `600519.SH` |
| `300750` | A-share Shenzhen ChiNext | `300750.SZ` |
| `0700` / `700` / `00700` | HK | `00700.HK` |
| `AAPL` | US | `AAPL` |

China A-share/HK news, fundamentals, and price data are fetched via [akshare](https://github.com/akfamily/akshare) (no API key required). Reports default to Chinese for these markets via the `output_language` setting.

```

- [ ] **Step 17.2: Update Python Usage example**

Find the "## TradingAgents Package" → "### Python Usage" section. After the existing US example, add:

```markdown
You can also analyze HK or A-share tickers without changing any settings — the framework auto-routes to the right vendor:

```python
# A-share example
_, decision = ta.propagate("600519.SH", "2026-04-15")
print(decision)

# HK example
_, decision = ta.propagate("00700.HK", "2026-04-15")
print(decision)
```
```

- [ ] **Step 17.3: Verify the markdown renders sanely**

Open `README.md` in your editor or `mdcat README.md` if installed; check that the new tables align.

- [ ] **Step 17.4: Commit**

```bash
git add README.md
git commit -m "docs(readme): add Supported Markets section (US/HK/CN) and examples"
```

---

## Task 18: Update PROJECT_SUMMARY.md

**Files:**
- Modify: `PROJECT_SUMMARY.md`

- [ ] **Step 18.1: Update tech stack and code structure**

Edit `PROJECT_SUMMARY.md`.

In the **技术栈** section, append a line:

```markdown
- **多市场数据**: akshare (A股/港股) + yfinance (美股/港股 fallback) + alpha_vantage (美股)
```

In the **代码结构** tree, locate `dataflows/`. Replace its block with:

```
│   ├── dataflows/          # 数据流工具 (股票数据、新闻等)
│   │   ├── interface.py    # vendor 路由入口（按市场自动选 vendor 链）
│   │   ├── markets.py      # 市场识别、ticker 规范化、vendor 格式适配
│   │   ├── calendars.py    # A股/港股交易日历缓存
│   │   ├── akshare/        # akshare vendor 包（A股+港股）
│   │   ├── y_finance.py    # yfinance vendor（美股）
│   │   └── alpha_vantage*.py # Alpha Vantage vendor（美股）
```

In the **server/** block, locate `api/`. Update the routes line:

```
│   │   ├── routes/         # analyses, settings, models, markets 端点
```

- [ ] **Step 18.2: Add a "多市场支持" subsection in 核心模块**

Append after the existing **web (Web UI 前端)** section:

```markdown
### 多市场支持
- 三大市场：美股 / 港股 / A 股（沪深主板/科创板/创业板）
- ticker 智能识别：用户输入纯数字（`600519`、`0700`）或带后缀代码均可
- 数据 vendor 按市场自动路由：A 股/港股优先 akshare，美股保持 yfinance
- Agent 提示词按市场本地化（搜索词、监管语境、交易规则提示）
- A 股/港股交易日历集成，避免 `look_back_days` 计算偏差
- API: `GET /api/v1/markets/detect`、`GET /api/v1/markets/popular`
- Web NewAnalysis 步骤 1 提供市场 Tab 切换 + 实时识别提示
```

- [ ] **Step 18.3: Commit**

```bash
git add PROJECT_SUMMARY.md
git commit -m "docs(summary): document multi-market support architecture"
```

---

## Task 19: Add docs/markets.md

**Files:**
- Create: `docs/markets.md`

- [ ] **Step 19.1: Write the technical guide**

Create `docs/markets.md`:

```markdown
# 多市场支持开发指南

本文档面向二次开发者，介绍 TradingAgents 多市场架构的内部约定与扩展方式。

> 用户使用文档（如何输入 ticker、API 行为）请见 `README.md` 的 "Supported Markets" 一节。

## 1. 内部 ticker 格式

所有跨模块传递的 ticker **必须**是规范化后的格式：

| 市场 | 格式 | 示例 |
|---|---|---|
| 美股 | 字母（无后缀） | `AAPL`, `SPY`, `BRK-B`, `7203.T`（其他海外） |
| 港股 | 5 位数字 + `.HK` | `00700.HK`, `09988.HK` |
| A 股 | 6 位数字 + `.SH`/`.SZ` | `600519.SH`, `000858.SZ` |

入口规范化由 `tradingagents.dataflows.markets.normalize_ticker()` 统一完成。Web/CLI 入口在调用 `TradingAgentsGraph.propagate()` 之前必须规范化。

## 2. 市场检测规则

`detect_market(ticker)` 按以下顺序判定：

1. 已带后缀（`.HK / .SH / .SZ / .SS`）→ 直接归类
2. 6 位纯数字 → A 股；首字符必须 ∈ {0, 2, 3, 6, 9}（其他报错）
3. 1-5 位纯数字 → 港股
4. 其他（含字母）→ "US 大类"（包含真正的美股以及 `.T / .TO / .L` 等）

**"US 大类"是兜底分类**：未来若要为日股、加股专门优化，可在此基础上拆分新的 `Market.JP / Market.CA`。

## 3. Vendor 适配层

vendor 内部使用 vendor 原生的 ticker 格式（akshare 用 `600519`/`00700`，yfinance 用 `0700.HK`/`600519.SS`）。

通过 `to_vendor_symbol(ticker, vendor)` 在路由阶段转换。如果 vendor 不支持目标市场（如 alpha_vantage 不支持 HK/CN），抛 `UnsupportedMarketError`，路由层捕获后切换到下一个 vendor。

## 4. Vendor 路由

`route_to_vendor(method, *args, **kwargs)` 工作流程：

1. 从首个位置参数（ticker）推断市场
2. 通过 `get_market_vendor_chain(method, market)` 获取 vendor 优先级链：
   - `config['market_vendors'][market.value][category]`（最高优先级）
   - `config['data_vendors'][category]`（兼容旧配置）
   - 该 method 所有可用 vendor（兜底）
3. 按链顺序尝试 vendor，遇到 `AlphaVantageRateLimitError` / `AkshareEmptyDataError` / `UnsupportedMarketError` 自动 fallback
4. 全部失败 → `RuntimeError`

## 5. 添加新市场（示例：日股）

如需为日股做专门支持，按下列步骤：

1. **`markets.py`**：在 `Market` 枚举增加 `JP = "JP"`；调整 `detect_market` 让 `.T` 后缀返回 `Market.JP` 而非归入 US
2. **`markets.py` `_VENDOR_MARKETS`**：标记 yfinance 支持 JP；为新 vendor（如 J-Quants）注册
3. **`default_config.py`**：在 `market_vendors` 加 `"JP": {...}` 配置
4. **新 vendor 包**（如 `dataflows/jquants/`）：实现与 yfinance 同名的 `get_*` 函数
5. **`agents/utils/agent_utils.py`**：为 `build_instrument_context` 添加 JP 分支
6. **`agents/analysts/news_analyst.py`** 与 **`market_analyst.py`**：添加 JP 提示
7. **`server/api/routes/markets.py`**：在 `_POPULAR` 添加 JP 列表
8. **测试**：每一项配套 fixture + 单测

## 6. 关键测试约定

- **离线优先**：所有 vendor 调用必须可用 `monkeypatch.setattr("akshare.X", ...)` 注入 fixture，不依赖网络
- **fixture 路径**：`tests/fixtures/akshare/<endpoint_name>_<sample_id>.csv`
- **CI**：默认跑 `pytest -m "not online"`，需联网的用例打 `@pytest.mark.online`

## 7. 已知差异与限制

| 项目 | 美股 | 港股 | A 股 |
|---|---|---|---|
| Insider transactions | yfinance 提供 | 仅 SDI 摘要（akshare 无明细）| 不公开（返回提示）|
| 涨跌幅限制 | 无 | 无 | ±10% / ±5%(ST) / ±20%(STAR) |
| 交易日历 | yfinance 自然过滤 | akshare ^HSI 推算 | akshare `tool_trade_date_hist_sina` |
| 货币 | USD | HKD | CNY |
| 财报频率 | 季度 (10-Q) / 年度 (10-K) | 中报 + 年度 | 季报 + 半年报 + 年报 |

```

- [ ] **Step 19.2: Commit**

```bash
git add docs/markets.md
git commit -m "docs: add multi-market developer guide (docs/markets.md)"
```

---

# Final verification

- [ ] **Step F.1: Run the entire test suite**

```bash
python -m pytest tests/ -v
```
Expected: all tests pass; output contains test counts from:
- `tests/test_google_api_key.py`
- `tests/test_model_validation.py`
- `tests/test_ticker_symbol_handling.py` (updated)
- `tests/test_cli_get_ticker.py` (new)
- `tests/dataflows/test_markets.py` (new, ~50 cases)
- `tests/dataflows/test_akshare_common.py` (new)
- `tests/dataflows/test_akshare_stock.py` (new)
- `tests/dataflows/test_akshare_fundamentals.py` (new)
- `tests/dataflows/test_akshare_news.py` (new)
- `tests/dataflows/test_calendars.py` (new)
- `tests/dataflows/test_interface_routing.py` (new)
- `tests/agents/test_instrument_context.py` (new)
- `tests/agents/test_news_analyst_prompt.py` (new)
- `tests/agents/test_market_analyst_prompt.py` (new)
- `tests/server/test_markets_api.py` (new)
- `tests/server/test_analyses_normalization.py` (new)

- [ ] **Step F.2: Verify package imports cleanly**

```bash
python -c "import tradingagents; from tradingagents.dataflows.markets import detect_market, normalize_ticker; from tradingagents.dataflows.akshare import get_stock_data; print('OK')"
```
Expected: prints `OK` without import errors.

- [ ] **Step F.3: Verify Web build works**

```bash
cd web && npm run build && cd ..
```
Expected: `dist/` regenerated; no TypeScript errors.

- [ ] **Step F.4: Live smoke test — A-share end to end**

This requires network access and a valid LLM API key. **Optional but recommended**.

```bash
tradingagents
# Provide:
#   ticker: 600519
#   confirm: y
#   date: 2026-04-15
#   analysts: market only (faster)
#   depth: Quick
#   provider: deepseek (or anything you have credits for)
```

Verify in the output:
- Market detected as `CN`
- The stock data pull returns header `Currency: CNY`
- The news report contains Chinese sources
- The market analyst report mentions A-share-specific terminology (涨跌停 / T+1 / etc.)

- [ ] **Step F.5: Live smoke test — HK end to end**

```bash
tradingagents
# ticker: 0700, confirm, date, market analyst only, Quick
```

Verify:
- Market detected as `HK`
- Currency: HKD
- Report mentions HKEX / lot sizes / T+2

- [ ] **Step F.6: Live smoke test — US regression**

```bash
tradingagents
# ticker: AAPL, confirm, date, market analyst only, Quick
```

Verify behavior is unchanged from before this PR (no Chinese in report, no CSRC/SFC mentions).

- [ ] **Step F.7: Final summary commit (only if any unstaged tweaks)**

```bash
git status
```
If clean, you're done. If anything changed during smoke tests (e.g. cache files in `.tradingagents/`), they should NOT be committed (already in `.gitignore` or added to it).

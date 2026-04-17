"""akshare-backed fundamentals for HK & A-share markets."""
from __future__ import annotations

import logging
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

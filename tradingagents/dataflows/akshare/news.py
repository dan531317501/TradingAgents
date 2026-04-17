"""akshare-backed news for HK & A-share markets (Chinese sources)."""
from __future__ import annotations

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
    """Per-ticker news via akshare's eastmoney endpoint.

    Verified: ak.stock_news_em accepts both A-share 6-digit codes (e.g. 600519)
    and HK 5-digit codes (e.g. 00700) and returns Chinese news tagged with the
    ticker. There is no separate stock_hk_news_em in akshare 1.18.55.
    """
    market = detect_market(ticker)
    if market not in (Market.CN, Market.HK):
        raise AkshareEmptyDataError(f"akshare doesn't serve market {market}")

    ak_symbol = to_vendor_symbol(ticker, "akshare")

    try:
        df = akshare_retry(lambda: ak.stock_news_em(symbol=ak_symbol))
    except AkshareEmptyDataError:
        return f"No news found for {ticker}"

    # Eastmoney columns: 关键词 / 新闻标题 / 新闻内容 / 发布时间 / 文章来源 / 新闻链接
    title_col = "新闻标题" if "新闻标题" in df.columns else None
    content_col = "新闻内容" if "新闻内容" in df.columns else None
    time_col = "发布时间" if "发布时间" in df.columns else None
    source_col = "文章来源" if "文章来源" in df.columns else None
    url_col = "新闻链接" if "新闻链接" in df.columns else None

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
        if content_col:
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
    """Global macro headlines via Caixin Express (财新)."""
    try:
        df = akshare_retry(lambda: ak.stock_news_main_cx())
    except AkshareEmptyDataError:
        return f"No global news found for {curr_date}"

    # Caixin Express columns: tag / summary / interval_time / pub_time / url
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

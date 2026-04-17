from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from tradingagents.dataflows.markets import (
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
async def popular(market: str = Query(..., pattern=r"^(US|HK|CN)$")):
    items = _POPULAR.get(market, [])
    return [PopularItem(ticker=t, name=n) for t, n in items]

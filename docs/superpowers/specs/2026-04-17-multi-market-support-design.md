# 多市场支持设计文档（A 股 + 港股）

> **状态**：Spec — 待用户 review
> **创建日期**：2026-04-17
> **作者**：Brainstorming session

## 1. 背景与目标

### 1.1 现状

TradingAgents 目前以美股分析为主：

- `tradingagents/dataflows/interface.py` 已有 vendor routing 机制（`route_to_vendor` + `VENDOR_METHODS`），但仅支持 `yfinance` / `alpha_vantage` 两个 vendor。
- `tradingagents/agents/utils/agent_utils.build_instrument_context` 已预留 `.HK / .TO / .L / .T` 等交易所后缀的传递，但 Agent 提示词与数据源仍以美股为中心。
- CLI 提示样例 `TICKER_INPUT_EXAMPLES = "Examples: SPY, CNC.TO, 7203.T, 0700.HK"` 暗示了多市场意图，但实际：
  - 港股 `0700.HK` 价格 OK，但 yfinance 的 `info`/财务字段大量缺失，`get_news` 几乎无中文新闻。
  - A 股 `600519.SS` 仅 OHLCV 可用，财报字段不全、新闻完全空白。
- Web 前端 `web/src/pages/NewAnalysis.tsx` 的 `POPULAR_TICKERS` 全为美股；`AnalysisCreate` schema 未做市场区分。
- `cli/utils.normalize_ticker_symbol` 仅做大写化，无规范化与市场识别。
- `dataflows/y_finance.get_stock_stats_indicators_window` 用 `relativedelta(days=look_back_days)` 倒推日历日，未考虑各市场节假日差异。
- 输出语言 `output_language` 已默认中文，但 Agent system prompt 中的搜索词、监管语境等仍是美股语境（如 "Federal Reserve"、"inflation"）。

### 1.2 目标

让 TradingAgents **同时支持** 美股、港股、A 股（沪深）三个市场的端到端分析（数据获取 → Agent 分析 → 报告输出），具体包括：

1. **数据层**：新增 `akshare` 作为数据 vendor，覆盖 A 股 + 港股的行情、财报、中文新闻；不破坏现有 yfinance/alpha_vantage 路由。
2. **市场识别**：用户输入纯代码（如 `600519`、`0700`、`AAPL`），系统自动识别市场并规范化为内部统一 ticker 格式；vendor 适配层负责对外格式转换。
3. **Agent 本地化**：英文骨架 + 中文市场术语/搜索词，由扩展后的 `instrument_context` 注入市场信息驱动 Agent 行为。
4. **UI**：Web NewAnalysis 第一步增加"市场"Tab 切换器，CLI `get_ticker()` 增加识别确认步骤。
5. **配套**：交易日历修复 `look_back_days` 计算偏差；ticker → 公司中文名缓存；fixture 离线单测；README & PROJECT_SUMMARY 同步更新。

### 1.3 非目标（YAGNI）

- 不做币种汇率换算（仅在 `instrument_context` 文字标注 currency）。
- 不接入除 akshare 外的 A 股/港股数据源（如 Tushare、Baostock）；架构上保留扩展位但本期不实现。
- 不引入第三方交易日历库（如 `pandas_market_calendars`）；用 akshare 拉一次缓存即可。
- 不改 Researcher / Trader / Risk 等下游 Agent 的 prompt 主体（市场信息通过 state 透传，Analyst 报告中已含市场上下文）。

## 2. 整体架构

### 2.1 数据流

```
用户输入 ticker（任意格式）
        ↓
markets.normalize_ticker(raw_ticker)         # 统一为内部 ticker（如 600519.SH）
        ↓
markets.detect_market(ticker)                # 识别 Market.CN / HK / US
        ↓
TradingAgentsGraph(ticker=ticker, ...)
        ↓
build_instrument_context(ticker)             # 注入市场+货币+监管+公司中文名
        ↓
分析师 Agent 调用 @tool                       # 工具签名不变
        ↓
route_to_vendor(method, ticker, ...)         # 内部解析 market，选 vendor 链
        ↓
按 market 选择 vendor 链：
  CN → ["akshare"]
  HK → ["akshare", "yfinance"]
  US → 维持 data_vendors 旧逻辑
        ↓
vendor 适配层把 ticker 转为该 vendor 的原生格式
（如 akshare A 股需要 "600519"，港股需要 "00700"，
 yfinance 港股需要 "0700.HK"，A 股需要 "600519.SS"）
        ↓
返回数据（中文/英文，按 vendor 实际返回）
```

### 2.2 模块划分

```
tradingagents/dataflows/
├── interface.py            # 改造：route 入口接 market 维度
├── markets.py              # 【新】市场识别、ticker 规范化、vendor 格式适配
├── calendars.py            # 【新】A股/港股交易日历（akshare 拉取 + 文件缓存）
├── akshare/                # 【新】akshare vendor 包
│   ├── __init__.py         # 导出与 yfinance 同名的 get_* 接口
│   ├── common.py           # ticker 适配、akshare_retry、空数据处理
│   ├── stock.py            # OHLCV (A股 + 港股)
│   ├── indicator.py        # 复用 stockstats，仅取数
│   ├── fundamentals.py     # 财报 (A股: stock_*_sheet_by_report_em; 港股: stock_financial_hk_report_em)
│   └── news.py             # 中文新闻（个股 + 全球宏观）
├── y_finance.py            # 不动
├── alpha_vantage*.py       # 不动
├── stockstats_utils.py     # 改造：load_ohlcv 支持按 vendor 分流
└── config.py / default_config.py  # 增加 market_vendors 配置

tradingagents/agents/
├── utils/agent_utils.py    # 改造：build_instrument_context 按市场注入信息
├── analysts/
│   ├── news_analyst.py     # 改造：按市场注入搜索关键词与监管语境
│   ├── market_analyst.py   # 改造：追加 A股/港股交易规则提示
│   ├── fundamentals_analyst.py  # 不动（提示词主体），instrument_context 已注入市场信息
│   └── social_media_analyst.py  # 不动

server/api/
├── routes/markets.py       # 【新】GET /markets/detect, /markets/popular
├── routes/__init__.py      # 注册新路由
└── schemas.py              # AnalysisCreate.ticker 加 normalize 验证

web/src/
├── pages/NewAnalysis.tsx   # 改造：增加市场 Tab + 实时识别提示 + 按市场热门股
├── api/markets.ts          # 【新】detect / popular 客户端
└── stores/analysisStore.ts # 增加 detectedMarket 字段（可选，UI 透传）

cli/
└── utils.py                # 改造：get_ticker 增加识别确认步骤

tests/
├── dataflows/
│   ├── test_markets.py
│   ├── test_calendars.py
│   └── test_akshare_offline.py
├── agents/
│   └── test_instrument_context.py
├── server/
│   └── test_markets_api.py
└── fixtures/akshare/
    ├── stock_zh_a_hist_600519.json
    ├── stock_hk_hist_00700.json
    ├── stock_news_em_600519.json
    └── ...
```

## 3. 详细设计

### 3.1 市场识别与 Ticker 规范化（`dataflows/markets.py`）

**`Market` 枚举**：

```python
from enum import Enum

class Market(str, Enum):
    US = "US"
    HK = "HK"
    CN = "CN"
```

**内部统一 ticker 格式（决策已锁）**：

| 市场 | 内部格式 | 示例 |
|---|---|---|
| 美股 | 字母（无后缀） | `AAPL`, `SPY`, `BRK-B` |
| 港股 | 5 位补零 + `.HK` | `00700.HK`, `09988.HK` |
| A 股·上交所 | 6 位 + `.SH` | `600519.SH`, `688981.SH` |
| A 股·深交所 | 6 位 + `.SZ` | `000858.SZ`, `300750.SZ` |

**智能识别规则**（`detect_market(raw: str) -> Market` + `normalize_ticker(raw: str) -> str`）：

| 输入 | 识别 | 规范化 | 规则 |
|---|---|---|---|
| `600519` | CN | `600519.SH` | 6 位数字，首字符 `6` |
| `688981` | CN | `688981.SH` | 6 位数字，前缀 `688/689` 科创板 |
| `000858` | CN | `000858.SZ` | 6 位数字，首字符 `0` |
| `300750` | CN | `300750.SZ` | 6 位数字，首字符 `3` |
| `200xxx` | CN | `200xxx.SZ` | 深 B 股 |
| `900xxx` | CN | `900xxx.SH` | 沪 B 股 |
| `00700` / `0700` / `700` | HK | `00700.HK` | 1-5 位纯数字（非 6 位）→ 补零到 5 位 |
| `AAPL` / `SPY` / `BRK-B` | US | `AAPL` | 含字母且不带 `.HK/.SH/.SZ/.SS` 后缀 |
| `7203.T` / `CNC.TO` / `BARC.L` | US | 大写化原样返回 | 含字母+其他交易所后缀（`.T/.TO/.L/.PA` 等）→ 视为 US 大类（继续走 yfinance）|
| `600519.SH` / `00700.HK` | 已带后缀 | 大写化即返回 | 已规范 |
| `600519.SS` (yfinance 风格) | CN | `600519.SH` | 兼容并归一 |
| 6 位但首字符不在 `[0,2,3,6,9]` 或前缀不在合法集合 | 抛 `ValueError` | — | 例如 `500000` 非沪深主板 |
| 空串 / 全空白 | 抛 `ValueError` | — | — |

**边界说明**：`detect_market` 的"US"实际是"非 CN/HK"大类，包含真正的美股以及其他海外市场（日股 `.T`、加股 `.TO`、英股 `.L` 等）。这些市场继续用现有 yfinance 路径，不在本期专门优化（兼容现有 `tests/test_ticker_symbol_handling.py`）。

**vendor 适配（`to_vendor_symbol(ticker: str, vendor: str) -> str`）**：

签名仅接收 `(ticker, vendor)` 两参数 —— `market` 由函数内部 `detect_market(ticker)` 推断，避免调用方重复传参。

| 内部 ticker | vendor=akshare | vendor=yfinance | vendor=alpha_vantage |
|---|---|---|---|
| `AAPL` | 抛 `UnsupportedMarketError` | `AAPL` | `AAPL` |
| `00700.HK` | `00700` | `0700.HK`（去前导零保持 4 位） | 抛 `UnsupportedMarketError` |
| `600519.SH` | `600519` | `600519.SS` | 抛 `UnsupportedMarketError` |
| `000858.SZ` | `000858` | `000858.SZ` | 抛 `UnsupportedMarketError` |
| `7203.T` | 抛 `UnsupportedMarketError` | `7203.T` | 抛 `UnsupportedMarketError` |

抛出的 `UnsupportedMarketError` 在 `route_to_vendor` 中被捕获 → fallback 到下一个 vendor。

**资源解析（`resolve_company_name(ticker: str) -> Optional[str]`）**：

- 命中本地缓存（SQLite `company_name_cache(ticker, name, market, updated_at)`，TTL 7 天）→ 直接返回
- 未命中 → 按市场调 akshare 实时列表接口：
  - CN：`stock_info_a_code_name()` 或 `stock_zh_a_spot_em()`
  - HK：`stock_hk_spot_em()` 或 `stock_hk_security_profile_em(symbol)`
  - US：`stock_us_spot_em()`（可选，US 市场命中 `info.longName` 的 yfinance fallback 已够用）
- 失败时返回 `None`，调用方降级（不阻塞主流程）

### 3.2 数据 vendor 分层与路由

#### 3.2.1 `default_config.py` 配置变更

```python
DEFAULT_CONFIG = {
    # ... 现有配置不动 ...

    "data_vendors": {
        # 旧的全市场默认（向下兼容；当 market_vendors 该市场无配置时使用）
        "core_stock_apis": "yfinance",
        "technical_indicators": "yfinance",
        "fundamental_data": "yfinance",
        "news_data": "yfinance",
    },

    # 【新】按市场覆盖 vendor 链；空 dict 走旧 data_vendors
    "market_vendors": {
        "CN": {
            "core_stock_apis": "akshare",
            "technical_indicators": "akshare",
            "fundamental_data": "akshare",
            "news_data": "akshare",
        },
        "HK": {
            "core_stock_apis": "akshare,yfinance",      # akshare 优先, yfinance fallback
            "technical_indicators": "akshare,yfinance",
            "fundamental_data": "akshare,yfinance",
            "news_data": "akshare",                     # 港股新闻 yfinance 几无可用，仅 akshare
        },
        "US": {},  # 空 = 走 data_vendors 默认
    },
}
```

#### 3.2.2 `interface.py` 改造

```python
def get_market_vendor_chain(method: str, market: Market) -> list[str]:
    """优先级: 市场覆盖 > 全局 data_vendors > 该 method 所有可用 vendor"""
    config = get_config()
    category = get_category_for_method(method)

    # 1. 用户/配置的市场级覆盖
    market_cfg = config.get("market_vendors", {}).get(market.value, {})
    if category in market_cfg:
        return [v.strip() for v in market_cfg[category].split(",") if v.strip()]

    # 2. 全局 data_vendors（兼容旧配置）
    legacy = config.get("data_vendors", {}).get(category)
    if legacy:
        return [v.strip() for v in legacy.split(",") if v.strip()]

    # 3. 该 method 的所有 vendor
    return list(VENDOR_METHODS[method].keys())


def route_to_vendor(method: str, *args, **kwargs):
    """改造：从首个位置参数推断 ticker 与 market，按市场选 vendor 链。"""
    # ticker 总是首个位置参数（约定，已在所有 @tool 中保持）
    ticker = args[0] if args else None
    market = detect_market(ticker) if ticker else Market.US  # global_news 等无 ticker 场景默认 US

    vendor_chain = get_market_vendor_chain(method, market)

    # 构造 fallback 链：优先 vendor + 该 method 其他可用 vendor
    all_available = list(VENDOR_METHODS[method].keys())
    fallback_chain = vendor_chain + [v for v in all_available if v not in vendor_chain]

    for vendor in fallback_chain:
        if vendor not in VENDOR_METHODS[method]:
            continue
        impl = VENDOR_METHODS[method][vendor]
        impl_func = impl[0] if isinstance(impl, list) else impl
        # 为该 vendor 适配 ticker 格式
        adapted_args = _adapt_args_for_vendor(method, vendor, args)
        try:
            return impl_func(*adapted_args, **kwargs)
        except (AlphaVantageRateLimitError, AkshareEmptyDataError):
            continue
        except UnsupportedMarketError:
            continue  # 该 vendor 不支持此市场，下一个

    raise RuntimeError(f"No available vendor for '{method}' on market {market.value}")


def _adapt_args_for_vendor(method: str, vendor: str, args: tuple) -> tuple:
    """把首个位置参数（ticker）转换为 vendor 原生格式。其他参数透传。"""
    if not args:
        return args
    ticker = args[0]
    if not isinstance(ticker, str):
        return args
    try:
        adapted_ticker = to_vendor_symbol(ticker, vendor)
    except UnsupportedMarketError:
        raise
    return (adapted_ticker,) + args[1:]
```

#### 3.2.3 akshare 接口映射表（最终版）

| 我方方法 | A 股接口 | 港股接口 |
|---|---|---|
| `get_stock_data(symbol, start, end)` | `ak.stock_zh_a_hist(symbol, period="daily", start_date, end_date, adjust="qfq")` | `ak.stock_hk_hist(symbol, period="daily", start_date, end_date, adjust="qfq")` |
| `get_indicators(symbol, indicator, curr_date, look_back_days)` | 复用 `stockstats`，OHLCV 由 `stock_zh_a_hist` 取 | 同左，OHLCV 由 `stock_hk_hist` 取 |
| `get_fundamentals(ticker, curr_date)` | `ak.stock_individual_info_em(symbol)` (PE/PB already included) | `ak.stock_hk_security_profile_em(symbol)` |
| `get_balance_sheet(ticker, freq, curr_date)` | `ak.stock_balance_sheet_by_report_em(symbol)` | `ak.stock_financial_hk_report_em(stock=symbol, symbol="资产负债表", indicator=freq_zh)` |
| `get_cashflow(ticker, freq, curr_date)` | `ak.stock_cash_flow_sheet_by_report_em(symbol)` | `ak.stock_financial_hk_report_em(stock=symbol, symbol="现金流量表", indicator=freq_zh)` |
| `get_income_statement(ticker, freq, curr_date)` | `ak.stock_profit_sheet_by_report_em(symbol)` | `ak.stock_financial_hk_report_em(stock=symbol, symbol="利润表", indicator=freq_zh)` |
| `get_news(ticker, start, end)` | `ak.stock_news_em(symbol)` 后按日期过滤 | `ak.stock_news_em(symbol)` 后按日期过滤（港股 5 位代码，与 A 股同一接口） |
| `get_global_news(curr_date, look_back_days, limit)` | `ak.stock_news_main_cx()` | 同左 |
| `get_insider_transactions(ticker)` | 返回提示文案"中国 A 股不公开个股内部交易；可参考十大流通股东变动" | 港股同（提示），返回固定字符串 |

`freq_zh` 映射：`"quarterly" → "报告期"`、`"annual" → "年度"`。

#### 3.2.4 错误处理

```python
class AkshareEmptyDataError(Exception):
    """akshare 调用返回空 DataFrame；触发 fallback。"""

class UnsupportedMarketError(Exception):
    """vendor 不支持目标市场；触发 fallback。"""

def akshare_retry(func, max_retries=3, base_delay=2.0):
    """与 yf_retry 同模式，针对 akshare 的网络异常做指数退避。"""
    for attempt in range(max_retries + 1):
        try:
            result = func()
            if isinstance(result, pd.DataFrame) and result.empty:
                raise AkshareEmptyDataError("akshare returned empty data")
            return result
        except (requests.RequestException, AkshareEmptyDataError) as e:
            if attempt < max_retries:
                time.sleep(base_delay * (2 ** attempt))
            else:
                raise
```

### 3.3 Agent 提示词本地化

#### 3.3.1 `agent_utils.build_instrument_context`

```python
def build_instrument_context(ticker: str) -> str:
    """根据市场返回包含市场+货币+监管+公司名的英文上下文（关键术语保留中文）。"""
    from tradingagents.dataflows.markets import detect_market, resolve_company_name, Market

    market = detect_market(ticker)
    company_name = resolve_company_name(ticker) or ""
    name_clause = f" Company name: {company_name}." if company_name else ""

    if market == Market.CN:
        return (
            f"The instrument is `{ticker}`, listed on China A-share market "
            f"(Shanghai/Shenzhen Stock Exchange).{name_clause} "
            f"Currency: CNY. Regulator: CSRC (中国证监会). "
            f"News and disclosures are primarily in Chinese; "
            f"prefer Chinese keywords when searching news (e.g. 央行/证监会/A股/北向资金). "
            f"Daily price limits apply (±10% main board, ±5% ST, ±20% STAR/创业板). "
            f"Use this exact ticker `{ticker}` in every tool call, "
            f"report, and recommendation."
        )
    elif market == Market.HK:
        return (
            f"The instrument is `{ticker}`, listed on Hong Kong Stock Exchange (HKEX)."
            f"{name_clause} Currency: HKD. Regulator: SFC (香港证监会). "
            f"Earnings reports follow HK standards (interim & annual). "
            f"News blends English and Chinese; use both English and 中文 keywords. "
            f"Use this exact ticker `{ticker}` in every tool call."
        )
    else:  # US / others
        return (
            f"The instrument to analyze is `{ticker}`.{name_clause} "
            f"Use this exact ticker in every tool call, report, and recommendation, "
            f"preserving any exchange suffix (e.g. `.TO`, `.L`, `.HK`, `.T`)."
        )
```

#### 3.3.2 News Analyst 提示词

在 `news_analyst.py` 中根据 `state["company_of_interest"]` 推断市场，向 `system_message` 末尾追加搜索词建议（仍保持英文骨架）：

```python
from tradingagents.dataflows.markets import detect_market, Market

market = detect_market(state["company_of_interest"])
market_search_hint = {
    Market.US: (
        " Search keywords: 'Federal Reserve', 'inflation', 'earnings',"
        " the company's English name."
    ),
    Market.CN: (
        " 搜索关键词建议: 央行、证监会、外资流入、北向资金、行业政策、"
        " 公司中文名（如有）。Pay attention to A-share specific events:"
        " 涨跌停、停牌、分红送转、ST 风险预警."
    ),
    Market.HK: (
        " 搜索关键词建议: 香港金管局、南向资金、恒生指数成分股变动、"
        " 公司中英文名。Pay attention to HK-specific events:"
        " 配股、回购、股权激励、stock connect 资金流向."
    ),
}[market]

system_message = base_system_message + market_search_hint + get_language_instruction()
```

#### 3.3.3 Market Analyst 提示词

技术指标体系（RSI/MACD/Bollinger 等）跨市场通用，**不改指标列表**。仅追加交易规则提示：

```python
market_trading_hint = {
    Market.US: "",
    Market.CN: (
        " Note: A-share has daily price limits (±10% / ±5% ST / ±20% STAR/创业板),"
        " 100 shares per lot. T+1 settlement. Mention these constraints if relevant."
    ),
    Market.HK: (
        " Note: HK has variable lot sizes (board lot per stock). T+2 settlement."
        " No daily price limit but trading halts apply. Mention if relevant."
    ),
}[market]
```

#### 3.3.4 不改的 Agent

- `fundamentals_analyst`：通过 `instrument_context` 已传市场+货币+监管，财报数据语言由 vendor 决定（akshare 返中文字段名），LLM 自然处理。
- `social_media_analyst`：与 news 共享 `get_news` 工具，vendor 已按市场返回中文社媒/新闻。
- `bull/bear researcher`、`trader`、`risk_manager`、`portfolio_manager`：消费 Analyst 报告，市场上下文已嵌入；不改 prompt。

### 3.4 交易日历（`dataflows/calendars.py`）

```python
from datetime import date, datetime
from pathlib import Path
import pandas as pd
from tradingagents.dataflows.config import get_config
from tradingagents.dataflows.markets import Market

_CACHE_TTL_HOURS = 24

def _cache_path(market: Market) -> Path:
    cache_dir = Path(get_config()["data_cache_dir"])
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{market.value.lower()}_trade_dates.csv"

def _is_cache_fresh(path: Path) -> bool:
    if not path.exists():
        return False
    age_hours = (datetime.now().timestamp() - path.stat().st_mtime) / 3600
    return age_hours < _CACHE_TTL_HOURS

def _load_trade_dates(market: Market) -> list[date]:
    """加载交易日列表（缓存命中时直接读，否则刷新）。"""
    path = _cache_path(market)
    if not _is_cache_fresh(path):
        _refresh_trade_dates(market, path)
    df = pd.read_csv(path, parse_dates=["trade_date"])
    return [d.date() for d in df["trade_date"]]

def _refresh_trade_dates(market: Market, path: Path) -> None:
    """从 akshare 拉取交易日列表并写入缓存。

    A 股：直接调 ak.tool_trade_date_hist_sina()
    港股：akshare 无独立港股交易日历接口；`stock_hk_index_daily_em` 在 akshare 1.18.x
          仅接受 `symbol`、无日期范围参数。改用腾讯（00700）日线 `stock_hk_hist` 的
          日期列作为交易日代理（高流动性蓝筹，正常交易日均有成交）。
    """
    import akshare as ak
    if market == Market.CN:
        df = ak.tool_trade_date_hist_sina()
        df.rename(columns={df.columns[0]: "trade_date"}, inplace=True)
    elif market == Market.HK:
        end = pd.Timestamp.today().strftime("%Y%m%d")
        start = (pd.Timestamp.today() - pd.DateOffset(years=5)).strftime("%Y%m%d")
        ohlcv = ak.stock_hk_hist(
            symbol="00700", period="daily",
            start_date=start, end_date=end, adjust="",
        )
        date_col = "日期" if "日期" in ohlcv.columns else ohlcv.columns[0]
        df = pd.DataFrame({
            "trade_date": pd.to_datetime(ohlcv[date_col]).dt.date.drop_duplicates(),
        })
    else:
        raise ValueError(f"calendar not supported for market {market}")
    df.to_csv(path, index=False)

def previous_trading_days(market: Market, end_date: str, n: int) -> list[str]:
    """返回截至 end_date（含）的最近 n 个交易日（按 yyyy-mm-dd 字符串），降序。

    美股不接入（继续走 yfinance 自然过滤）。
    """
    if market == Market.US:
        # 沿用旧逻辑：调用方自行用 relativedelta(days=n) 推算
        raise NotImplementedError("US market uses yfinance native date filtering")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()
    trade_dates = sorted(d for d in _load_trade_dates(market) if d <= end_dt)
    selected = trade_dates[-n:] if len(trade_dates) >= n else trade_dates
    return [d.strftime("%Y-%m-%d") for d in reversed(selected)]
```

`get_stock_stats_indicators_window`（在 akshare vendor 中重新实现一份）使用 `previous_trading_days` 拿到精确交易日序列：

```python
def get_stock_stats_indicators_window_akshare(symbol, indicator, curr_date, look_back_days):
    market = detect_market(symbol)
    trade_days = previous_trading_days(market, curr_date, look_back_days)
    indicator_data = _get_stock_stats_bulk_akshare(symbol, indicator, curr_date)
    # 按 trade_days 而非日历日逐日生成报告
    ...
```

### 3.5 缓存

- **OHLCV 缓存**：复用 `data_cache_dir`，文件名加 vendor 前缀避免与 yfinance 缓存串：`{ticker}-akshare-{start}-{end}.csv`。读路径在 `akshare/common.py` 中。
- **公司名缓存**：SQLite 表 `company_name_cache`：

```sql
CREATE TABLE IF NOT EXISTS company_name_cache (
    ticker TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    market TEXT NOT NULL,
    updated_at TIMESTAMP NOT NULL
);
```

放在 `server/db/models.py` 中（与现有 SQLAlchemy 模型同位置）。CLI 模式下若没有 server，降级为内存 dict（仅当次会话有效）。

通过 `markets.resolve_company_name(ticker)` 提供统一入口；内部按 `is_server_available()` 分流（已有 `server.db.database` 全局可用性可探测，否则直接 try/except `ImportError`）。

- **交易日历缓存**：见 §3.4，CSV 文件，TTL 24 小时。

### 3.6 Web/CLI UI

#### 3.6.1 Web NewAnalysis 改造

```tsx
// 新增市场 Tab + 实时识别 + 按市场热门股
const MARKETS = [
  { id: "US", label: "US 美股" },
  { id: "HK", label: "HK 港股" },
  { id: "CN", label: "CN A股" },
];

const POPULAR_TICKERS: Record<string, string[]> = {
  US: ["SPY", "NVDA", "AAPL", "TSLA", "MSFT", "GOOGL", "AMZN", "META"],
  HK: ["00700", "09988", "03690", "01810", "02318", "00388", "01024"],
  CN: ["600519", "000858", "300750", "601318", "000333", "002594", "688981"],
};

const [market, setMarket] = useState<string>(
  localStorage.getItem("ta:lastMarket") ?? "US"
);
const [detected, setDetected] = useState<{market: string, ticker: string, name: string} | null>(null);

// 用户输入 ticker 后 debounce 调 /api/v1/markets/detect
useEffect(() => {
  if (!ticker) { setDetected(null); return; }
  const t = setTimeout(async () => {
    try {
      const res = await api.detectMarket(ticker);
      setDetected(res);
    } catch {
      setDetected(null);
    }
  }, 300);
  return () => clearTimeout(t);
}, [ticker]);

const handleSubmit = async () => {
  // 提交时用规范化后的 ticker
  const finalTicker = detected?.ticker ?? ticker;
  localStorage.setItem("ta:lastMarket", market);
  await api.createAnalysis({ ticker: finalTicker, ... });
};
```

UI 布局（替代当前 Step 0）：

```
┌────────────────────────────────────────┐
│ Market 市场                            │
│ [ US 美股* ]  [ HK 港股 ]  [ CN A股 ] │  *表示当前选中
├────────────────────────────────────────┤
│ Ticker Symbol 股票代码                 │
│ ┌────────────────────────────────────┐│
│ │ 600519                             ││
│ └────────────────────────────────────┘│
│ ✓ 识别为：A股·上交所 · 贵州茅台         │ ← 实时识别
│                                        │
│ Popular 热门：                         │
│ [600519 茅台] [000858 五粮液] [300750]│ ← 跟随 Tab
│                                        │
│ Analysis Date 分析日期 [2026-04-17]   │
└────────────────────────────────────────┘
```

#### 3.6.2 Backend API（`server/api/routes/markets.py`）

```python
from fastapi import APIRouter, Query
from pydantic import BaseModel
from tradingagents.dataflows.markets import detect_market, normalize_ticker, resolve_company_name

router = APIRouter(prefix="/api/v1/markets", tags=["markets"])

class DetectResponse(BaseModel):
    market: str
    ticker: str
    company_name: str | None

class PopularItem(BaseModel):
    ticker: str
    name: str

POPULAR = {
    "US": [("SPY", "S&P 500 ETF"), ("NVDA", "NVIDIA"), ...],
    "HK": [("00700.HK", "腾讯控股"), ...],
    "CN": [("600519.SH", "贵州茅台"), ...],
}

@router.get("/detect", response_model=DetectResponse)
async def detect(ticker: str = Query(..., min_length=1)):
    normalized = normalize_ticker(ticker)
    market = detect_market(normalized)
    name = resolve_company_name(normalized)
    return DetectResponse(market=market.value, ticker=normalized, company_name=name)

@router.get("/popular", response_model=list[PopularItem])
async def popular(market: str = Query(..., regex="^(US|HK|CN)$")):
    return [PopularItem(ticker=t, name=n) for t, n in POPULAR[market]]
```

`AnalysisCreate` schema 改造：在 `field_validator` 中调 `normalize_ticker` 兜底，确保后端最终拿到的总是规范化格式。

#### 3.6.3 CLI 改造

`cli/utils.get_ticker()`：

```python
def get_ticker() -> str:
    raw = questionary.text(
        f"Enter the ticker symbol to analyze ({TICKER_INPUT_EXAMPLES}):",
        validate=lambda x: len(x.strip()) > 0 or "Please enter a valid ticker symbol.",
        ...
    ).ask()
    if not raw:
        ...exit
    try:
        normalized = normalize_ticker(raw)
        market = detect_market(normalized)
        name = resolve_company_name(normalized) or "(name unavailable)"
    except ValueError as e:
        console.print(f"[red]Invalid ticker: {e}[/red]")
        return get_ticker()  # 重试
    confirmed = questionary.confirm(
        f"Detected as: {market.value} · {normalized} · {name}. Proceed?"
    ).ask()
    if not confirmed:
        return get_ticker()
    return normalized
```

示例字符串更新：

```python
TICKER_INPUT_EXAMPLES = (
    "Examples: SPY (US), 0700.HK / 700 (HK), 600519 / 600519.SH (A-share)"
)
```

### 3.7 测试

#### 3.7.1 测试目录结构

```
tests/
├── conftest.py                       # 共享 fixture：临时 cache_dir
├── dataflows/
│   ├── test_markets.py               # 纯逻辑：识别 + 规范化 + vendor 适配
│   ├── test_calendars.py             # 交易日历，akshare mock
│   ├── test_akshare_stock.py         # OHLCV，akshare mock
│   ├── test_akshare_fundamentals.py  # 财报，akshare mock
│   ├── test_akshare_news.py          # 新闻，akshare mock
│   └── test_interface_routing.py     # route_to_vendor 按市场分流
├── agents/
│   └── test_instrument_context.py    # 三市场 ticker 生成的 context
├── server/
│   └── test_markets_api.py           # /detect, /popular FastAPI TestClient
└── fixtures/akshare/
    ├── stock_zh_a_hist_600519.csv
    ├── stock_hk_hist_00700.csv
    ├── stock_balance_sheet_600519.csv
    ├── stock_news_em_600519.json
    ├── stock_hk_news_em_00700.json
    ├── stock_news_main_cx.json
    └── tool_trade_date_hist_sina.csv
```

#### 3.7.2 测试覆盖原则

按用户规则"按函数实际语义场景编写"：

- `test_markets.py` 必须覆盖每个识别规则的边界（含错误输入），并验证不同 vendor 的 ticker 适配输出。
- `test_akshare_*.py` 用 `monkeypatch.setattr("akshare.stock_zh_a_hist", lambda **kw: pd.read_csv(fixture_path))` 注入 fixture，验证：
  1. 正常返回的格式化输出包含正确的 header 与货币单位（CNY/HKD）。
  2. 空 DataFrame 时抛 `AkshareEmptyDataError`（触发 fallback）。
  3. ticker 适配在 vendor 内部调用前已转换为原生格式（断言传给 mock 的参数）。
- `test_interface_routing.py`：对每个 market × method 组合验证调用了正确的 vendor，且 fallback 链按预期顺序执行。
- `test_instrument_context.py`：A 股 context 必须包含 `CSRC`/`CNY`/`涨跌停`，港股 context 必须包含 `HKEX`/`HKD`/`SFC`，美股 context 必须不包含 A/HK 特定术语。
- `test_markets_api.py`：覆盖正常输入、空输入、非法 market 参数等。

`pytest.ini` 加 marker：

```ini
[pytest]
markers =
    online: tests that need network access (skipped by default)
addopts = -m "not online"
```

CI 默认只跑离线测试。

## 4. 配置与依赖变更

### 4.1 `pyproject.toml`

```toml
dependencies = [
    # ... 现有依赖 ...
    "akshare>=1.17.0",  # A股+港股+美股全市场数据（无 token）
]
```

`akshare` 间接依赖 `lxml`、`requests`、`aiohttp`、`mini-racer`（可选，用于 JS 解析）。`mini-racer` 在某些平台（如 macOS arm64）安装可能失败，需在 `pyproject` 加：

```toml
# 暂不强制 mini-racer，akshare 大部分接口不需要它
# 用户首次调用 JS 解析接口时才会提示
```

### 4.2 环境变量 / API Key

**无新 key**。akshare 全部免费、无需 token。`Settings` 页 `API_KEY_NAMES` 不变。

### 4.3 `default_config.py` 完整新增内容

详见 §3.2.1。`market_vendors` 配置可被 `Settings` 表里 user override 覆盖（沿用现有 settings 加载机制）。

## 5. 文档更新

### 5.1 `README.md`

在 "Required APIs" 上方新增 "Supported Markets" 小节：

```markdown
### Supported Markets

TradingAgents currently supports analysis on:

| Market | Ticker format | Examples | Data source |
|---|---|---|---|
| US 美股 | Plain symbol | `AAPL`, `SPY`, `BRK-B` | yfinance + alpha_vantage |
| HK 港股 | `<5-digit>.HK` | `00700.HK`, `09988.HK` | akshare (primary) + yfinance |
| CN A 股 | `<6-digit>.SH/.SZ` | `600519.SH`, `000858.SZ`, `300750.SZ` | akshare |

You may input ticker as plain digits — TradingAgents auto-detects the market:
- `600519` → A-share Shanghai (`600519.SH`)
- `0700` → HK (`00700.HK`)
- `AAPL` → US (`AAPL`)
```

并在 Python Usage 示例中追加：

```python
_, decision = ta.propagate("600519.SH", "2026-04-15")
print(decision)
```

### 5.2 `PROJECT_SUMMARY.md`

代码结构补 `dataflows/akshare/`、`dataflows/markets.py`、`dataflows/calendars.py`、`server/api/routes/markets.py`。

核心模块小节补：

```markdown
### 多市场支持
- 三大市场：美股 / 港股 / A 股（沪深主板/科创板/创业板）
- ticker 智能识别：用户输入纯数字或带后缀代码均可
- 数据 vendor 按市场自动路由：A 股/港股优先 akshare，美股保持 yfinance
- Agent 提示词按市场本地化（搜索词、监管语境、交易规则提示）
- A 股/港股交易日历集成，避免 look_back_days 计算偏差
```

## 6. 实施风险与权衡

| 风险 | 严重度 | 缓解 |
|---|---|---|
| akshare 接口稳定性（网络波动、字段变更）| 中 | `akshare_retry` 退避重试；fallback 到 yfinance（仅港股可行）；fixture 离线测试 |
| akshare 安装在 macOS arm64 可能拉 mini-racer 失败 | 低 | pyproject 不强依赖 mini-racer；README 标注备选安装方式 |
| 公司名解析首次调用慢（akshare 实时列表）| 中 | SQLite 缓存 7 天；CLI 降级为内存 dict |
| Agent 提示词改动可能影响美股测试结果 | 中 | 美股分支保持现有 `instrument_context` 文本；新增分支只对 CN/HK 触发 |
| `market_vendors` 配置与旧 `data_vendors` 兼容性 | 低 | 改造后两者并存；market_vendors 为空时透明走旧逻辑 |
| 内部 ticker 格式（`.SH`）与 yfinance（`.SS`）不一致 | 低 | vendor 适配层 `to_vendor_symbol` 统一转换；保留双向解析（`.SS` 输入归一为 `.SH`）|

## 7. 实施分阶段

不拆为多个 spec/plan（耦合紧密），但实施 plan 内部分 4 阶段，每阶段独立可提交：

1. **Phase 1 — 数据层基础**：`markets.py` + `calendars.py` + `akshare/` vendor + `interface.py` 路由改造 + 离线单测。无 UI 改动，CLI/Web 默认仍用美股，Settings 改 vendor 即可触发。
2. **Phase 2 — Agent 本地化**：`build_instrument_context` + `news_analyst` + `market_analyst` 改造 + `test_instrument_context`。
3. **Phase 3 — UI 改造**：`server/api/routes/markets.py` + `web/src/pages/NewAnalysis.tsx` + `cli/utils.get_ticker` + API 测试。
4. **Phase 4 — 文档与收尾**：README、PROJECT_SUMMARY、`pyproject.toml` 依赖。

每阶段完成后跑 `pytest` 全量 + 手工 e2e 一次（CLI 模式跑 `600519.SH` 一遍）。

## 8. 验收标准

- [ ] CLI 输入 `600519` 能完成完整分析（不报错、不超时、报告中含中文新闻、提及 CSRC/A 股交易规则）。
- [ ] CLI 输入 `0700` 能完成完整分析（识别为港股 → 走 akshare 优先 → fallback yfinance 不报错）。
- [ ] CLI 输入 `AAPL` 行为与改造前一致（vendor 链未变化）。
- [ ] Web NewAnalysis 三个 Tab 均能正常切换；输入后 300ms 内显示识别结果。
- [ ] 提交分析后，AnalysisDetail 页面显示的 ticker 为规范化后格式（`600519.SH` 而非 `600519`）。
- [ ] `pytest tests/dataflows tests/agents tests/server -v` 全部通过，且不需要外网访问（fixture 注入 akshare）。
- [ ] `python -c "import tradingagents"` 正常，`pip install .` 不引入新冲突。
- [ ] README、PROJECT_SUMMARY 已同步更新；新增 docs 链接可访问。

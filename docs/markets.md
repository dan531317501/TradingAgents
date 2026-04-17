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
| Insider transactions | yfinance 提供 | 仅 SDI 摘要（akshare 无明细） | 不公开（返回提示） |
| 涨跌幅限制 | 无 | 无 | ±10% / ±5%(ST) / ±20%(STAR) |
| 交易日历 | yfinance 自然过滤 | akshare 腾讯（00700）日线日期推算 | akshare `tool_trade_date_hist_sina` |
| 货币 | USD | HKD | CNY |
| 财报频率 | 季度 (10-Q) / 年度 (10-K) | 中报 + 年度 | 季报 + 半年报 + 年报 |

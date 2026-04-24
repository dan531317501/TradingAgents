# TradingAgents 项目摘要

## 项目简介

TradingAgents 是一个多 Agent LLM 金融交易框架，模拟真实交易公司的运作模式。通过部署专门的 LLM 驱动的 Agent（基本面分析师、情绪分析师、技术分析师、交易员、风险管理团队），协作评估市场状况并做出交易决策。

## 技术栈

- **核心框架**: Python 3.13, LangGraph, LangChain
- **LLM 支持**: OpenAI, Google, Anthropic, xAI, DeepSeek, Qwen, GLM, OpenRouter, Ollama
- **CLI**: Typer + Rich + Questionary
- **Web UI**: FastAPI (后端) + React/Vite/TypeScript (前端)
- **数据库**: SQLite (aiosqlite + SQLAlchemy 2)
- **前端样式**: TailwindCSS 4 + shadcn/ui (Dark Terminal 主题)
- **图表**: Apache ECharts
- **状态管理**: Zustand
- **多市场数据**: akshare (A股/港股) + yfinance (美股/港股 fallback) + alpha_vantage (美股)

## 代码结构

```
TradingAgents/
├── tradingagents/          # 核心交易框架
│   ├── graph/              # LangGraph 交易图 (TradingAgentsGraph)
│   ├── agents/             # Agent 定义 (分析师、研究员、交易员等)
│   ├── dataflows/          # 数据流工具 (股票数据、新闻等)
│   │   ├── interface.py    # vendor 路由入口（按市场自动选 vendor 链）
│   │   ├── markets.py      # 市场识别、ticker 规范化、vendor 格式适配
│   │   ├── calendars.py    # A股/港股交易日历缓存
│   │   ├── akshare/        # akshare vendor 包（A股+港股）
│   │   ├── y_finance.py    # yfinance vendor（美股）
│   │   └── alpha_vantage*.py # Alpha Vantage vendor（美股）
│   ├── llm_clients/        # 多 LLM provider 客户端
│   └── default_config.py   # 默认配置
├── cli/                    # 终端交互界面
│   ├── main.py             # Typer app + Rich Live 仪表盘
│   ├── utils.py            # 交互式向导 (Questionary)
│   └── stats_handler.py    # LangChain 回调统计
├── server/                 # Web UI 后端 (FastAPI)
│   ├── main.py             # FastAPI app, CORS, WebSocket
│   ├── config.py           # 服务器配置
│   ├── api/                # REST API 路由
│   │   ├── routes/         # analyses, settings, models, markets 端点
│   │   ├── schemas.py      # Pydantic 请求/响应模型
│   │   └── websocket.py    # WebSocket 连接管理
│   ├── core/               # 核心业务逻辑
│   │   ├── task_manager.py # 异步并发任务管理
│   │   ├── analysis_runner.py # TradingAgentsGraph 封装
│   │   └── stream_processor.py # LangGraph 流处理
│   ├── db/                 # 数据库层
│   │   ├── models.py       # SQLAlchemy ORM 模型
│   │   ├── repositories.py # 数据访问层
│   │   └── database.py     # 连接管理
│   └── utils/              # 工具
│       └── crypto.py       # Fernet 加密
├── web/                    # Web UI 前端 (React + Vite)
│   └── src/
│       ├── api/            # REST + WebSocket 客户端
│       ├── stores/         # Zustand 状态管理
│       ├── components/     # UI 组件
│       │   ├── layout/     # AppShell, IconSidebar, ContextPanel
│       │   ├── analysis/   # 消息流、Agent状态、报告查看器
│       │   └── charts/     # ECharts 图表
│       ├── pages/          # Dashboard, NewAnalysis, History, Settings
│       ├── hooks/          # React Hooks
│       └── types/          # TypeScript 类型定义
└── docs/                   # 文档
    └── superpowers/
        ├── specs/          # 设计规格文档
        └── plans/          # 实施计划
```

## 核心模块

### tradingagents (核心框架)
- `TradingAgentsGraph`: 主要入口类，封装 LangGraph 工作流
- `propagate(ticker, date)`: 执行一次完整的交易分析流程
- `graph.stream()`: 流式输出分析过程
- `llm_clients/openai_client.py`: OpenAI 兼容 provider 统一入口；对 DeepSeek 额外保留响应里的 `reasoning_content`，并在 assistant 工具调用历史消息的后续请求中完整回传，避免 thinking/tool-use 多轮调用时报 `400 missing reasoning_content`

### server (Web UI 后端)
- REST API: `/api/v1/analyses` (CRUD), `/api/v1/settings`, `/api/v1/models`
- WebSocket: `/api/v1/ws/analyses/{id}` 实时推送分析进度
- TaskManager: asyncio + ThreadPoolExecutor 并发任务管理
- SQLite 持久化: 分析记录、设置、API Key（加密存储）

### web (Web UI 前端)
- Dark Terminal 主题 (GitHub 风格深色界面)
- Dual Panel 布局 (图标侧栏 + 上下文面板)
- 混合实时展示 (消息流 + Agent 状态面板)
- 5 个页面: Dashboard, New Analysis, History, Analysis Detail, Settings

### 多市场支持
- 三大市场：美股 / 港股 / A 股（沪深主板/科创板/创业板）
- ticker 智能识别：用户输入纯数字（`600519`、`0700`）或带后缀代码均可
- 数据 vendor 按市场自动路由：A 股/港股优先 akshare，美股保持 yfinance
- A 股 OHLCV 内部走 sina-first 链路（`stock_zh_a_daily` → `stock_zh_a_hist` 兜底），规避东方财富 qfq 在 *ST/借壳重组股票上的复权计算异常（如 603268.SH 真实 121 元被错算成 19.73 元）
- `to_vendor_symbol` 已做幂等保护：避免 `route_to_vendor` 与下游 vendor 内部对 ticker 二次切片导致 `"603268"` 被误截成 `"603"` 而静默 fallback 到错误 vendor
- 所有 OHLCV vendor（akshare / yfinance / alpha_vantage）输出统一附带 `# Market: ...` 与 `# Currency: USD|HKD|CNY` header，Agent 与报告读者可据此明确价格单位，避免跨市场金额混淆
- Agent 提示词按市场本地化（搜索词、监管语境、交易规则提示，附带各市场 currency: USD/HKD/CNY）
- A 股/港股交易日历集成，避免 `look_back_days` 计算偏差
- API: `GET /api/v1/markets/detect`、`GET /api/v1/markets/popular`
- Web NewAnalysis 步骤 1 提供市场 Tab 切换 + 实时识别提示

## 使用方式

> CLI 和 Web UI 都直接嵌入 `tradingagents` 库，不需要启动额外服务。两者是同一分析引擎的两种界面。

### CLI
```bash
tradingagents          # 终端交互界面（一条命令即可）
python -m cli.main     # 从源码运行
```

### Web UI（一键启动）
```bash
tradingagents-server   # 同时启动 API 后端 + 前端界面
# 访问 http://localhost:8123
```

### Web UI（开发模式）
```bash
# 终端1: API 后端（带热重载）
TRADINGAGENTS_DEV=1 tradingagents-server

# 终端2: Vite 前端开发服务器
cd web && npm install && npm run dev
# 访问 http://localhost:5173
```

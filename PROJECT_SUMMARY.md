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

## 代码结构

```
TradingAgents/
├── tradingagents/          # 核心交易框架
│   ├── graph/              # LangGraph 交易图 (TradingAgentsGraph)
│   ├── agents/             # Agent 定义 (分析师、研究员、交易员等)
│   ├── dataflows/          # 数据流工具 (股票数据、新闻等)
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
│   │   ├── routes/         # analyses, settings, models 端点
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

## 使用方式

### CLI
```bash
tradingagents          # 终端交互界面
python -m cli.main     # 从源码运行
```

### Web UI
```bash
# 启动后端 (端口 8080)
tradingagents-server
# 或: python -m server.main

# 启动前端 (端口 5173)
cd web && npm run dev

# 访问 http://localhost:5173
```

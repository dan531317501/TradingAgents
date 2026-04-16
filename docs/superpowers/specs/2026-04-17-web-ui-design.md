# TradingAgents Web UI — Design Specification

## Goal

Replace the terminal-based CLI with a modern web-based UI platform that provides full configuration, real-time analysis monitoring, historical record management, and settings management — all running locally without authentication.

## Architecture

Full-stack application with FastAPI backend + React (Vite) frontend. The backend wraps the existing `TradingAgentsGraph` Python library, exposing REST APIs for CRUD operations and WebSocket for real-time LangGraph streaming. Tasks are managed via asyncio + ThreadPoolExecutor with SQLite persistence. The frontend adopts a Dark Terminal design style with a Dual Panel (Icon Sidebar + Context Panel) layout.

## Tech Stack

| Category | Technology | Purpose |
|----------|-----------|---------|
| Frontend Framework | React 18 + TypeScript | UI rendering |
| Build Tool | Vite 6 | Dev server + bundling |
| Styling | TailwindCSS 4 + shadcn/ui | Dark Terminal theme |
| State Management | Zustand | Lightweight global state |
| Routing | React Router 7 | SPA routing |
| Charts | Apache ECharts (echarts-for-react) | Financial charts (candlestick, indicators) |
| Markdown | react-markdown + remark-gfm | Report rendering |
| Backend Framework | FastAPI | REST + WebSocket |
| ORM | SQLAlchemy 2 + aiosqlite | Async database operations |
| Validation | Pydantic v2 | Request/response models |
| Task Execution | asyncio + ThreadPoolExecutor | Concurrent analysis tasks |
| Database | SQLite | Local persistence |

---

## Design Decisions

### 1. Design Style: Dark Terminal

GitHub-inspired dark theme (#0d1117 background, #161b22 card surfaces, #21262d borders). High contrast, data-dense, professional appearance optimized for long working sessions. Color semantics: green (#3fb950) for positive/BUY, red (#f85149) for negative/SELL, yellow (#d29922) for warnings/HOLD, blue (#58a6ff) for interactive elements.

### 2. Layout: Dual Panel (Icon + Context)

- **Icon Sidebar (56px, fixed left):** Dashboard, New Analysis, History, Settings navigation icons. Logo at top, theme toggle at bottom.
- **Context Panel (240px, collapsible):** Contextual secondary navigation that changes based on the active page. Shows running tasks on Dashboard, recent analyses on History, config categories on Settings.
- **Main Content Area:** Fills remaining space. Adapts layout per page.

### 3. Real-time Display: Hybrid Mode

During analysis execution, the main content area splits into:
- **Left (60%): Message Stream** — ChatGPT-style message bubbles showing each Agent's output in chronological order, with agent name badges and team color coding.
- **Right (40%): Status Panel** — Grid of agent status cards (pending/running/complete) with progress indicators, plus live stats (LLM calls, tokens, elapsed time).

### 4. Task Management: Async Concurrent

- Tasks submitted via REST API → stored in SQLite with status=pending
- TaskManager picks up pending tasks, runs them in ThreadPoolExecutor threads
- Each task creates a `TradingAgentsGraph` instance and streams via `graph.graph.stream()`
- Configurable max concurrent tasks (default: 3)
- Task timeout (default: 30 minutes)

### 5. Data Persistence: SQLite

Zero-dependency local storage. Database file stored at `~/.tradingagents/web.db` (configurable).

---

## Page Specifications

### Page 1: Dashboard

**URL:** `/`

**Layout:**
- Top row: 3 stats cards (Active Tasks, Total Analyses, Success Rate)
- Middle: Active task cards with real-time hybrid display (message stream + agent status)
- Bottom: Recent 5 completed analyses as compact cards

**Context Panel:** List of running tasks with status indicators (clicking switches the main view to that task's stream).

**Interactions:**
- Click running task → show its real-time stream in main area
- Click completed analysis → navigate to AnalysisDetail page

### Page 2: New Analysis

**URL:** `/new`

**Layout:** Multi-step form wizard (4 steps).

**Step 1 — Target:**
- Ticker input (text, with popular ticker suggestions: SPY, NVDA, AAPL, TSLA, MSFT)
- Analysis date picker (cannot select future dates)

**Step 2 — Analysts:**
- Checkbox group: Market (Technical), Social (Sentiment), News, Fundamentals
- At least one must be selected

**Step 3 — Configuration:**
- Research depth: Quick (1 round) / Standard (3 rounds) / Deep (5 rounds)
- LLM Provider dropdown (inherits from Settings, overridable per-task)
- Deep/Quick model selectors (inherits from Settings, overridable)

**Step 4 — Confirmation:**
- Summary card showing all selections
- "Start Analysis" button

**Post-submit:** Task created via `POST /api/v1/analyses` → redirect to Dashboard with the new task's stream visible.

### Page 3: History

**URL:** `/history`

**Layout:** Filterable data table.

**Columns:** Ticker, Analysis Date, Decision (colored badge), Status, Created At, Duration

**Features:**
- Search by ticker
- Filter by decision (BUY/SELL/HOLD/OVERWEIGHT/UNDERWEIGHT)
- Filter by status (completed/failed/cancelled)
- Date range filter
- Sort by any column
- Bulk delete

**Context Panel:** Quick-view cards of recent analyses.

**Row click:** Navigate to AnalysisDetail page.

### Page 4: Analysis Detail

**URL:** `/history/:id`

**Layout:** Full report viewer.

**Sections (accordion/tabs):**
1. Summary card: Ticker, Date, Decision, Confidence, Duration, LLM stats
2. Analyst Reports: Market, Sentiment, News, Fundamentals (Markdown rendered)
3. Research Debate: Bull vs Bear arguments, Judge decision
4. Trader Plan: Investment strategy
5. Risk Assessment: Risk debate, final risk evaluation
6. Final Decision: Complete trade decision text

**Actions:**
- Export as Markdown
- Re-run with same config
- Delete

### Page 5: Settings

**URL:** `/settings`

**Sections:**

**LLM Configuration:**
- Provider dropdown (openai, google, anthropic, xai, deepseek, dashscope, zhipu, openrouter, ollama)
- Backend URL (auto-populated based on provider)
- Deep Think Model selector
- Quick Think Model selector
- Provider-specific options (Google thinking level, OpenAI reasoning effort, Anthropic effort)

**API Keys:**
- Key-value list with masked display (show last 4 chars)
- Add/Edit/Delete keys
- Keys stored encrypted in SQLite
- Supported: OPENAI_API_KEY, GOOGLE_API_KEY, ANTHROPIC_API_KEY, XAI_API_KEY, DEEPSEEK_API_KEY, DASHSCOPE_API_KEY, ZHIPU_API_KEY, OPENROUTER_API_KEY, ALPHA_VANTAGE_API_KEY

**General:**
- Output language selector
- Default research depth
- Max concurrent tasks
- Task timeout
- Results directory path

**Context Panel:** Settings category navigation (LLM, API Keys, General).

---

## REST API Design

### Analyses

```
POST   /api/v1/analyses
  Body: { ticker, analysis_date, analysts[], research_depth, llm_config_override? }
  Response: { id, status: "pending", ... }

GET    /api/v1/analyses
  Query: page, per_page, ticker?, decision?, status?, date_from?, date_to?, sort_by?, sort_order?
  Response: { items: [...], total, page, per_page }

GET    /api/v1/analyses/{id}
  Response: { id, ticker, analysis_date, status, decision, reports, full_state, config_snapshot, ... }

DELETE /api/v1/analyses/{id}
  Response: 204

POST   /api/v1/analyses/{id}/cancel
  Response: { id, status: "cancelled" }
```

### Settings

```
GET    /api/v1/settings
  Response: { llm_provider, deep_think_llm, quick_think_llm, backend_url, output_language, ... }

PUT    /api/v1/settings
  Body: { key: value, ... }
  Response: { updated settings }

GET    /api/v1/settings/api-keys
  Response: [{ name: "OPENAI_API_KEY", masked_value: "...sk-1234", is_set: true }, ...]

PUT    /api/v1/settings/api-keys
  Body: { name: "OPENAI_API_KEY", value: "sk-..." }
  Response: 204
```

### Models

```
GET    /api/v1/models/{provider}
  Response: { models: [{ id, name, description }] }
```

### WebSocket

```
WS     /api/v1/ws/analyses/{id}
  Server → Client messages:
    { type: "agent_message", agent, team, content, timestamp }
    { type: "status_update", agent, status, progress }
    { type: "report_section", section, content }
    { type: "final_result", decision, confidence, full_report }
    { type: "stats_update", llm_calls, tool_calls, tokens_in, tokens_out, elapsed_seconds }
    { type: "error", message, recoverable }
    { type: "task_complete" }
```

---

## Database Schema

### Table: analyses

| Column | Type | Description |
|--------|------|-------------|
| id | TEXT (UUID) | Primary key |
| ticker | TEXT | Stock ticker symbol |
| analysis_date | TEXT | Analysis target date (YYYY-MM-DD) |
| status | TEXT | pending / running / completed / failed / cancelled |
| decision | TEXT | BUY / SELL / HOLD / OVERWEIGHT / UNDERWEIGHT (nullable) |
| confidence | REAL | Confidence score 0-1 (nullable) |
| config_snapshot | TEXT | JSON — full config used for this analysis |
| reports | TEXT | JSON — per-section report content |
| full_state | TEXT | JSON — complete LangGraph final state |
| error_message | TEXT | Error details if failed (nullable) |
| created_at | TEXT | ISO datetime |
| started_at | TEXT | ISO datetime (nullable) |
| completed_at | TEXT | ISO datetime (nullable) |

### Table: settings

| Column | Type | Description |
|--------|------|-------------|
| key | TEXT | Setting key (primary key) |
| value | TEXT | JSON-encoded value |
| updated_at | TEXT | ISO datetime |

### Table: api_keys

| Column | Type | Description |
|--------|------|-------------|
| name | TEXT | Key name, e.g. OPENAI_API_KEY (primary key) |
| encrypted_value | TEXT | Fernet-encrypted value |
| updated_at | TEXT | ISO datetime |

---

## Directory Structure

### Backend

```
server/
├── __init__.py
├── main.py                       # FastAPI app entry, CORS, lifespan
├── config.py                     # Server config (port, db path, max tasks)
├── api/
│   ├── __init__.py
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── analyses.py           # Analysis CRUD endpoints
│   │   ├── settings.py           # Settings endpoints
│   │   └── models.py             # Model catalog endpoint
│   ├── websocket.py              # WebSocket connection manager
│   └── schemas.py                # Pydantic request/response models
├── core/
│   ├── __init__.py
│   ├── task_manager.py           # Async task scheduler (asyncio + ThreadPool)
│   ├── analysis_runner.py        # TradingAgentsGraph wrapper + stream processor
│   └── stream_processor.py       # LangGraph chunk → WebSocket message converter
├── db/
│   ├── __init__.py
│   ├── database.py               # SQLite connection + session management
│   ├── models.py                 # SQLAlchemy ORM models
│   └── repositories.py          # Data access layer
└── utils/
    ├── __init__.py
    ├── crypto.py                 # Fernet encryption for API keys
    └── helpers.py
```

### Frontend

```
web/
├── package.json
├── vite.config.ts
├── tailwind.config.ts
├── tsconfig.json
├── index.html
├── public/
│   └── favicon.svg
└── src/
    ├── main.tsx                  # React entry point
    ├── App.tsx                   # Root component with router
    ├── routes.tsx                # Route definitions
    ├── globals.css               # Tailwind imports + dark theme vars
    ├── api/
    │   ├── client.ts             # Axios instance with interceptors
    │   ├── analyses.ts           # Analysis API functions
    │   ├── settings.ts           # Settings API functions
    │   └── websocket.ts          # WebSocket connection manager
    ├── hooks/
    │   ├── useAnalysis.ts        # Analysis CRUD hooks
    │   ├── useWebSocket.ts       # WebSocket connection hook
    │   ├── useSettings.ts        # Settings hooks
    │   └── useTaskManager.ts     # Active task tracking
    ├── stores/
    │   ├── analysisStore.ts      # Zustand store for analyses
    │   └── settingsStore.ts      # Zustand store for settings
    ├── components/
    │   ├── ui/                   # shadcn/ui components (Button, Input, Card, etc.)
    │   ├── layout/
    │   │   ├── AppShell.tsx       # Main layout (sidebar + context + content)
    │   │   ├── IconSidebar.tsx    # 56px icon navigation
    │   │   └── ContextPanel.tsx   # 240px collapsible context panel
    │   ├── analysis/
    │   │   ├── MessageStream.tsx  # Agent message bubbles
    │   │   ├── AgentStatusPanel.tsx # Agent status grid
    │   │   ├── ReportViewer.tsx   # Markdown report renderer
    │   │   ├── StatsBar.tsx      # LLM/token statistics bar
    │   │   └── AnalysisWizard.tsx # Multi-step new analysis form
    │   └── charts/
    │       ├── StockChart.tsx     # ECharts candlestick
    │       └── ConfidenceChart.tsx # Decision confidence visualization
    └── pages/
        ├── Dashboard.tsx
        ├── NewAnalysis.tsx
        ├── History.tsx
        ├── AnalysisDetail.tsx
        └── Settings.tsx
```

---

## Error Handling

| Scenario | Strategy |
|----------|----------|
| LLM API failure | Catch exception → push error via WebSocket → mark task failed → preserve partial reports |
| WebSocket disconnect | Frontend auto-reconnect with exponential backoff → fetch current state on reconnect |
| Task timeout | TaskManager enforces max runtime (configurable, default 30min) → auto-cancel |
| Database failure | Retry with backoff → toast notification on frontend |
| Frontend API error | Axios interceptor → toast notification + retry button |
| Invalid config | Pydantic validation at API boundary → 422 response with field-level errors |

## Testing Strategy

- **Backend:** pytest + httpx (API tests) + pytest-asyncio (async tests)
- **Frontend:** Vitest + React Testing Library (component tests)
- **Integration:** End-to-end flow (create analysis → stream → view report)

## Out of Scope (Future)

- Multi-user / team collaboration
- Cloud deployment and authentication
- Mobile responsive design
- Real-time stock price feeds
- Scheduled/automated analysis tasks
- Docker deployment (local dev only for now)

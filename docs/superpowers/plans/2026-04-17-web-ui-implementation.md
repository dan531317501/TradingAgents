# TradingAgents Web UI — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a full-stack web UI (FastAPI + React/Vite) to replace the CLI for TradingAgents, with real-time analysis streaming, history management, and settings configuration.

**Architecture:** FastAPI backend wraps `TradingAgentsGraph`, exposes REST APIs for CRUD and WebSocket for real-time LangGraph streaming. React frontend with Dark Terminal theme, Dual Panel layout, Zustand state management. SQLite for persistence via SQLAlchemy + aiosqlite. Async task management with ThreadPoolExecutor.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2, aiosqlite, Pydantic v2, React 18, TypeScript, Vite 6, TailwindCSS 4, shadcn/ui, Zustand, Apache ECharts, React Router 7

---

## File Structure

### Backend (`server/`)

| File | Responsibility |
|------|---------------|
| `server/__init__.py` | Package marker |
| `server/main.py` | FastAPI app, CORS, lifespan events, uvicorn entry |
| `server/config.py` | ServerConfig dataclass (port, db path, max tasks, etc.) |
| `server/db/database.py` | Async SQLite engine + session factory |
| `server/db/models.py` | SQLAlchemy ORM models (Analysis, Setting, ApiKey) |
| `server/db/repositories.py` | Data access layer (CRUD operations) |
| `server/api/schemas.py` | Pydantic request/response models |
| `server/api/routes/analyses.py` | Analysis CRUD + cancel endpoints |
| `server/api/routes/settings.py` | Settings + API key endpoints |
| `server/api/routes/models.py` | Model catalog endpoint |
| `server/api/websocket.py` | WebSocket connection manager |
| `server/core/task_manager.py` | Async task scheduler |
| `server/core/analysis_runner.py` | TradingAgentsGraph wrapper |
| `server/core/stream_processor.py` | LangGraph chunk → WS message converter |
| `server/utils/crypto.py` | Fernet encryption for API keys |

### Frontend (`web/`)

| File | Responsibility |
|------|---------------|
| `web/src/main.tsx` | React entry point |
| `web/src/App.tsx` | Root component with router |
| `web/src/routes.tsx` | Route definitions |
| `web/src/globals.css` | Tailwind imports + dark theme CSS variables |
| `web/src/api/client.ts` | Axios instance with error interceptor |
| `web/src/api/analyses.ts` | Analysis REST API functions |
| `web/src/api/settings.ts` | Settings REST API functions |
| `web/src/api/websocket.ts` | WebSocket connection manager class |
| `web/src/hooks/useWebSocket.ts` | React hook wrapping WebSocket manager |
| `web/src/stores/analysisStore.ts` | Zustand store for analysis state |
| `web/src/stores/settingsStore.ts` | Zustand store for settings |
| `web/src/components/layout/AppShell.tsx` | Main layout (sidebar + context + content) |
| `web/src/components/layout/IconSidebar.tsx` | 56px icon navigation |
| `web/src/components/layout/ContextPanel.tsx` | 240px collapsible context panel |
| `web/src/components/analysis/MessageStream.tsx` | Agent message bubbles |
| `web/src/components/analysis/AgentStatusPanel.tsx` | Agent status grid cards |
| `web/src/components/analysis/ReportViewer.tsx` | Markdown report renderer |
| `web/src/components/analysis/StatsBar.tsx` | LLM/token statistics bar |
| `web/src/components/analysis/AnalysisWizard.tsx` | Multi-step new analysis form |
| `web/src/components/charts/ConfidenceChart.tsx` | Decision confidence visualization |
| `web/src/pages/Dashboard.tsx` | Dashboard page |
| `web/src/pages/NewAnalysis.tsx` | New analysis page |
| `web/src/pages/History.tsx` | History list page |
| `web/src/pages/AnalysisDetail.tsx` | Single analysis report page |
| `web/src/pages/Settings.tsx` | Settings page |

---

## Task 1: Backend Project Setup

**Files:**
- Create: `server/__init__.py`
- Create: `server/config.py`
- Create: `server/main.py`
- Create: `server/db/__init__.py`
- Create: `server/db/database.py`
- Create: `server/api/__init__.py`
- Create: `server/api/routes/__init__.py`
- Create: `server/core/__init__.py`
- Create: `server/utils/__init__.py`
- Modify: `pyproject.toml` (add server dependencies)

- [ ] **Step 1: Add server dependencies to pyproject.toml**

Open `pyproject.toml` and add these to the `dependencies` list:

```python
"fastapi>=0.115.0",
"uvicorn[standard]>=0.34.0",
"sqlalchemy>=2.0.0",
"aiosqlite>=0.21.0",
"cryptography>=44.0.0",
"python-multipart>=0.0.18",
```

Add a new script entry:

```toml
[project.scripts]
tradingagents = "cli.main:app"
tradingagents-server = "server.main:run"
```

- [ ] **Step 2: Create server/config.py**

```python
import os
from dataclasses import dataclass, field
from pathlib import Path


_HOME = Path(os.getenv("TRADINGAGENTS_HOME", Path.home() / ".tradingagents"))


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8123
    db_path: str = str(_HOME / "web.db")
    max_concurrent_tasks: int = 3
    task_timeout_seconds: int = 1800  # 30 minutes
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173"])
    encryption_key_path: str = str(_HOME / ".fernet.key")


def get_config() -> ServerConfig:
    return ServerConfig(
        host=os.getenv("TRADINGAGENTS_HOST", "127.0.0.1"),
        port=int(os.getenv("TRADINGAGENTS_PORT", "8123")),
        db_path=os.getenv("TRADINGAGENTS_DB_PATH", str(_HOME / "web.db")),
        max_concurrent_tasks=int(os.getenv("TRADINGAGENTS_MAX_TASKS", "3")),
        task_timeout_seconds=int(os.getenv("TRADINGAGENTS_TASK_TIMEOUT", "1800")),
    )
```

- [ ] **Step 3: Create server/db/database.py**

```python
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

_engine = None
_session_factory = None


async def init_db(db_path: str) -> None:
    global _engine, _session_factory
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    _engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)

    from server.db.models import Base
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    global _engine
    if _engine:
        await _engine.dispose()


async def get_session() -> AsyncSession:
    async with _session_factory() as session:
        yield session
```

- [ ] **Step 4: Create server/main.py**

```python
import uvicorn
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from server.config import get_config
from server.db.database import init_db, close_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = get_config()
    await init_db(cfg.db_path)
    yield
    await close_db()


app = FastAPI(title="TradingAgents API", version="0.1.0", lifespan=lifespan)

cfg = get_config()
app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def run():
    cfg = get_config()
    uvicorn.run("server.main:app", host=cfg.host, port=cfg.port, reload=True)


if __name__ == "__main__":
    run()
```

- [ ] **Step 5: Create all __init__.py files**

Create empty `__init__.py` in: `server/`, `server/db/`, `server/api/`, `server/api/routes/`, `server/core/`, `server/utils/`.

- [ ] **Step 6: Install dependencies and verify server starts**

Run:
```bash
pip install -e ".[dev]" 2>/dev/null || pip install -e .
python -c "from server.main import app; print('Server module OK')"
```

Expected: `Server module OK` — no import errors.

- [ ] **Step 7: Commit**

```bash
git add server/ pyproject.toml
git commit -m "feat(web): scaffold backend with FastAPI, SQLite, config"
```

---

## Task 2: Database Models & Repositories

**Files:**
- Create: `server/db/models.py`
- Create: `server/db/repositories.py`

- [ ] **Step 1: Create server/db/models.py**

```python
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, Text
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def _utcnow():
    return datetime.now(timezone.utc)


def _uuid():
    return str(uuid.uuid4())


class Analysis(Base):
    __tablename__ = "analyses"

    id = Column(Text, primary_key=True, default=_uuid)
    ticker = Column(Text, nullable=False, index=True)
    analysis_date = Column(Text, nullable=False)
    status = Column(Text, nullable=False, default="pending")
    decision = Column(Text, nullable=True)
    confidence = Column(Float, nullable=True)
    config_snapshot = Column(Text, nullable=False, default="{}")
    reports = Column(Text, nullable=False, default="{}")
    full_state = Column(Text, nullable=False, default="{}")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class Setting(Base):
    __tablename__ = "settings"

    key = Column(Text, primary_key=True)
    value = Column(Text, nullable=False, default="{}")
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class ApiKey(Base):
    __tablename__ = "api_keys"

    name = Column(Text, primary_key=True)
    encrypted_value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
```

- [ ] **Step 2: Create server/db/repositories.py**

```python
import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from server.db.models import Analysis, Setting, ApiKey


class AnalysisRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, **kwargs) -> Analysis:
        if "config_snapshot" in kwargs and isinstance(kwargs["config_snapshot"], dict):
            kwargs["config_snapshot"] = json.dumps(kwargs["config_snapshot"])
        analysis = Analysis(**kwargs)
        self.session.add(analysis)
        await self.session.commit()
        await self.session.refresh(analysis)
        return analysis

    async def get_by_id(self, analysis_id: str) -> Optional[Analysis]:
        result = await self.session.execute(
            select(Analysis).where(Analysis.id == analysis_id)
        )
        return result.scalar_one_or_none()

    async def list_analyses(
        self,
        page: int = 1,
        per_page: int = 20,
        ticker: Optional[str] = None,
        status: Optional[str] = None,
        decision: Optional[str] = None,
    ) -> tuple[list[Analysis], int]:
        query = select(Analysis)
        count_query = select(func.count()).select_from(Analysis)

        if ticker:
            query = query.where(Analysis.ticker.ilike(f"%{ticker}%"))
            count_query = count_query.where(Analysis.ticker.ilike(f"%{ticker}%"))
        if status:
            query = query.where(Analysis.status == status)
            count_query = count_query.where(Analysis.status == status)
        if decision:
            query = query.where(Analysis.decision == decision)
            count_query = count_query.where(Analysis.decision == decision)

        total = (await self.session.execute(count_query)).scalar() or 0
        query = query.order_by(Analysis.created_at.desc())
        query = query.offset((page - 1) * per_page).limit(per_page)
        result = await self.session.execute(query)
        return list(result.scalars().all()), total

    async def update(self, analysis_id: str, **kwargs) -> Optional[Analysis]:
        analysis = await self.get_by_id(analysis_id)
        if not analysis:
            return None
        for key, value in kwargs.items():
            if key in ("reports", "full_state", "config_snapshot") and isinstance(value, dict):
                value = json.dumps(value)
            setattr(analysis, key, value)
        await self.session.commit()
        await self.session.refresh(analysis)
        return analysis

    async def delete_analysis(self, analysis_id: str) -> bool:
        result = await self.session.execute(
            delete(Analysis).where(Analysis.id == analysis_id)
        )
        await self.session.commit()
        return result.rowcount > 0

    async def get_stats(self) -> dict:
        total = (await self.session.execute(
            select(func.count()).select_from(Analysis)
        )).scalar() or 0
        completed = (await self.session.execute(
            select(func.count()).select_from(Analysis).where(Analysis.status == "completed")
        )).scalar() or 0
        running = (await self.session.execute(
            select(func.count()).select_from(Analysis).where(Analysis.status == "running")
        )).scalar() or 0
        return {
            "total": total,
            "completed": completed,
            "running": running,
            "success_rate": round(completed / total, 2) if total > 0 else 0.0,
        }


class SettingsRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(self) -> dict:
        result = await self.session.execute(select(Setting))
        settings = {}
        for row in result.scalars().all():
            settings[row.key] = json.loads(row.value)
        return settings

    async def get(self, key: str, default=None):
        result = await self.session.execute(
            select(Setting).where(Setting.key == key)
        )
        setting = result.scalar_one_or_none()
        if setting is None:
            return default
        return json.loads(setting.value)

    async def set(self, key: str, value) -> None:
        result = await self.session.execute(
            select(Setting).where(Setting.key == key)
        )
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = json.dumps(value)
            setting.updated_at = datetime.now(timezone.utc)
        else:
            setting = Setting(key=key, value=json.dumps(value))
            self.session.add(setting)
        await self.session.commit()

    async def set_many(self, data: dict) -> None:
        for key, value in data.items():
            await self.set(key, value)


class ApiKeyRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all_masked(self) -> list[dict]:
        result = await self.session.execute(select(ApiKey))
        keys = []
        for row in result.scalars().all():
            keys.append({
                "name": row.name,
                "is_set": True,
                "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            })
        return keys

    async def get_encrypted(self, name: str) -> Optional[str]:
        result = await self.session.execute(
            select(ApiKey).where(ApiKey.name == name)
        )
        row = result.scalar_one_or_none()
        return row.encrypted_value if row else None

    async def set_key(self, name: str, encrypted_value: str) -> None:
        result = await self.session.execute(
            select(ApiKey).where(ApiKey.name == name)
        )
        row = result.scalar_one_or_none()
        if row:
            row.encrypted_value = encrypted_value
            row.updated_at = datetime.now(timezone.utc)
        else:
            row = ApiKey(name=name, encrypted_value=encrypted_value)
            self.session.add(row)
        await self.session.commit()

    async def delete_key(self, name: str) -> bool:
        result = await self.session.execute(
            delete(ApiKey).where(ApiKey.name == name)
        )
        await self.session.commit()
        return result.rowcount > 0
```

- [ ] **Step 3: Verify models create tables**

Run:
```bash
python -c "
import asyncio
from server.db.database import init_db, close_db
async def test():
    await init_db('/tmp/test_ta.db')
    print('Tables created OK')
    await close_db()
asyncio.run(test())
"
```

Expected: `Tables created OK`

- [ ] **Step 4: Commit**

```bash
git add server/db/
git commit -m "feat(web): add SQLAlchemy models and repository layer"
```

---

## Task 3: Encryption Utility & API Schemas

**Files:**
- Create: `server/utils/crypto.py`
- Create: `server/api/schemas.py`

- [ ] **Step 1: Create server/utils/crypto.py**

```python
from pathlib import Path

from cryptography.fernet import Fernet


_fernet = None


def init_crypto(key_path: str) -> None:
    global _fernet
    path = Path(key_path)
    if path.exists():
        key = path.read_bytes()
    else:
        key = Fernet.generate_key()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(key)
        path.chmod(0o600)
    _fernet = Fernet(key)


def encrypt(plaintext: str) -> str:
    if _fernet is None:
        raise RuntimeError("Crypto not initialized — call init_crypto() first")
    return _fernet.encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    if _fernet is None:
        raise RuntimeError("Crypto not initialized — call init_crypto() first")
    return _fernet.decrypt(ciphertext.encode()).decode()
```

- [ ] **Step 2: Create server/api/schemas.py**

```python
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# --- Analysis ---

class AnalysisCreate(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=10)
    analysis_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    analysts: list[str] = Field(default=["market", "social", "news", "fundamentals"])
    research_depth: int = Field(default=1, ge=1, le=5)
    llm_provider: Optional[str] = None
    deep_think_llm: Optional[str] = None
    quick_think_llm: Optional[str] = None
    backend_url: Optional[str] = None
    output_language: Optional[str] = None


class AnalysisResponse(BaseModel):
    id: str
    ticker: str
    analysis_date: str
    status: str
    decision: Optional[str] = None
    confidence: Optional[float] = None
    config_snapshot: dict = {}
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class AnalysisDetailResponse(AnalysisResponse):
    reports: dict = {}
    full_state: dict = {}


class AnalysisListResponse(BaseModel):
    items: list[AnalysisResponse]
    total: int
    page: int
    per_page: int


class StatsResponse(BaseModel):
    total: int
    completed: int
    running: int
    success_rate: float


# --- Settings ---

class SettingsResponse(BaseModel):
    llm_provider: str = "openai"
    deep_think_llm: str = "gpt-5.4"
    quick_think_llm: str = "gpt-5.4-mini"
    backend_url: str = "https://api.openai.com/v1"
    output_language: str = "English"
    max_debate_rounds: int = 1
    max_risk_discuss_rounds: int = 1
    google_thinking_level: Optional[str] = None
    openai_reasoning_effort: Optional[str] = None
    anthropic_effort: Optional[str] = None


class SettingsUpdate(BaseModel):
    llm_provider: Optional[str] = None
    deep_think_llm: Optional[str] = None
    quick_think_llm: Optional[str] = None
    backend_url: Optional[str] = None
    output_language: Optional[str] = None
    max_debate_rounds: Optional[int] = None
    max_risk_discuss_rounds: Optional[int] = None
    google_thinking_level: Optional[str] = None
    openai_reasoning_effort: Optional[str] = None
    anthropic_effort: Optional[str] = None


class ApiKeyInfo(BaseModel):
    name: str
    is_set: bool
    updated_at: Optional[str] = None


class ApiKeyUpdate(BaseModel):
    name: str
    value: str


# --- WebSocket ---

class WSMessage(BaseModel):
    type: str
    agent: Optional[str] = None
    team: Optional[str] = None
    content: Optional[str] = None
    section: Optional[str] = None
    status: Optional[str] = None
    progress: Optional[float] = None
    decision: Optional[str] = None
    confidence: Optional[float] = None
    full_report: Optional[str] = None
    llm_calls: Optional[int] = None
    tool_calls: Optional[int] = None
    tokens_in: Optional[int] = None
    tokens_out: Optional[int] = None
    elapsed_seconds: Optional[float] = None
    message: Optional[str] = None
    recoverable: Optional[bool] = None
    timestamp: Optional[str] = None
```

- [ ] **Step 3: Commit**

```bash
git add server/utils/ server/api/schemas.py
git commit -m "feat(web): add crypto utility and Pydantic API schemas"
```

---

## Task 4: WebSocket Connection Manager

**Files:**
- Create: `server/api/websocket.py`

- [ ] **Step 1: Create server/api/websocket.py**

```python
import json
import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = {}

    async def connect(self, analysis_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        if analysis_id not in self._connections:
            self._connections[analysis_id] = []
        self._connections[analysis_id].append(websocket)
        logger.info("WS connected for analysis %s (total: %d)",
                     analysis_id, len(self._connections[analysis_id]))

    def disconnect(self, analysis_id: str, websocket: WebSocket) -> None:
        if analysis_id in self._connections:
            self._connections[analysis_id] = [
                ws for ws in self._connections[analysis_id] if ws is not websocket
            ]
            if not self._connections[analysis_id]:
                del self._connections[analysis_id]

    async def send_to_analysis(self, analysis_id: str, data: dict[str, Any]) -> None:
        if analysis_id not in self._connections:
            return
        message = json.dumps(data, default=str)
        dead = []
        for ws in self._connections[analysis_id]:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(analysis_id, ws)

    def has_listeners(self, analysis_id: str) -> bool:
        return analysis_id in self._connections and len(self._connections[analysis_id]) > 0


ws_manager = ConnectionManager()
```

- [ ] **Step 2: Commit**

```bash
git add server/api/websocket.py
git commit -m "feat(web): add WebSocket connection manager"
```

---

## Task 5: Stream Processor & Analysis Runner

**Files:**
- Create: `server/core/stream_processor.py`
- Create: `server/core/analysis_runner.py`

- [ ] **Step 1: Create server/core/stream_processor.py**

This file converts LangGraph stream chunks into WebSocket messages, mirroring the logic in `cli/main.py` lines ~1075-1148.

```python
import time
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import BaseMessage


REPORT_SECTIONS = {
    "market_report": "Market Analyst",
    "sentiment_report": "Sentiment Analyst",
    "news_report": "News Analyst",
    "fundamentals_report": "Fundamentals Analyst",
}

AGENT_TEAMS = {
    "market_report": "analysts",
    "sentiment_report": "analysts",
    "news_report": "analysts",
    "fundamentals_report": "analysts",
    "investment_debate_state": "researchers",
    "trader_investment_plan": "trader",
    "risk_debate_state": "risk",
    "final_trade_decision": "portfolio",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def process_chunk(chunk: dict[str, Any], seen_reports: set[str]) -> list[dict]:
    messages: list[dict] = []

    for section_key, agent_name in REPORT_SECTIONS.items():
        if section_key in chunk and chunk[section_key] and section_key not in seen_reports:
            seen_reports.add(section_key)
            messages.append({
                "type": "status_update",
                "agent": section_key.replace("_report", ""),
                "status": "complete",
                "timestamp": _now_iso(),
            })
            messages.append({
                "type": "report_section",
                "section": section_key,
                "content": chunk[section_key],
                "timestamp": _now_iso(),
            })

    if "investment_debate_state" in chunk:
        debate = chunk["investment_debate_state"]
        if isinstance(debate, dict):
            if debate.get("bull_history"):
                messages.append({
                    "type": "agent_message",
                    "agent": "bull_researcher",
                    "team": "researchers",
                    "content": debate["bull_history"][-1] if isinstance(debate["bull_history"], list) else str(debate["bull_history"]),
                    "timestamp": _now_iso(),
                })
            if debate.get("bear_history"):
                messages.append({
                    "type": "agent_message",
                    "agent": "bear_researcher",
                    "team": "researchers",
                    "content": debate["bear_history"][-1] if isinstance(debate["bear_history"], list) else str(debate["bear_history"]),
                    "timestamp": _now_iso(),
                })
            if debate.get("judge_decision"):
                messages.append({
                    "type": "report_section",
                    "section": "investment_debate",
                    "content": str(debate["judge_decision"]),
                    "timestamp": _now_iso(),
                })

    if "trader_investment_plan" in chunk and chunk["trader_investment_plan"]:
        messages.append({
            "type": "report_section",
            "section": "trader_plan",
            "content": chunk["trader_investment_plan"],
            "timestamp": _now_iso(),
        })
        messages.append({
            "type": "status_update",
            "agent": "trader",
            "status": "complete",
            "timestamp": _now_iso(),
        })

    if "risk_debate_state" in chunk:
        risk = chunk["risk_debate_state"]
        if isinstance(risk, dict) and risk.get("risk_debate_state"):
            messages.append({
                "type": "report_section",
                "section": "risk_assessment",
                "content": str(risk["risk_debate_state"]),
                "timestamp": _now_iso(),
            })

    if "final_trade_decision" in chunk and chunk["final_trade_decision"]:
        messages.append({
            "type": "report_section",
            "section": "final_decision",
            "content": chunk["final_trade_decision"],
            "timestamp": _now_iso(),
        })

    if "messages" in chunk:
        raw_messages = chunk["messages"]
        if isinstance(raw_messages, list):
            for msg in raw_messages:
                if isinstance(msg, BaseMessage) and msg.content:
                    sender = getattr(msg, "name", None) or msg.type
                    team = "system"
                    for key, t in AGENT_TEAMS.items():
                        if key in str(sender).lower():
                            team = t
                            break
                    messages.append({
                        "type": "agent_message",
                        "agent": sender,
                        "team": team,
                        "content": msg.content[:2000],
                        "timestamp": _now_iso(),
                    })

    return messages
```

- [ ] **Step 2: Create server/core/analysis_runner.py**

```python
import asyncio
import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Optional

from server.core.stream_processor import process_chunk

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=6)


def _build_config(analysis_data: dict, settings: dict, api_keys: dict) -> dict:
    from tradingagents.default_config import DEFAULT_CONFIG
    config = DEFAULT_CONFIG.copy()

    config["llm_provider"] = analysis_data.get("llm_provider") or settings.get("llm_provider", "openai")
    config["deep_think_llm"] = analysis_data.get("deep_think_llm") or settings.get("deep_think_llm", "gpt-5.4")
    config["quick_think_llm"] = analysis_data.get("quick_think_llm") or settings.get("quick_think_llm", "gpt-5.4-mini")
    config["backend_url"] = analysis_data.get("backend_url") or settings.get("backend_url", "https://api.openai.com/v1")
    config["output_language"] = analysis_data.get("output_language") or settings.get("output_language", "English")

    depth = analysis_data.get("research_depth", 1)
    config["max_debate_rounds"] = depth
    config["max_risk_discuss_rounds"] = depth

    for key in ("google_thinking_level", "openai_reasoning_effort", "anthropic_effort"):
        val = settings.get(key)
        if val:
            config[key] = val

    for key, value in api_keys.items():
        os.environ[key] = value

    return config


def _run_analysis_sync(
    ticker: str,
    analysis_date: str,
    analysts: list[str],
    config: dict,
    message_callback,
):
    from tradingagents.graph.trading_graph import TradingAgentsGraph
    from cli.stats_handler import StatsCallbackHandler

    stats_handler = StatsCallbackHandler()
    ta = TradingAgentsGraph(
        selected_analysts=analysts,
        debug=True,
        config=config,
        callbacks=[stats_handler],
    )

    init_state = ta.propagator.create_initial_state(ticker, analysis_date)
    args = ta.propagator.get_graph_args(callbacks=[stats_handler])

    seen_reports: set[str] = set()
    final_state = None
    start_time = time.time()

    for chunk in ta.graph.stream(init_state, **args):
        final_state = chunk
        ws_messages = process_chunk(chunk, seen_reports)
        for msg in ws_messages:
            message_callback(msg)

        elapsed = time.time() - start_time
        message_callback({
            "type": "stats_update",
            "llm_calls": stats_handler.llm_calls,
            "tool_calls": stats_handler.tool_calls,
            "tokens_in": stats_handler.tokens_in,
            "tokens_out": stats_handler.tokens_out,
            "elapsed_seconds": round(elapsed, 1),
        })

    if final_state and "final_trade_decision" in final_state:
        signal = ta.process_signal(final_state["final_trade_decision"])
    else:
        signal = "UNKNOWN"

    return final_state, signal


async def run_analysis(
    analysis_id: str,
    ticker: str,
    analysis_date: str,
    analysts: list[str],
    config: dict,
    on_message,
) -> tuple[Optional[dict], str]:
    loop = asyncio.get_event_loop()

    def sync_callback(msg: dict):
        asyncio.run_coroutine_threadsafe(on_message(analysis_id, msg), loop)

    final_state, signal = await loop.run_in_executor(
        _executor,
        _run_analysis_sync,
        ticker,
        analysis_date,
        analysts,
        config,
        sync_callback,
    )

    return final_state, signal
```

- [ ] **Step 3: Commit**

```bash
git add server/core/
git commit -m "feat(web): add stream processor and analysis runner"
```

---

## Task 6: Task Manager

**Files:**
- Create: `server/core/task_manager.py`

- [ ] **Step 1: Create server/core/task_manager.py**

```python
import asyncio
import json
import logging
import traceback
from datetime import datetime, timezone
from typing import Any

from server.api.websocket import ws_manager
from server.config import get_config
from server.core.analysis_runner import run_analysis, _build_config
from server.db.database import _session_factory
from server.db.models import Analysis
from server.db.repositories import AnalysisRepository, SettingsRepository, ApiKeyRepository
from server.utils.crypto import decrypt

logger = logging.getLogger(__name__)


class TaskManager:
    def __init__(self):
        self._running_tasks: dict[str, asyncio.Task] = {}
        self._cancel_events: dict[str, asyncio.Event] = {}

    @property
    def active_count(self) -> int:
        return len(self._running_tasks)

    def is_running(self, analysis_id: str) -> bool:
        return analysis_id in self._running_tasks

    async def submit(self, analysis_id: str) -> bool:
        cfg = get_config()
        if self.active_count >= cfg.max_concurrent_tasks:
            logger.warning("Max concurrent tasks reached (%d)", cfg.max_concurrent_tasks)
            return False

        cancel_event = asyncio.Event()
        self._cancel_events[analysis_id] = cancel_event
        task = asyncio.create_task(self._execute(analysis_id, cancel_event))
        self._running_tasks[analysis_id] = task
        task.add_done_callback(lambda _: self._cleanup(analysis_id))
        return True

    async def cancel(self, analysis_id: str) -> bool:
        if analysis_id not in self._running_tasks:
            return False
        self._cancel_events[analysis_id].set()
        self._running_tasks[analysis_id].cancel()
        return True

    def _cleanup(self, analysis_id: str):
        self._running_tasks.pop(analysis_id, None)
        self._cancel_events.pop(analysis_id, None)

    async def _execute(self, analysis_id: str, cancel_event: asyncio.Event):
        async with _session_factory() as session:
            repo = AnalysisRepository(session)
            settings_repo = SettingsRepository(session)
            apikey_repo = ApiKeyRepository(session)

            analysis = await repo.get_by_id(analysis_id)
            if not analysis:
                logger.error("Analysis %s not found", analysis_id)
                return

            await repo.update(analysis_id, status="running", started_at=datetime.now(timezone.utc))
            await ws_manager.send_to_analysis(analysis_id, {
                "type": "status_update", "agent": "system", "status": "running"
            })

            try:
                config_snapshot = json.loads(analysis.config_snapshot) if isinstance(analysis.config_snapshot, str) else analysis.config_snapshot
                settings = await settings_repo.get_all()

                raw_keys = {}
                for key_info in await apikey_repo.get_all_masked():
                    enc = await apikey_repo.get_encrypted(key_info["name"])
                    if enc:
                        raw_keys[key_info["name"]] = decrypt(enc)

                config = _build_config(config_snapshot, settings, raw_keys)
                analysts = config_snapshot.get("analysts", ["market", "social", "news", "fundamentals"])

                async def on_message(aid: str, msg: dict):
                    await ws_manager.send_to_analysis(aid, msg)

                final_state, signal = await asyncio.wait_for(
                    run_analysis(
                        analysis_id=analysis_id,
                        ticker=analysis.ticker,
                        analysis_date=analysis.analysis_date,
                        analysts=analysts,
                        config=config,
                        on_message=on_message,
                    ),
                    timeout=get_config().task_timeout_seconds,
                )

                reports = {}
                if final_state:
                    for key in ("market_report", "sentiment_report", "news_report",
                                "fundamentals_report", "investment_debate_state",
                                "trader_investment_plan", "risk_debate_state",
                                "final_trade_decision"):
                        if key in final_state and final_state[key]:
                            val = final_state[key]
                            reports[key] = val if isinstance(val, str) else json.dumps(val, default=str)

                await repo.update(
                    analysis_id,
                    status="completed",
                    decision=signal,
                    reports=reports,
                    completed_at=datetime.now(timezone.utc),
                )

                await ws_manager.send_to_analysis(analysis_id, {
                    "type": "final_result",
                    "decision": signal,
                    "full_report": reports.get("final_trade_decision", ""),
                })
                await ws_manager.send_to_analysis(analysis_id, {"type": "task_complete"})

            except asyncio.TimeoutError:
                await repo.update(analysis_id, status="failed", error_message="Task timed out",
                                  completed_at=datetime.now(timezone.utc))
                await ws_manager.send_to_analysis(analysis_id, {
                    "type": "error", "message": "Analysis timed out", "recoverable": False
                })
            except asyncio.CancelledError:
                await repo.update(analysis_id, status="cancelled",
                                  completed_at=datetime.now(timezone.utc))
                await ws_manager.send_to_analysis(analysis_id, {
                    "type": "error", "message": "Analysis cancelled", "recoverable": False
                })
            except Exception as e:
                logger.exception("Analysis %s failed", analysis_id)
                await repo.update(analysis_id, status="failed",
                                  error_message=traceback.format_exc()[:2000],
                                  completed_at=datetime.now(timezone.utc))
                await ws_manager.send_to_analysis(analysis_id, {
                    "type": "error", "message": str(e)[:500], "recoverable": False
                })


task_manager = TaskManager()
```

- [ ] **Step 2: Commit**

```bash
git add server/core/task_manager.py
git commit -m "feat(web): add async task manager with SQLite persistence"
```

---

## Task 7: REST API Routes

**Files:**
- Create: `server/api/routes/analyses.py`
- Create: `server/api/routes/settings.py`
- Create: `server/api/routes/models.py`
- Modify: `server/main.py` (register routers + WebSocket)

- [ ] **Step 1: Create server/api/routes/analyses.py**

```python
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from server.api.schemas import (
    AnalysisCreate, AnalysisResponse, AnalysisDetailResponse,
    AnalysisListResponse, StatsResponse,
)
from server.core.task_manager import task_manager
from server.db.database import get_session
from server.db.repositories import AnalysisRepository

router = APIRouter(prefix="/api/v1/analyses", tags=["analyses"])


def _analysis_to_response(a) -> dict:
    return {
        "id": a.id,
        "ticker": a.ticker,
        "analysis_date": a.analysis_date,
        "status": a.status,
        "decision": a.decision,
        "confidence": a.confidence,
        "config_snapshot": json.loads(a.config_snapshot) if isinstance(a.config_snapshot, str) else a.config_snapshot,
        "error_message": a.error_message,
        "created_at": a.created_at,
        "started_at": a.started_at,
        "completed_at": a.completed_at,
    }


@router.post("", response_model=AnalysisResponse, status_code=201)
async def create_analysis(body: AnalysisCreate, session: AsyncSession = Depends(get_session)):
    repo = AnalysisRepository(session)
    config_snapshot = {
        "analysts": body.analysts,
        "research_depth": body.research_depth,
    }
    for field in ("llm_provider", "deep_think_llm", "quick_think_llm", "backend_url", "output_language"):
        val = getattr(body, field)
        if val is not None:
            config_snapshot[field] = val

    analysis = await repo.create(
        ticker=body.ticker.upper(),
        analysis_date=body.analysis_date,
        config_snapshot=config_snapshot,
    )

    submitted = await task_manager.submit(analysis.id)
    if not submitted:
        await repo.update(analysis.id, status="pending")

    return AnalysisResponse(**_analysis_to_response(analysis))


@router.get("", response_model=AnalysisListResponse)
async def list_analyses(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    ticker: Optional[str] = None,
    status: Optional[str] = None,
    decision: Optional[str] = None,
    session: AsyncSession = Depends(get_session),
):
    repo = AnalysisRepository(session)
    items, total = await repo.list_analyses(page, per_page, ticker, status, decision)
    return AnalysisListResponse(
        items=[AnalysisResponse(**_analysis_to_response(a)) for a in items],
        total=total,
        page=page,
        per_page=per_page,
    )


@router.get("/stats", response_model=StatsResponse)
async def get_stats(session: AsyncSession = Depends(get_session)):
    repo = AnalysisRepository(session)
    return StatsResponse(**(await repo.get_stats()))


@router.get("/{analysis_id}", response_model=AnalysisDetailResponse)
async def get_analysis(analysis_id: str, session: AsyncSession = Depends(get_session)):
    repo = AnalysisRepository(session)
    analysis = await repo.get_by_id(analysis_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    data = _analysis_to_response(analysis)
    data["reports"] = json.loads(analysis.reports) if isinstance(analysis.reports, str) else analysis.reports
    data["full_state"] = json.loads(analysis.full_state) if isinstance(analysis.full_state, str) else analysis.full_state
    return AnalysisDetailResponse(**data)


@router.delete("/{analysis_id}", status_code=204)
async def delete_analysis(analysis_id: str, session: AsyncSession = Depends(get_session)):
    if task_manager.is_running(analysis_id):
        await task_manager.cancel(analysis_id)
    repo = AnalysisRepository(session)
    deleted = await repo.delete_analysis(analysis_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Analysis not found")


@router.post("/{analysis_id}/cancel")
async def cancel_analysis(analysis_id: str, session: AsyncSession = Depends(get_session)):
    repo = AnalysisRepository(session)
    analysis = await repo.get_by_id(analysis_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if analysis.status != "running":
        raise HTTPException(status_code=400, detail="Analysis is not running")
    cancelled = await task_manager.cancel(analysis_id)
    if not cancelled:
        raise HTTPException(status_code=400, detail="Failed to cancel")
    return {"id": analysis_id, "status": "cancelled"}
```

- [ ] **Step 2: Create server/api/routes/settings.py**

```python
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from server.api.schemas import SettingsResponse, SettingsUpdate, ApiKeyInfo, ApiKeyUpdate
from server.db.database import get_session
from server.db.repositories import SettingsRepository, ApiKeyRepository
from server.utils.crypto import encrypt

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])

VALID_API_KEYS = [
    "OPENAI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY",
    "XAI_API_KEY", "DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY",
    "ZHIPU_API_KEY", "OPENROUTER_API_KEY", "ALPHA_VANTAGE_API_KEY",
]


@router.get("", response_model=SettingsResponse)
async def get_settings(session: AsyncSession = Depends(get_session)):
    repo = SettingsRepository(session)
    all_settings = await repo.get_all()
    defaults = SettingsResponse()
    merged = defaults.model_dump()
    merged.update(all_settings)
    return SettingsResponse(**merged)


@router.put("", response_model=SettingsResponse)
async def update_settings(body: SettingsUpdate, session: AsyncSession = Depends(get_session)):
    repo = SettingsRepository(session)
    updates = body.model_dump(exclude_none=True)
    await repo.set_many(updates)
    return await get_settings(session)


@router.get("/api-keys", response_model=list[ApiKeyInfo])
async def get_api_keys(session: AsyncSession = Depends(get_session)):
    repo = ApiKeyRepository(session)
    return [ApiKeyInfo(**k) for k in await repo.get_all_masked()]


@router.put("/api-keys", status_code=204)
async def update_api_key(body: ApiKeyUpdate, session: AsyncSession = Depends(get_session)):
    if body.name not in VALID_API_KEYS:
        raise HTTPException(status_code=400, detail=f"Invalid key name. Must be one of: {VALID_API_KEYS}")
    repo = ApiKeyRepository(session)
    encrypted = encrypt(body.value)
    await repo.set_key(body.name, encrypted)


@router.delete("/api-keys/{name}", status_code=204)
async def delete_api_key(name: str, session: AsyncSession = Depends(get_session)):
    repo = ApiKeyRepository(session)
    deleted = await repo.delete_key(name)
    if not deleted:
        raise HTTPException(status_code=404, detail="Key not found")
```

- [ ] **Step 3: Create server/api/routes/models.py**

```python
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/models", tags=["models"])


PROVIDER_MODELS = {
    "openai": [
        {"id": "gpt-5.4", "name": "GPT-5.4"},
        {"id": "gpt-5.4-mini", "name": "GPT-5.4 Mini"},
        {"id": "gpt-5.4-turbo", "name": "GPT-5.4 Turbo"},
        {"id": "o3", "name": "o3"},
        {"id": "o4-mini", "name": "o4 Mini"},
    ],
    "google": [
        {"id": "gemini-3.1-pro", "name": "Gemini 3.1 Pro"},
        {"id": "gemini-3.1-flash", "name": "Gemini 3.1 Flash"},
    ],
    "anthropic": [
        {"id": "claude-4.6-opus", "name": "Claude 4.6 Opus"},
        {"id": "claude-4.6-sonnet", "name": "Claude 4.6 Sonnet"},
    ],
    "xai": [
        {"id": "grok-4", "name": "Grok 4"},
        {"id": "grok-4-mini", "name": "Grok 4 Mini"},
    ],
    "deepseek": [
        {"id": "deepseek-v4-flash", "name": "DeepSeek Chat"},
        {"id": "deepseek-v4-flash", "name": "DeepSeek Reasoner"},
    ],
    "ollama": [
        {"id": "llama3.3", "name": "Llama 3.3"},
        {"id": "qwen3", "name": "Qwen 3"},
        {"id": "mistral", "name": "Mistral"},
    ],
}


@router.get("/{provider}")
async def get_models(provider: str):
    try:
        from tradingagents.llm_clients.model_catalog import get_model_options
        models = get_model_options(provider)
        if models:
            return {"models": [{"id": m, "name": m} for m in models]}
    except Exception:
        pass
    return {"models": PROVIDER_MODELS.get(provider, [])}
```

- [ ] **Step 4: Update server/main.py to register routers and WebSocket**

Replace the entire `server/main.py` with:

```python
import uvicorn
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from server.config import get_config
from server.db.database import init_db, close_db
from server.utils.crypto import init_crypto
from server.api.routes import analyses, settings, models
from server.api.websocket import ws_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = get_config()
    init_crypto(cfg.encryption_key_path)
    await init_db(cfg.db_path)
    yield
    await close_db()


app = FastAPI(title="TradingAgents API", version="0.1.0", lifespan=lifespan)

cfg = get_config()
app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analyses.router)
app.include_router(settings.router)
app.include_router(models.router)


@app.websocket("/api/v1/ws/analyses/{analysis_id}")
async def websocket_analysis(websocket: WebSocket, analysis_id: str):
    await ws_manager.connect(analysis_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(analysis_id, websocket)


@app.get("/api/v1/health")
async def health():
    return {"status": "ok"}


def run():
    cfg = get_config()
    uvicorn.run("server.main:app", host=cfg.host, port=cfg.port, reload=True)


if __name__ == "__main__":
    run()
```

- [ ] **Step 5: Verify server starts and endpoints respond**

Run:
```bash
cd /Users/zhangqi.huang/GolandProjects/TradingAgents
python -m server.main &
sleep 3
curl -s http://localhost:8123/api/v1/health
kill %1
```

Expected: `{"status":"ok"}`

- [ ] **Step 6: Commit**

```bash
git add server/
git commit -m "feat(web): add REST API routes, WebSocket, and task manager integration"
```

---

## Task 8: Frontend Project Setup

**Files:**
- Create: `web/` (entire Vite + React + TypeScript scaffolding)

- [ ] **Step 1: Create Vite project**

```bash
cd /Users/zhangqi.huang/GolandProjects/TradingAgents
npm create vite@latest web -- --template react-ts
cd web
npm install
```

- [ ] **Step 2: Install dependencies**

```bash
cd /Users/zhangqi.huang/GolandProjects/TradingAgents/web
npm install react-router-dom zustand axios react-markdown remark-gfm echarts echarts-for-react lucide-react clsx tailwind-merge class-variance-authority
npm install -D tailwindcss @tailwindcss/vite
```

- [ ] **Step 3: Configure Vite with Tailwind and API proxy**

Replace `web/vite.config.ts` with:

```typescript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "path";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8123",
        changeOrigin: true,
      },
      "/api/v1/ws": {
        target: "ws://localhost:8123",
        ws: true,
      },
    },
  },
});
```

- [ ] **Step 4: Create web/src/globals.css with Dark Terminal theme**

```css
@import "tailwindcss";

@theme {
  --color-bg-primary: #0d1117;
  --color-bg-secondary: #161b22;
  --color-bg-tertiary: #21262d;
  --color-border: #30363d;
  --color-text-primary: #f0f6fc;
  --color-text-secondary: #8b949e;
  --color-text-muted: #484f58;
  --color-accent-blue: #58a6ff;
  --color-accent-green: #3fb950;
  --color-accent-red: #f85149;
  --color-accent-yellow: #d29922;
  --color-accent-purple: #bc8cff;
}

body {
  margin: 0;
  background-color: var(--color-bg-primary);
  color: var(--color-text-primary);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans",
    Helvetica, Arial, sans-serif;
}

* {
  box-sizing: border-box;
}

::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}
::-webkit-scrollbar-track {
  background: var(--color-bg-primary);
}
::-webkit-scrollbar-thumb {
  background: var(--color-bg-tertiary);
  border-radius: 4px;
}
::-webkit-scrollbar-thumb:hover {
  background: var(--color-border);
}
```

- [ ] **Step 5: Create web/src/lib/utils.ts (shadcn utility)**

```typescript
import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
```

- [ ] **Step 6: Verify dev server starts**

```bash
cd /Users/zhangqi.huang/GolandProjects/TradingAgents/web
npm run dev &
sleep 3
curl -s http://localhost:5173 | head -5
kill %1
```

Expected: HTML output from Vite dev server.

- [ ] **Step 7: Commit**

```bash
git add web/
git commit -m "feat(web): scaffold React + Vite frontend with Tailwind dark theme"
```

---

## Task 9: Frontend API Client & WebSocket Manager

**Files:**
- Create: `web/src/api/client.ts`
- Create: `web/src/api/analyses.ts`
- Create: `web/src/api/settings.ts`
- Create: `web/src/api/websocket.ts`
- Create: `web/src/types/index.ts`

- [ ] **Step 1: Create web/src/types/index.ts**

```typescript
export interface Analysis {
  id: string;
  ticker: string;
  analysis_date: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled";
  decision: string | null;
  confidence: number | null;
  config_snapshot: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface AnalysisDetail extends Analysis {
  reports: Record<string, string>;
  full_state: Record<string, unknown>;
}

export interface AnalysisCreate {
  ticker: string;
  analysis_date: string;
  analysts: string[];
  research_depth: number;
  llm_provider?: string;
  deep_think_llm?: string;
  quick_think_llm?: string;
  backend_url?: string;
  output_language?: string;
}

export interface AnalysisList {
  items: Analysis[];
  total: number;
  page: number;
  per_page: number;
}

export interface Stats {
  total: number;
  completed: number;
  running: number;
  success_rate: number;
}

export interface Settings {
  llm_provider: string;
  deep_think_llm: string;
  quick_think_llm: string;
  backend_url: string;
  output_language: string;
  max_debate_rounds: number;
  max_risk_discuss_rounds: number;
  google_thinking_level: string | null;
  openai_reasoning_effort: string | null;
  anthropic_effort: string | null;
}

export interface ApiKeyInfo {
  name: string;
  is_set: boolean;
  updated_at: string | null;
}

export interface WSMessage {
  type: string;
  agent?: string;
  team?: string;
  content?: string;
  section?: string;
  status?: string;
  progress?: number;
  decision?: string;
  confidence?: number;
  full_report?: string;
  llm_calls?: number;
  tool_calls?: number;
  tokens_in?: number;
  tokens_out?: number;
  elapsed_seconds?: number;
  message?: string;
  recoverable?: boolean;
  timestamp?: string;
}

export interface ModelInfo {
  id: string;
  name: string;
  description?: string;
}
```

- [ ] **Step 2: Create web/src/api/client.ts**

```typescript
import axios from "axios";

const client = axios.create({
  baseURL: "/api/v1",
  headers: { "Content-Type": "application/json" },
});

client.interceptors.response.use(
  (response) => response,
  (error) => {
    const message =
      error.response?.data?.detail || error.message || "Request failed";
    console.error("[API Error]", message);
    return Promise.reject(new Error(message));
  },
);

export default client;
```

- [ ] **Step 3: Create web/src/api/analyses.ts**

```typescript
import client from "./client";
import type { Analysis, AnalysisCreate, AnalysisDetail, AnalysisList, Stats } from "@/types";

export async function createAnalysis(data: AnalysisCreate): Promise<Analysis> {
  const res = await client.post("/analyses", data);
  return res.data;
}

export async function listAnalyses(params: {
  page?: number;
  per_page?: number;
  ticker?: string;
  status?: string;
  decision?: string;
}): Promise<AnalysisList> {
  const res = await client.get("/analyses", { params });
  return res.data;
}

export async function getAnalysis(id: string): Promise<AnalysisDetail> {
  const res = await client.get(`/analyses/${id}`);
  return res.data;
}

export async function deleteAnalysis(id: string): Promise<void> {
  await client.delete(`/analyses/${id}`);
}

export async function cancelAnalysis(id: string): Promise<void> {
  await client.post(`/analyses/${id}/cancel`);
}

export async function getStats(): Promise<Stats> {
  const res = await client.get("/analyses/stats");
  return res.data;
}
```

- [ ] **Step 4: Create web/src/api/settings.ts**

```typescript
import client from "./client";
import type { Settings, ApiKeyInfo, ModelInfo } from "@/types";

export async function getSettings(): Promise<Settings> {
  const res = await client.get("/settings");
  return res.data;
}

export async function updateSettings(data: Partial<Settings>): Promise<Settings> {
  const res = await client.put("/settings", data);
  return res.data;
}

export async function getApiKeys(): Promise<ApiKeyInfo[]> {
  const res = await client.get("/settings/api-keys");
  return res.data;
}

export async function updateApiKey(name: string, value: string): Promise<void> {
  await client.put("/settings/api-keys", { name, value });
}

export async function deleteApiKey(name: string): Promise<void> {
  await client.delete(`/settings/api-keys/${name}`);
}

export async function getModels(provider: string): Promise<ModelInfo[]> {
  const res = await client.get(`/models/${provider}`);
  return res.data.models;
}
```

- [ ] **Step 5: Create web/src/api/websocket.ts**

```typescript
import type { WSMessage } from "@/types";

type MessageHandler = (msg: WSMessage) => void;

export class AnalysisWebSocket {
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;
  private handlers: MessageHandler[] = [];
  private analysisId: string;

  constructor(analysisId: string) {
    this.analysisId = analysisId;
  }

  connect(): void {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocol}//${window.location.host}/api/v1/ws/analyses/${this.analysisId}`;
    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      this.reconnectAttempts = 0;
    };

    this.ws.onmessage = (event) => {
      try {
        const msg: WSMessage = JSON.parse(event.data);
        this.handlers.forEach((h) => h(msg));
      } catch {
        console.error("Failed to parse WS message", event.data);
      }
    };

    this.ws.onclose = () => {
      if (this.reconnectAttempts < this.maxReconnectAttempts) {
        const delay = Math.min(1000 * 2 ** this.reconnectAttempts, 30000);
        this.reconnectTimer = setTimeout(() => {
          this.reconnectAttempts++;
          this.connect();
        }, delay);
      }
    };

    this.ws.onerror = () => {
      this.ws?.close();
    };
  }

  onMessage(handler: MessageHandler): () => void {
    this.handlers.push(handler);
    return () => {
      this.handlers = this.handlers.filter((h) => h !== handler);
    };
  }

  disconnect(): void {
    this.maxReconnectAttempts = 0;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.ws?.close();
    this.ws = null;
    this.handlers = [];
  }
}
```

- [ ] **Step 6: Commit**

```bash
git add web/src/types/ web/src/api/ web/src/lib/
git commit -m "feat(web): add API client, WebSocket manager, and TypeScript types"
```

---

## Task 10: Zustand Stores

**Files:**
- Create: `web/src/stores/analysisStore.ts`
- Create: `web/src/stores/settingsStore.ts`

- [ ] **Step 1: Create web/src/stores/analysisStore.ts**

```typescript
import { create } from "zustand";
import type { Analysis, Stats, WSMessage } from "@/types";

interface AgentMessage {
  id: string;
  type: string;
  agent: string;
  team: string;
  content: string;
  timestamp: string;
}

interface AgentStatus {
  agent: string;
  status: "pending" | "running" | "complete";
}

interface RunStats {
  llm_calls: number;
  tool_calls: number;
  tokens_in: number;
  tokens_out: number;
  elapsed_seconds: number;
}

interface ReportSections {
  [key: string]: string;
}

interface AnalysisStore {
  analyses: Analysis[];
  stats: Stats | null;
  activeAnalysisId: string | null;
  messages: AgentMessage[];
  agentStatuses: AgentStatus[];
  reportSections: ReportSections;
  runStats: RunStats;
  finalDecision: string | null;

  setAnalyses: (analyses: Analysis[]) => void;
  setStats: (stats: Stats) => void;
  setActiveAnalysis: (id: string | null) => void;
  addAnalysis: (analysis: Analysis) => void;
  removeAnalysis: (id: string) => void;
  updateAnalysis: (id: string, updates: Partial<Analysis>) => void;
  handleWSMessage: (msg: WSMessage) => void;
  resetStream: () => void;
}

let msgCounter = 0;

export const useAnalysisStore = create<AnalysisStore>((set, get) => ({
  analyses: [],
  stats: null,
  activeAnalysisId: null,
  messages: [],
  agentStatuses: [
    { agent: "market", status: "pending" },
    { agent: "sentiment", status: "pending" },
    { agent: "news", status: "pending" },
    { agent: "fundamentals", status: "pending" },
    { agent: "bull_researcher", status: "pending" },
    { agent: "bear_researcher", status: "pending" },
    { agent: "trader", status: "pending" },
    { agent: "risk", status: "pending" },
    { agent: "portfolio", status: "pending" },
  ],
  reportSections: {},
  runStats: { llm_calls: 0, tool_calls: 0, tokens_in: 0, tokens_out: 0, elapsed_seconds: 0 },
  finalDecision: null,

  setAnalyses: (analyses) => set({ analyses }),
  setStats: (stats) => set({ stats }),
  setActiveAnalysis: (id) => set({ activeAnalysisId: id }),
  addAnalysis: (analysis) =>
    set((state) => ({ analyses: [analysis, ...state.analyses] })),
  removeAnalysis: (id) =>
    set((state) => ({ analyses: state.analyses.filter((a) => a.id !== id) })),
  updateAnalysis: (id, updates) =>
    set((state) => ({
      analyses: state.analyses.map((a) =>
        a.id === id ? { ...a, ...updates } : a,
      ),
    })),

  handleWSMessage: (msg) => {
    switch (msg.type) {
      case "agent_message":
        set((state) => ({
          messages: [
            ...state.messages,
            {
              id: `msg-${msgCounter++}`,
              type: msg.type,
              agent: msg.agent || "unknown",
              team: msg.team || "system",
              content: msg.content || "",
              timestamp: msg.timestamp || new Date().toISOString(),
            },
          ],
        }));
        break;

      case "status_update":
        set((state) => ({
          agentStatuses: state.agentStatuses.map((s) =>
            s.agent === msg.agent
              ? { ...s, status: (msg.status as AgentStatus["status"]) || s.status }
              : s,
          ),
        }));
        break;

      case "report_section":
        set((state) => ({
          reportSections: {
            ...state.reportSections,
            [msg.section || "unknown"]: msg.content || "",
          },
        }));
        break;

      case "stats_update":
        set({
          runStats: {
            llm_calls: msg.llm_calls || 0,
            tool_calls: msg.tool_calls || 0,
            tokens_in: msg.tokens_in || 0,
            tokens_out: msg.tokens_out || 0,
            elapsed_seconds: msg.elapsed_seconds || 0,
          },
        });
        break;

      case "final_result":
        set({ finalDecision: msg.decision || null });
        break;

      case "task_complete":
        if (get().activeAnalysisId) {
          get().updateAnalysis(get().activeAnalysisId!, { status: "completed" });
        }
        break;

      case "error":
        set((state) => ({
          messages: [
            ...state.messages,
            {
              id: `msg-${msgCounter++}`,
              type: "error",
              agent: "system",
              team: "system",
              content: msg.message || "Unknown error",
              timestamp: new Date().toISOString(),
            },
          ],
        }));
        break;
    }
  },

  resetStream: () =>
    set({
      messages: [],
      agentStatuses: [
        { agent: "market", status: "pending" },
        { agent: "sentiment", status: "pending" },
        { agent: "news", status: "pending" },
        { agent: "fundamentals", status: "pending" },
        { agent: "bull_researcher", status: "pending" },
        { agent: "bear_researcher", status: "pending" },
        { agent: "trader", status: "pending" },
        { agent: "risk", status: "pending" },
        { agent: "portfolio", status: "pending" },
      ],
      reportSections: {},
      runStats: { llm_calls: 0, tool_calls: 0, tokens_in: 0, tokens_out: 0, elapsed_seconds: 0 },
      finalDecision: null,
    }),
}));
```

- [ ] **Step 2: Create web/src/stores/settingsStore.ts**

```typescript
import { create } from "zustand";
import type { Settings, ApiKeyInfo } from "@/types";
import * as settingsApi from "@/api/settings";

interface SettingsStore {
  settings: Settings | null;
  apiKeys: ApiKeyInfo[];
  loading: boolean;

  fetchSettings: () => Promise<void>;
  updateSettings: (data: Partial<Settings>) => Promise<void>;
  fetchApiKeys: () => Promise<void>;
  updateApiKey: (name: string, value: string) => Promise<void>;
  deleteApiKey: (name: string) => Promise<void>;
}

export const useSettingsStore = create<SettingsStore>((set) => ({
  settings: null,
  apiKeys: [],
  loading: false,

  fetchSettings: async () => {
    set({ loading: true });
    try {
      const settings = await settingsApi.getSettings();
      set({ settings });
    } finally {
      set({ loading: false });
    }
  },

  updateSettings: async (data) => {
    const settings = await settingsApi.updateSettings(data);
    set({ settings });
  },

  fetchApiKeys: async () => {
    const apiKeys = await settingsApi.getApiKeys();
    set({ apiKeys });
  },

  updateApiKey: async (name, value) => {
    await settingsApi.updateApiKey(name, value);
    const apiKeys = await settingsApi.getApiKeys();
    set({ apiKeys });
  },

  deleteApiKey: async (name) => {
    await settingsApi.deleteApiKey(name);
    const apiKeys = await settingsApi.getApiKeys();
    set({ apiKeys });
  },
}));
```

- [ ] **Step 3: Commit**

```bash
git add web/src/stores/
git commit -m "feat(web): add Zustand stores for analysis and settings state"
```

---

## Task 11: Layout Components

**Files:**
- Create: `web/src/components/layout/AppShell.tsx`
- Create: `web/src/components/layout/IconSidebar.tsx`
- Create: `web/src/components/layout/ContextPanel.tsx`

- [ ] **Step 1: Create web/src/components/layout/IconSidebar.tsx**

```tsx
import { LayoutDashboard, PlusCircle, History, Settings } from "lucide-react";
import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";

const navItems = [
  { to: "/", icon: LayoutDashboard, label: "Dashboard" },
  { to: "/new", icon: PlusCircle, label: "New Analysis" },
  { to: "/history", icon: History, label: "History" },
  { to: "/settings", icon: Settings, label: "Settings" },
];

export function IconSidebar() {
  return (
    <nav className="w-14 shrink-0 bg-[#010409] border-r border-[var(--color-border)] flex flex-col items-center py-3 gap-2">
      <div className="w-8 h-8 rounded-lg bg-[var(--color-accent-blue)] flex items-center justify-center text-white font-bold text-sm mb-4">
        T
      </div>
      {navItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          title={item.label}
          className={({ isActive }) =>
            cn(
              "w-10 h-10 rounded-lg flex items-center justify-center transition-colors",
              isActive
                ? "bg-[var(--color-bg-tertiary)] text-[var(--color-text-primary)]"
                : "text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-secondary)]",
            )
          }
        >
          <item.icon size={20} />
        </NavLink>
      ))}
    </nav>
  );
}
```

- [ ] **Step 2: Create web/src/components/layout/ContextPanel.tsx**

```tsx
import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

interface ContextPanelProps {
  title: string;
  children: React.ReactNode;
}

export function ContextPanel({ title, children }: ContextPanelProps) {
  const [collapsed, setCollapsed] = useState(false);

  return (
    <aside
      className={cn(
        "shrink-0 bg-[var(--color-bg-primary)] border-r border-[var(--color-border)] transition-all duration-200 flex flex-col",
        collapsed ? "w-0 overflow-hidden" : "w-60",
      )}
    >
      <div className="flex items-center justify-between px-4 h-12 border-b border-[var(--color-border)]">
        <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-secondary)]">
          {title}
        </span>
        <button
          onClick={() => setCollapsed(!collapsed)}
          className="text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]"
        >
          {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>
      </div>
      <div className="flex-1 overflow-y-auto p-3 space-y-2">{children}</div>
    </aside>
  );
}
```

- [ ] **Step 3: Create web/src/components/layout/AppShell.tsx**

```tsx
import { Outlet } from "react-router-dom";
import { IconSidebar } from "./IconSidebar";

export function AppShell() {
  return (
    <div className="h-screen flex bg-[var(--color-bg-primary)]">
      <IconSidebar />
      <main className="flex-1 flex overflow-hidden">
        <Outlet />
      </main>
    </div>
  );
}
```

- [ ] **Step 4: Commit**

```bash
git add web/src/components/layout/
git commit -m "feat(web): add AppShell layout with IconSidebar and ContextPanel"
```

---

## Task 12: Analysis Stream Components

**Files:**
- Create: `web/src/components/analysis/MessageStream.tsx`
- Create: `web/src/components/analysis/AgentStatusPanel.tsx`
- Create: `web/src/components/analysis/StatsBar.tsx`
- Create: `web/src/components/analysis/ReportViewer.tsx`
- Create: `web/src/hooks/useWebSocket.ts`

- [ ] **Step 1: Create web/src/hooks/useWebSocket.ts**

```tsx
import { useEffect, useRef } from "react";
import { AnalysisWebSocket } from "@/api/websocket";
import { useAnalysisStore } from "@/stores/analysisStore";

export function useAnalysisWebSocket(analysisId: string | null) {
  const wsRef = useRef<AnalysisWebSocket | null>(null);
  const handleWSMessage = useAnalysisStore((s) => s.handleWSMessage);

  useEffect(() => {
    if (!analysisId) return;

    const ws = new AnalysisWebSocket(analysisId);
    wsRef.current = ws;
    ws.onMessage(handleWSMessage);
    ws.connect();

    return () => {
      ws.disconnect();
      wsRef.current = null;
    };
  }, [analysisId, handleWSMessage]);

  return wsRef;
}
```

- [ ] **Step 2: Create web/src/components/analysis/MessageStream.tsx**

```tsx
import { useEffect, useRef } from "react";
import { useAnalysisStore } from "@/stores/analysisStore";
import { cn } from "@/lib/utils";

const TEAM_COLORS: Record<string, string> = {
  analysts: "border-l-[var(--color-accent-blue)]",
  researchers: "border-l-[var(--color-accent-purple)]",
  trader: "border-l-[var(--color-accent-green)]",
  risk: "border-l-[var(--color-accent-yellow)]",
  portfolio: "border-l-[var(--color-accent-red)]",
  system: "border-l-[var(--color-text-muted)]",
};

export function MessageStream() {
  const messages = useAnalysisStore((s) => s.messages);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  if (messages.length === 0) {
    return (
      <div className="flex-1 flex items-center justify-center text-[var(--color-text-muted)]">
        Waiting for agent messages...
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-3">
      {messages.map((msg) => (
        <div
          key={msg.id}
          className={cn(
            "border-l-2 pl-3 py-2",
            TEAM_COLORS[msg.team] || TEAM_COLORS.system,
          )}
        >
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-semibold text-[var(--color-accent-blue)]">
              {msg.agent}
            </span>
            <span className="text-xs text-[var(--color-text-muted)]">
              {new Date(msg.timestamp).toLocaleTimeString()}
            </span>
          </div>
          <p className="text-sm text-[var(--color-text-secondary)] whitespace-pre-wrap leading-relaxed">
            {msg.content.length > 500
              ? msg.content.slice(0, 500) + "..."
              : msg.content}
          </p>
        </div>
      ))}
      <div ref={bottomRef} />
    </div>
  );
}
```

- [ ] **Step 3: Create web/src/components/analysis/AgentStatusPanel.tsx**

```tsx
import { useAnalysisStore } from "@/stores/analysisStore";
import { cn } from "@/lib/utils";

const AGENT_LABELS: Record<string, string> = {
  market: "Market Analyst",
  sentiment: "Sentiment Analyst",
  news: "News Analyst",
  fundamentals: "Fundamentals Analyst",
  bull_researcher: "Bull Researcher",
  bear_researcher: "Bear Researcher",
  trader: "Trader",
  risk: "Risk Manager",
  portfolio: "Portfolio Manager",
};

const STATUS_STYLES = {
  pending: "bg-[var(--color-text-muted)]",
  running: "bg-[var(--color-accent-blue)] animate-pulse",
  complete: "bg-[var(--color-accent-green)]",
};

export function AgentStatusPanel() {
  const agentStatuses = useAnalysisStore((s) => s.agentStatuses);

  return (
    <div className="space-y-2">
      <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-secondary)] mb-3">
        Agent Status
      </h3>
      {agentStatuses.map((agent) => (
        <div
          key={agent.agent}
          className="flex items-center gap-3 px-3 py-2 rounded-md bg-[var(--color-bg-secondary)] border border-[var(--color-border)]"
        >
          <div
            className={cn("w-2 h-2 rounded-full", STATUS_STYLES[agent.status])}
          />
          <span
            className={cn(
              "text-sm flex-1",
              agent.status === "complete"
                ? "text-[var(--color-text-primary)]"
                : "text-[var(--color-text-secondary)]",
            )}
          >
            {AGENT_LABELS[agent.agent] || agent.agent}
          </span>
          <span className="text-xs text-[var(--color-text-muted)] capitalize">
            {agent.status}
          </span>
        </div>
      ))}
    </div>
  );
}
```

- [ ] **Step 4: Create web/src/components/analysis/StatsBar.tsx**

```tsx
import { useAnalysisStore } from "@/stores/analysisStore";
import { Brain, Wrench, ArrowDownToLine, ArrowUpFromLine, Clock } from "lucide-react";

export function StatsBar() {
  const stats = useAnalysisStore((s) => s.runStats);

  const items = [
    { icon: Brain, label: "LLM Calls", value: stats.llm_calls },
    { icon: Wrench, label: "Tool Calls", value: stats.tool_calls },
    { icon: ArrowDownToLine, label: "Tokens In", value: stats.tokens_in.toLocaleString() },
    { icon: ArrowUpFromLine, label: "Tokens Out", value: stats.tokens_out.toLocaleString() },
    { icon: Clock, label: "Elapsed", value: `${stats.elapsed_seconds}s` },
  ];

  return (
    <div className="flex items-center gap-4 px-4 py-2 bg-[var(--color-bg-secondary)] border-t border-[var(--color-border)] text-xs text-[var(--color-text-muted)]">
      {items.map((item) => (
        <div key={item.label} className="flex items-center gap-1.5">
          <item.icon size={12} />
          <span>{item.label}:</span>
          <span className="text-[var(--color-text-secondary)] font-mono">{item.value}</span>
        </div>
      ))}
    </div>
  );
}
```

- [ ] **Step 5: Create web/src/components/analysis/ReportViewer.tsx**

```tsx
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

interface ReportViewerProps {
  content: string;
  title?: string;
}

export function ReportViewer({ content, title }: ReportViewerProps) {
  return (
    <div className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg overflow-hidden">
      {title && (
        <div className="px-4 py-2 border-b border-[var(--color-border)]">
          <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
            {title}
          </h3>
        </div>
      )}
      <div className="p-4 prose prose-invert prose-sm max-w-none [&_h1]:text-lg [&_h2]:text-base [&_h3]:text-sm [&_p]:text-[var(--color-text-secondary)] [&_li]:text-[var(--color-text-secondary)] [&_strong]:text-[var(--color-text-primary)] [&_table]:text-xs [&_th]:text-left [&_th]:p-2 [&_td]:p-2 [&_tr]:border-b [&_tr]:border-[var(--color-border)]">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
      </div>
    </div>
  );
}
```

- [ ] **Step 6: Commit**

```bash
git add web/src/components/analysis/ web/src/hooks/
git commit -m "feat(web): add analysis stream components (messages, agent status, stats, report)"
```

---

## Task 13: Pages — Dashboard, New Analysis, History, AnalysisDetail, Settings

**Files:**
- Create: `web/src/pages/Dashboard.tsx`
- Create: `web/src/pages/NewAnalysis.tsx`
- Create: `web/src/pages/History.tsx`
- Create: `web/src/pages/AnalysisDetail.tsx`
- Create: `web/src/pages/Settings.tsx`

- [ ] **Step 1: Create web/src/pages/Dashboard.tsx**

```tsx
import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Activity, CheckCircle, BarChart3 } from "lucide-react";
import { ContextPanel } from "@/components/layout/ContextPanel";
import { MessageStream } from "@/components/analysis/MessageStream";
import { AgentStatusPanel } from "@/components/analysis/AgentStatusPanel";
import { StatsBar } from "@/components/analysis/StatsBar";
import { useAnalysisStore } from "@/stores/analysisStore";
import { useAnalysisWebSocket } from "@/hooks/useWebSocket";
import * as api from "@/api/analyses";
import { cn } from "@/lib/utils";

export default function Dashboard() {
  const navigate = useNavigate();
  const { analyses, stats, activeAnalysisId, setAnalyses, setStats, setActiveAnalysis, resetStream } =
    useAnalysisStore();

  useAnalysisWebSocket(activeAnalysisId);

  useEffect(() => {
    api.getStats().then(setStats);
    api.listAnalyses({ per_page: 10 }).then((res) => {
      setAnalyses(res.items);
      const running = res.items.find((a) => a.status === "running");
      if (running && !activeAnalysisId) {
        resetStream();
        setActiveAnalysis(running.id);
      }
    });
  }, []);

  const runningTasks = analyses.filter((a) => a.status === "running" || a.status === "pending");
  const recentCompleted = analyses.filter((a) => a.status === "completed").slice(0, 5);

  const statCards = [
    { label: "Active Tasks", value: stats?.running || 0, icon: Activity, color: "text-[var(--color-accent-blue)]" },
    { label: "Completed", value: stats?.completed || 0, icon: CheckCircle, color: "text-[var(--color-accent-green)]" },
    { label: "Success Rate", value: `${((stats?.success_rate || 0) * 100).toFixed(0)}%`, icon: BarChart3, color: "text-[var(--color-accent-purple)]" },
  ];

  return (
    <>
      <ContextPanel title="Running Tasks">
        {runningTasks.length === 0 ? (
          <p className="text-xs text-[var(--color-text-muted)] p-2">No active tasks</p>
        ) : (
          runningTasks.map((task) => (
            <button
              key={task.id}
              onClick={() => { resetStream(); setActiveAnalysis(task.id); }}
              className={cn(
                "w-full text-left p-3 rounded-md border transition-colors",
                task.id === activeAnalysisId
                  ? "bg-[var(--color-bg-secondary)] border-[var(--color-accent-blue)]"
                  : "bg-[var(--color-bg-secondary)] border-[var(--color-border)] hover:border-[var(--color-text-muted)]",
              )}
            >
              <div className="text-sm font-semibold text-[var(--color-text-primary)]">{task.ticker}</div>
              <div className="text-xs text-[var(--color-text-muted)]">{task.analysis_date}</div>
            </button>
          ))
        )}
      </ContextPanel>

      <div className="flex-1 flex flex-col overflow-hidden">
        <div className="grid grid-cols-3 gap-4 p-4">
          {statCards.map((card) => (
            <div key={card.label} className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-4">
              <div className="flex items-center gap-2 mb-2">
                <card.icon size={16} className={card.color} />
                <span className="text-xs text-[var(--color-text-muted)] uppercase tracking-wider">{card.label}</span>
              </div>
              <div className="text-2xl font-bold text-[var(--color-text-primary)]">{card.value}</div>
            </div>
          ))}
        </div>

        {activeAnalysisId ? (
          <div className="flex-1 flex overflow-hidden border-t border-[var(--color-border)]">
            <div className="flex-[6] flex flex-col border-r border-[var(--color-border)]">
              <MessageStream />
              <StatsBar />
            </div>
            <div className="flex-[4] overflow-y-auto p-4">
              <AgentStatusPanel />
            </div>
          </div>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center gap-4">
            <p className="text-[var(--color-text-muted)]">No active analysis. Start a new one!</p>
            <button
              onClick={() => navigate("/new")}
              className="px-4 py-2 bg-[var(--color-accent-blue)] text-white rounded-lg hover:opacity-90 transition-opacity"
            >
              New Analysis
            </button>
          </div>
        )}

        {recentCompleted.length > 0 && !activeAnalysisId && (
          <div className="p-4 border-t border-[var(--color-border)]">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-secondary)] mb-3">
              Recent Analyses
            </h3>
            <div className="grid grid-cols-5 gap-3">
              {recentCompleted.map((a) => (
                <button
                  key={a.id}
                  onClick={() => navigate(`/history/${a.id}`)}
                  className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-3 text-left hover:border-[var(--color-text-muted)] transition-colors"
                >
                  <div className="text-sm font-semibold text-[var(--color-text-primary)]">{a.ticker}</div>
                  <div className="text-xs text-[var(--color-text-muted)]">{a.analysis_date}</div>
                  <span className={cn(
                    "inline-block mt-2 text-xs font-semibold px-2 py-0.5 rounded",
                    a.decision === "BUY" || a.decision === "OVERWEIGHT" ? "bg-[var(--color-accent-green)]/20 text-[var(--color-accent-green)]" :
                    a.decision === "SELL" || a.decision === "UNDERWEIGHT" ? "bg-[var(--color-accent-red)]/20 text-[var(--color-accent-red)]" :
                    "bg-[var(--color-accent-yellow)]/20 text-[var(--color-accent-yellow)]",
                  )}>
                    {a.decision || "—"}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </>
  );
}
```

- [ ] **Step 2: Create web/src/pages/NewAnalysis.tsx**

```tsx
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ContextPanel } from "@/components/layout/ContextPanel";
import { useAnalysisStore } from "@/stores/analysisStore";
import * as api from "@/api/analyses";
import { cn } from "@/lib/utils";

const POPULAR_TICKERS = ["SPY", "NVDA", "AAPL", "TSLA", "MSFT", "GOOGL", "AMZN", "META"];
const ANALYSTS = [
  { id: "market", label: "Market (Technical)" },
  { id: "social", label: "Social (Sentiment)" },
  { id: "news", label: "News" },
  { id: "fundamentals", label: "Fundamentals" },
];
const DEPTHS = [
  { value: 1, label: "Quick", desc: "1 debate round" },
  { value: 3, label: "Standard", desc: "3 debate rounds" },
  { value: 5, label: "Deep", desc: "5 debate rounds" },
];

export default function NewAnalysis() {
  const navigate = useNavigate();
  const { addAnalysis, setActiveAnalysis, resetStream } = useAnalysisStore();
  const [step, setStep] = useState(0);
  const [ticker, setTicker] = useState("");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [analysts, setAnalysts] = useState<string[]>(["market", "social", "news", "fundamentals"]);
  const [depth, setDepth] = useState(1);
  const [submitting, setSubmitting] = useState(false);

  const toggleAnalyst = (id: string) => {
    setAnalysts((prev) =>
      prev.includes(id) ? prev.filter((a) => a !== id) : [...prev, id],
    );
  };

  const handleSubmit = async () => {
    setSubmitting(true);
    try {
      const analysis = await api.createAnalysis({
        ticker,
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

  const steps = ["Target", "Analysts", "Configuration", "Confirm"];

  return (
    <>
      <ContextPanel title="Steps">
        {steps.map((s, i) => (
          <button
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
          <h1 className="text-xl font-bold text-[var(--color-text-primary)]">New Analysis</h1>

          {step === 0 && (
            <div className="space-y-4">
              <div>
                <label className="block text-sm text-[var(--color-text-secondary)] mb-2">Ticker Symbol</label>
                <input
                  value={ticker}
                  onChange={(e) => setTicker(e.target.value.toUpperCase())}
                  placeholder="e.g. NVDA"
                  className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:border-[var(--color-accent-blue)]"
                />
                <div className="flex flex-wrap gap-2 mt-2">
                  {POPULAR_TICKERS.map((t) => (
                    <button
                      key={t}
                      onClick={() => setTicker(t)}
                      className={cn(
                        "px-2 py-1 text-xs rounded border transition-colors",
                        ticker === t ? "border-[var(--color-accent-blue)] text-[var(--color-accent-blue)]" :
                        "border-[var(--color-border)] text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]",
                      )}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <label className="block text-sm text-[var(--color-text-secondary)] mb-2">Analysis Date</label>
                <input
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  max={new Date().toISOString().slice(0, 10)}
                  className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] focus:outline-none focus:border-[var(--color-accent-blue)] [color-scheme:dark]"
                />
              </div>
              <button
                onClick={() => setStep(1)}
                disabled={!ticker}
                className="w-full py-2 bg-[var(--color-accent-blue)] text-white rounded-lg disabled:opacity-40"
              >
                Next
              </button>
            </div>
          )}

          {step === 1 && (
            <div className="space-y-4">
              <label className="block text-sm text-[var(--color-text-secondary)]">Select Analysts</label>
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
                <button onClick={() => setStep(0)} className="flex-1 py-2 border border-[var(--color-border)] text-[var(--color-text-secondary)] rounded-lg">Back</button>
                <button onClick={() => setStep(2)} disabled={analysts.length === 0} className="flex-1 py-2 bg-[var(--color-accent-blue)] text-white rounded-lg disabled:opacity-40">Next</button>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <label className="block text-sm text-[var(--color-text-secondary)]">Research Depth</label>
              <div className="grid grid-cols-3 gap-3">
                {DEPTHS.map((d) => (
                  <button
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
                <button onClick={() => setStep(1)} className="flex-1 py-2 border border-[var(--color-border)] text-[var(--color-text-secondary)] rounded-lg">Back</button>
                <button onClick={() => setStep(3)} className="flex-1 py-2 bg-[var(--color-accent-blue)] text-white rounded-lg">Next</button>
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <div className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Ticker</span>
                  <span className="text-[var(--color-text-primary)] font-semibold">{ticker}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Date</span>
                  <span className="text-[var(--color-text-primary)]">{date}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Analysts</span>
                  <span className="text-[var(--color-text-primary)]">{analysts.join(", ")}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-[var(--color-text-muted)]">Depth</span>
                  <span className="text-[var(--color-text-primary)]">{DEPTHS.find((d) => d.value === depth)?.label}</span>
                </div>
              </div>
              <div className="flex gap-3">
                <button onClick={() => setStep(2)} className="flex-1 py-2 border border-[var(--color-border)] text-[var(--color-text-secondary)] rounded-lg">Back</button>
                <button onClick={handleSubmit} disabled={submitting} className="flex-1 py-2 bg-[var(--color-accent-green)] text-white rounded-lg disabled:opacity-60">
                  {submitting ? "Starting..." : "Start Analysis"}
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

- [ ] **Step 3: Create web/src/pages/History.tsx**

```tsx
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Trash2, Search } from "lucide-react";
import { ContextPanel } from "@/components/layout/ContextPanel";
import * as api from "@/api/analyses";
import type { Analysis } from "@/types";
import { cn } from "@/lib/utils";

const DECISION_COLORS: Record<string, string> = {
  BUY: "bg-[var(--color-accent-green)]/20 text-[var(--color-accent-green)]",
  OVERWEIGHT: "bg-[var(--color-accent-green)]/20 text-[var(--color-accent-green)]",
  SELL: "bg-[var(--color-accent-red)]/20 text-[var(--color-accent-red)]",
  UNDERWEIGHT: "bg-[var(--color-accent-red)]/20 text-[var(--color-accent-red)]",
  HOLD: "bg-[var(--color-accent-yellow)]/20 text-[var(--color-accent-yellow)]",
};

export default function History() {
  const navigate = useNavigate();
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [decisionFilter, setDecisionFilter] = useState("");

  const fetchData = async () => {
    const res = await api.listAnalyses({
      page,
      per_page: 20,
      ticker: search || undefined,
      status: statusFilter || undefined,
      decision: decisionFilter || undefined,
    });
    setAnalyses(res.items);
    setTotal(res.total);
  };

  useEffect(() => { fetchData(); }, [page, search, statusFilter, decisionFilter]);

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    await api.deleteAnalysis(id);
    fetchData();
  };

  return (
    <>
      <ContextPanel title="Filters">
        <div className="space-y-3">
          <div>
            <label className="text-xs text-[var(--color-text-muted)] uppercase">Status</label>
            <select
              value={statusFilter}
              onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
              className="w-full mt-1 px-2 py-1.5 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded text-sm text-[var(--color-text-primary)] [color-scheme:dark]"
            >
              <option value="">All</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
              <option value="cancelled">Cancelled</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-[var(--color-text-muted)] uppercase">Decision</label>
            <select
              value={decisionFilter}
              onChange={(e) => { setDecisionFilter(e.target.value); setPage(1); }}
              className="w-full mt-1 px-2 py-1.5 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded text-sm text-[var(--color-text-primary)] [color-scheme:dark]"
            >
              <option value="">All</option>
              <option value="BUY">BUY</option>
              <option value="SELL">SELL</option>
              <option value="HOLD">HOLD</option>
              <option value="OVERWEIGHT">OVERWEIGHT</option>
              <option value="UNDERWEIGHT">UNDERWEIGHT</option>
            </select>
          </div>
        </div>
      </ContextPanel>

      <div className="flex-1 flex flex-col overflow-hidden">
        <div className="p-4 border-b border-[var(--color-border)]">
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold text-[var(--color-text-primary)]">History</h1>
            <div className="flex-1 relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--color-text-muted)]" />
              <input
                value={search}
                onChange={(e) => { setSearch(e.target.value.toUpperCase()); setPage(1); }}
                placeholder="Search ticker..."
                className="w-full pl-8 pr-3 py-1.5 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-sm text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus:outline-none focus:border-[var(--color-accent-blue)]"
              />
            </div>
            <span className="text-xs text-[var(--color-text-muted)]">{total} results</span>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-[var(--color-bg-primary)]">
              <tr className="border-b border-[var(--color-border)] text-[var(--color-text-muted)] text-xs uppercase tracking-wider">
                <th className="text-left py-3 px-4">Ticker</th>
                <th className="text-left py-3 px-4">Date</th>
                <th className="text-left py-3 px-4">Decision</th>
                <th className="text-left py-3 px-4">Status</th>
                <th className="text-left py-3 px-4">Created</th>
                <th className="text-right py-3 px-4"></th>
              </tr>
            </thead>
            <tbody>
              {analyses.map((a) => (
                <tr
                  key={a.id}
                  onClick={() => navigate(`/history/${a.id}`)}
                  className="border-b border-[var(--color-border)] hover:bg-[var(--color-bg-secondary)] cursor-pointer transition-colors"
                >
                  <td className="py-3 px-4 font-semibold text-[var(--color-text-primary)]">{a.ticker}</td>
                  <td className="py-3 px-4 text-[var(--color-text-secondary)]">{a.analysis_date}</td>
                  <td className="py-3 px-4">
                    {a.decision ? (
                      <span className={cn("text-xs font-semibold px-2 py-0.5 rounded", DECISION_COLORS[a.decision] || "")}>
                        {a.decision}
                      </span>
                    ) : "—"}
                  </td>
                  <td className="py-3 px-4 text-[var(--color-text-secondary)] capitalize">{a.status}</td>
                  <td className="py-3 px-4 text-[var(--color-text-muted)]">{new Date(a.created_at).toLocaleDateString()}</td>
                  <td className="py-3 px-4 text-right">
                    <button onClick={(e) => handleDelete(a.id, e)} className="text-[var(--color-text-muted)] hover:text-[var(--color-accent-red)]">
                      <Trash2 size={14} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {total > 20 && (
          <div className="flex items-center justify-center gap-2 p-3 border-t border-[var(--color-border)]">
            <button disabled={page === 1} onClick={() => setPage(page - 1)} className="px-3 py-1 text-sm border border-[var(--color-border)] rounded disabled:opacity-30">Prev</button>
            <span className="text-xs text-[var(--color-text-muted)]">Page {page} of {Math.ceil(total / 20)}</span>
            <button disabled={page * 20 >= total} onClick={() => setPage(page + 1)} className="px-3 py-1 text-sm border border-[var(--color-border)] rounded disabled:opacity-30">Next</button>
          </div>
        )}
      </div>
    </>
  );
}
```

- [ ] **Step 4: Create web/src/pages/AnalysisDetail.tsx**

```tsx
import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { ArrowLeft, Download, RefreshCw, Trash2 } from "lucide-react";
import { ReportViewer } from "@/components/analysis/ReportViewer";
import * as api from "@/api/analyses";
import type { AnalysisDetail as AnalysisDetailType } from "@/types";
import { cn } from "@/lib/utils";

const SECTION_LABELS: Record<string, string> = {
  market_report: "Market Analysis",
  sentiment_report: "Sentiment Analysis",
  news_report: "News Analysis",
  fundamentals_report: "Fundamentals Analysis",
  investment_debate: "Investment Debate",
  trader_plan: "Trader Plan",
  risk_assessment: "Risk Assessment",
  final_decision: "Final Decision",
};

export default function AnalysisDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [analysis, setAnalysis] = useState<AnalysisDetailType | null>(null);
  const [activeTab, setActiveTab] = useState<string | null>(null);

  useEffect(() => {
    if (id) {
      api.getAnalysis(id).then((data) => {
        setAnalysis(data);
        const sections = Object.keys(data.reports || {});
        if (sections.length > 0) setActiveTab(sections[0]);
      });
    }
  }, [id]);

  if (!analysis) {
    return <div className="flex-1 flex items-center justify-center text-[var(--color-text-muted)]">Loading...</div>;
  }

  const handleDelete = async () => {
    await api.deleteAnalysis(analysis.id);
    navigate("/history");
  };

  const handleExport = () => {
    let md = `# ${analysis.ticker} Analysis — ${analysis.analysis_date}\n\n`;
    md += `**Decision:** ${analysis.decision || "N/A"}\n`;
    md += `**Status:** ${analysis.status}\n\n---\n\n`;
    for (const [key, content] of Object.entries(analysis.reports)) {
      md += `## ${SECTION_LABELS[key] || key}\n\n${content}\n\n`;
    }
    const blob = new Blob([md], { type: "text/markdown" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${analysis.ticker}_${analysis.analysis_date}.md`;
    a.click();
  };

  const sections = Object.keys(analysis.reports || {});

  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      <div className="flex items-center gap-4 p-4 border-b border-[var(--color-border)]">
        <button onClick={() => navigate("/history")} className="text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]">
          <ArrowLeft size={20} />
        </button>
        <div className="flex-1">
          <h1 className="text-xl font-bold text-[var(--color-text-primary)]">{analysis.ticker}</h1>
          <span className="text-sm text-[var(--color-text-muted)]">{analysis.analysis_date}</span>
        </div>
        {analysis.decision && (
          <span className={cn(
            "text-sm font-bold px-3 py-1 rounded",
            analysis.decision === "BUY" || analysis.decision === "OVERWEIGHT" ? "bg-[var(--color-accent-green)]/20 text-[var(--color-accent-green)]" :
            analysis.decision === "SELL" || analysis.decision === "UNDERWEIGHT" ? "bg-[var(--color-accent-red)]/20 text-[var(--color-accent-red)]" :
            "bg-[var(--color-accent-yellow)]/20 text-[var(--color-accent-yellow)]",
          )}>
            {analysis.decision}
          </span>
        )}
        <button onClick={handleExport} title="Export" className="p-2 text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"><Download size={16} /></button>
        <button onClick={() => navigate(`/new`)} title="Re-run" className="p-2 text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"><RefreshCw size={16} /></button>
        <button onClick={handleDelete} title="Delete" className="p-2 text-[var(--color-text-muted)] hover:text-[var(--color-accent-red)]"><Trash2 size={16} /></button>
      </div>

      <div className="flex-1 flex overflow-hidden">
        <div className="w-48 shrink-0 border-r border-[var(--color-border)] overflow-y-auto p-2">
          {sections.map((key) => (
            <button
              key={key}
              onClick={() => setActiveTab(key)}
              className={cn(
                "w-full text-left px-3 py-2 rounded-md text-sm mb-1 transition-colors",
                activeTab === key
                  ? "bg-[var(--color-bg-tertiary)] text-[var(--color-text-primary)]"
                  : "text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-secondary)]",
              )}
            >
              {SECTION_LABELS[key] || key}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {activeTab && analysis.reports[activeTab] && (
            <ReportViewer
              title={SECTION_LABELS[activeTab] || activeTab}
              content={analysis.reports[activeTab]}
            />
          )}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 5: Create web/src/pages/Settings.tsx**

```tsx
import { useEffect, useState } from "react";
import { ContextPanel } from "@/components/layout/ContextPanel";
import { useSettingsStore } from "@/stores/settingsStore";
import { Eye, EyeOff, Save, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";

const PROVIDERS = ["openai", "google", "anthropic", "xai", "deepseek", "dashscope", "zhipu", "openrouter", "ollama"];
const API_KEY_NAMES = [
  "OPENAI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY",
  "XAI_API_KEY", "DEEPSEEK_API_KEY", "DASHSCOPE_API_KEY",
  "ZHIPU_API_KEY", "OPENROUTER_API_KEY", "ALPHA_VANTAGE_API_KEY",
];

type Section = "llm" | "apikeys" | "general";

export default function Settings() {
  const { settings, apiKeys, fetchSettings, updateSettings, fetchApiKeys, updateApiKey, deleteApiKey } = useSettingsStore();
  const [section, setSection] = useState<Section>("llm");
  const [keyInputs, setKeyInputs] = useState<Record<string, string>>({});
  const [showKey, setShowKey] = useState<Record<string, boolean>>({});

  useEffect(() => { fetchSettings(); fetchApiKeys(); }, []);

  if (!settings) return <div className="flex-1 flex items-center justify-center text-[var(--color-text-muted)]">Loading...</div>;

  const handleSaveSettings = async (key: string, value: string | number) => {
    await updateSettings({ [key]: value } as any);
  };

  const handleSaveKey = async (name: string) => {
    const val = keyInputs[name];
    if (val) {
      await updateApiKey(name, val);
      setKeyInputs((prev) => ({ ...prev, [name]: "" }));
    }
  };

  const sections: { id: Section; label: string }[] = [
    { id: "llm", label: "LLM Configuration" },
    { id: "apikeys", label: "API Keys" },
    { id: "general", label: "General" },
  ];

  return (
    <>
      <ContextPanel title="Settings">
        {sections.map((s) => (
          <button
            key={s.id}
            onClick={() => setSection(s.id)}
            className={cn(
              "w-full text-left px-3 py-2 rounded-md text-sm",
              section === s.id ? "bg-[var(--color-bg-tertiary)] text-[var(--color-text-primary)]" : "text-[var(--color-text-secondary)]",
            )}
          >
            {s.label}
          </button>
        ))}
      </ContextPanel>

      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-2xl space-y-6">
          {section === "llm" && (
            <>
              <h2 className="text-lg font-bold text-[var(--color-text-primary)]">LLM Configuration</h2>
              <div className="space-y-4">
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Provider</label>
                  <select
                    value={settings.llm_provider}
                    onChange={(e) => handleSaveSettings("llm_provider", e.target.value)}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] [color-scheme:dark]"
                  >
                    {PROVIDERS.map((p) => <option key={p} value={p}>{p}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Deep Think Model</label>
                  <input
                    value={settings.deep_think_llm}
                    onChange={(e) => handleSaveSettings("deep_think_llm", e.target.value)}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)]"
                  />
                </div>
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Quick Think Model</label>
                  <input
                    value={settings.quick_think_llm}
                    onChange={(e) => handleSaveSettings("quick_think_llm", e.target.value)}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)]"
                  />
                </div>
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Backend URL</label>
                  <input
                    value={settings.backend_url}
                    onChange={(e) => handleSaveSettings("backend_url", e.target.value)}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)]"
                  />
                </div>
              </div>
            </>
          )}

          {section === "apikeys" && (
            <>
              <h2 className="text-lg font-bold text-[var(--color-text-primary)]">API Keys</h2>
              <div className="space-y-3">
                {API_KEY_NAMES.map((name) => {
                  const existing = apiKeys.find((k) => k.name === name);
                  return (
                    <div key={name} className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-3">
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-sm font-mono text-[var(--color-text-primary)]">{name}</span>
                        {existing && (
                          <div className="flex items-center gap-2">
                            <span className="text-xs text-[var(--color-accent-green)]">Set</span>
                            <button onClick={() => deleteApiKey(name)} className="text-[var(--color-text-muted)] hover:text-[var(--color-accent-red)]">
                              <Trash2 size={12} />
                            </button>
                          </div>
                        )}
                      </div>
                      <div className="flex gap-2">
                        <div className="relative flex-1">
                          <input
                            type={showKey[name] ? "text" : "password"}
                            value={keyInputs[name] || ""}
                            onChange={(e) => setKeyInputs((prev) => ({ ...prev, [name]: e.target.value }))}
                            placeholder={existing ? "Enter new value to update" : "Enter API key"}
                            className="w-full px-3 py-1.5 pr-8 bg-[var(--color-bg-primary)] border border-[var(--color-border)] rounded text-sm text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)]"
                          />
                          <button
                            onClick={() => setShowKey((prev) => ({ ...prev, [name]: !prev[name] }))}
                            className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--color-text-muted)]"
                          >
                            {showKey[name] ? <EyeOff size={14} /> : <Eye size={14} />}
                          </button>
                        </div>
                        <button
                          onClick={() => handleSaveKey(name)}
                          disabled={!keyInputs[name]}
                          className="px-3 py-1.5 bg-[var(--color-accent-blue)] text-white rounded text-sm disabled:opacity-40"
                        >
                          <Save size={14} />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}

          {section === "general" && (
            <>
              <h2 className="text-lg font-bold text-[var(--color-text-primary)]">General</h2>
              <div className="space-y-4">
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Output Language</label>
                  <input
                    value={settings.output_language}
                    onChange={(e) => handleSaveSettings("output_language", e.target.value)}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)]"
                  />
                </div>
                <div>
                  <label className="block text-sm text-[var(--color-text-secondary)] mb-1">Default Debate Rounds</label>
                  <input
                    type="number"
                    value={settings.max_debate_rounds}
                    onChange={(e) => handleSaveSettings("max_debate_rounds", parseInt(e.target.value))}
                    min={1}
                    max={10}
                    className="w-full px-3 py-2 bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg text-[var(--color-text-primary)] [color-scheme:dark]"
                  />
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </>
  );
}
```

- [ ] **Step 6: Commit**

```bash
git add web/src/pages/
git commit -m "feat(web): add all pages (Dashboard, NewAnalysis, History, AnalysisDetail, Settings)"
```

---

## Task 14: App Router & Entry Point

**Files:**
- Modify: `web/src/App.tsx`
- Modify: `web/src/main.tsx`

- [ ] **Step 1: Replace web/src/App.tsx**

```tsx
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import Dashboard from "@/pages/Dashboard";
import NewAnalysis from "@/pages/NewAnalysis";
import History from "@/pages/History";
import AnalysisDetail from "@/pages/AnalysisDetail";
import Settings from "@/pages/Settings";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/new" element={<NewAnalysis />} />
          <Route path="/history" element={<History />} />
          <Route path="/history/:id" element={<AnalysisDetail />} />
          <Route path="/settings" element={<Settings />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
```

- [ ] **Step 2: Replace web/src/main.tsx**

```tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./globals.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
```

- [ ] **Step 3: Clean up default Vite files**

Delete: `web/src/App.css`, `web/src/index.css` (if they exist — we use `globals.css` instead).

- [ ] **Step 4: Verify frontend compiles**

```bash
cd /Users/zhangqi.huang/GolandProjects/TradingAgents/web
npm run build
```

Expected: Build succeeds with no errors.

- [ ] **Step 5: Commit**

```bash
git add web/
git commit -m "feat(web): wire up React Router and clean up entry point"
```

---

## Task 15: End-to-End Smoke Test

**Files:**
- No new files — verify the full stack works together.

- [ ] **Step 1: Start the backend**

```bash
cd /Users/zhangqi.huang/GolandProjects/TradingAgents
python -m server.main &
sleep 3
curl -s http://localhost:8123/api/v1/health
```

Expected: `{"status":"ok"}`

- [ ] **Step 2: Test API endpoints**

```bash
# Get settings (should return defaults)
curl -s http://localhost:8123/api/v1/settings | python -m json.tool

# Get stats (should return zeros)
curl -s http://localhost:8123/api/v1/analyses/stats | python -m json.tool

# List analyses (should be empty)
curl -s http://localhost:8123/api/v1/analyses | python -m json.tool
```

Expected: Valid JSON responses.

- [ ] **Step 3: Start frontend dev server**

```bash
cd /Users/zhangqi.huang/GolandProjects/TradingAgents/web
npm run dev &
sleep 3
```

- [ ] **Step 4: Open in browser and verify**

Open `http://localhost:5173` in browser:
- Icon sidebar should render on the left
- Dashboard should show "No active analysis"
- Clicking sidebar icons should navigate between pages
- Settings page should load defaults
- New Analysis page should show the wizard form

- [ ] **Step 5: Stop servers and commit**

```bash
kill %1 %2 2>/dev/null
git add -A
git commit -m "feat(web): complete initial web UI implementation"
```

---

## Task 16: Charts Component

**Files:**
- Create: `web/src/components/charts/ConfidenceChart.tsx`

- [ ] **Step 1: Create web/src/components/charts/ConfidenceChart.tsx**

```tsx
import ReactEChartsCore from "echarts-for-react/lib/core";
import * as echarts from "echarts/core";
import { GaugeChart } from "echarts/charts";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([GaugeChart, CanvasRenderer]);

interface ConfidenceChartProps {
  decision: string;
  confidence?: number;
}

const DECISION_COLORS: Record<string, string> = {
  BUY: "#3fb950",
  OVERWEIGHT: "#3fb950",
  SELL: "#f85149",
  UNDERWEIGHT: "#f85149",
  HOLD: "#d29922",
};

export function ConfidenceChart({ decision, confidence = 0.5 }: ConfidenceChartProps) {
  const color = DECISION_COLORS[decision] || "#58a6ff";
  const option = {
    backgroundColor: "transparent",
    series: [
      {
        type: "gauge",
        startAngle: 180,
        endAngle: 0,
        min: 0,
        max: 1,
        splitNumber: 4,
        radius: "100%",
        center: ["50%", "70%"],
        pointer: { show: false },
        progress: {
          show: true,
          width: 12,
          roundCap: true,
          itemStyle: { color },
        },
        axisLine: {
          lineStyle: { width: 12, color: [[1, "#21262d"]] },
        },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: false },
        detail: {
          valueAnimation: true,
          formatter: `{value|${decision}}\n{sub|${(confidence * 100).toFixed(0)}% confidence}`,
          rich: {
            value: { fontSize: 20, fontWeight: "bold", color },
            sub: { fontSize: 12, color: "#8b949e", padding: [8, 0, 0, 0] },
          },
          offsetCenter: [0, "-10%"],
        },
        data: [{ value: confidence }],
      },
    ],
  };

  return (
    <ReactEChartsCore
      echarts={echarts}
      option={option}
      style={{ height: 180, width: "100%" }}
      opts={{ renderer: "canvas" }}
    />
  );
}
```

- [ ] **Step 2: Commit**

```bash
git add web/src/components/charts/
git commit -m "feat(web): add confidence gauge chart with ECharts"
```

---

## Summary

This plan builds the TradingAgents Web UI in 16 tasks:

1. **Tasks 1-7:** Backend (FastAPI, DB, crypto, schemas, WebSocket, stream processor, analysis runner, task manager, REST routes)
2. **Tasks 8-14:** Frontend (Vite scaffold, API client, stores, layout, stream components, all 5 pages, router)
3. **Task 15:** End-to-end smoke test
4. **Task 16:** Charts component

Each task produces a working, committable piece. Backend can be tested independently with `curl`. Frontend can be tested independently with mock data before connecting to the backend.

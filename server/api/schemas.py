from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


# --- Analysis ---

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

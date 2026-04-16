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

VALID_ANALYSTS = {"market", "social", "news", "fundamentals"}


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
    invalid = set(body.analysts) - VALID_ANALYSTS
    if invalid:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid analysts: {invalid}. Valid: {VALID_ANALYSTS}",
        )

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

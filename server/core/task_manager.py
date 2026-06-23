import asyncio
import json
import logging
import traceback
from datetime import datetime, timezone

from server.api.websocket import ws_manager
from server.config import get_config
from server.core.analysis_runner import run_analysis, _build_config
from server.db.database import get_session_factory
from server.db.repositories import AnalysisRepository, SettingsRepository, ApiKeyRepository
from server.utils.crypto import decrypt

logger = logging.getLogger(__name__)


def _format_debate_state(val: dict, key: str) -> str:
    """Format a debate state dict as markdown for storage and display.

    This avoids storing raw JSON that could be misinterpreted by the
    frontend. The output is human-readable markdown consistent with the
    format used in stream_processor.py.
    """
    parts: list[str] = []
    if key == "investment_debate_state":
        if val.get("bull_history"):
            parts.append(f"## Bull Case 看涨论点\n\n{str(val['bull_history']).strip()}")
        if val.get("bear_history"):
            parts.append(f"## Bear Case 看跌论点\n\n{str(val['bear_history']).strip()}")
        if val.get("judge_decision"):
            parts.append(f"## Judge Decision 裁决\n\n{str(val['judge_decision']).strip()}")
    else:  # risk_debate_state
        for rk, label in (
            ("aggressive_history", "Aggressive 激进"),
            ("conservative_history", "Conservative 保守"),
            ("neutral_history", "Neutral 中性"),
        ):
            v = val.get(rk)
            if not v:
                continue
            text = str(v[-1]) if isinstance(v, list) else str(v)
            if text.strip():
                parts.append(f"## {label}\n\n{text.strip()}")
        if val.get("judge_decision"):
            parts.append(f"## Final Judgment 最终判定\n\n{str(val['judge_decision']).strip()}")
    return "\n\n---\n\n".join(parts) if parts else json.dumps(val, default=str, ensure_ascii=False)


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
        async with get_session_factory()() as session:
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

                final_state, signal, error_message, progress_container = await asyncio.wait_for(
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

                # Extract all available reports from the final state (may be partial on failure)
                reports = {}
                if final_state:
                    for key in ("market_report", "sentiment_report", "news_report",
                                "fundamentals_report", "investment_debate_state",
                                "trader_investment_plan", "risk_debate_state",
                                "final_trade_decision"):
                        if key in final_state and final_state[key]:
                            val = final_state[key]
                            if isinstance(val, str):
                                reports[key] = val
                            elif isinstance(val, dict) and key in (
                                "investment_debate_state", "risk_debate_state",
                            ):
                                reports[key] = _format_debate_state(val, key)
                            else:
                                reports[key] = json.dumps(val, default=str, ensure_ascii=False)

                if error_message:
                    logger.error("Analysis %s failed: %s", analysis_id, error_message)
                    await repo.update(
                        analysis_id,
                        status="failed",
                        decision=signal,
                        reports=reports,
                        error_message=error_message[:2000],
                        completed_at=datetime.now(timezone.utc),
                    )
                    await ws_manager.send_to_analysis(analysis_id, {
                        "type": "final_result",
                        "decision": signal,
                        "full_report": reports.get("final_trade_decision", ""),
                    })
                    await ws_manager.send_to_analysis(analysis_id, {
                        "type": "error", "message": error_message[:500], "recoverable": False
                    })
                else:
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
                logger.error("Analysis %s timed out", analysis_id)
                # Attempt to recover partial state from the progress container
                partial_reports = {}
                partial_signal = "UNKNOWN"
                partial_state = None
                try:
                    if progress_container:
                        partial_state = progress_container[0]
                except (IndexError, ReferenceError):
                    pass
                if partial_state:
                    for key in ("market_report", "sentiment_report", "news_report",
                                "fundamentals_report", "investment_debate_state",
                                "trader_investment_plan", "risk_debate_state",
                                "final_trade_decision"):
                        if key in partial_state and partial_state[key]:
                            val = partial_state[key]
                            if isinstance(val, str):
                                partial_reports[key] = val
                            elif isinstance(val, dict) and key in (
                                "investment_debate_state", "risk_debate_state",
                            ):
                                partial_reports[key] = _format_debate_state(val, key)
                            else:
                                partial_reports[key] = json.dumps(val, default=str, ensure_ascii=False)
                    if partial_state.get("final_trade_decision"):
                        try:
                            from tradingagents.graph.trading_graph import TradingAgentsGraph
                            partial_signal = "PARTIAL_" + partial_state["final_trade_decision"].get("decision", "UNKNOWN")
                        except Exception:
                            partial_signal = "UNKNOWN"

                await repo.update(analysis_id, status="failed",
                                  error_message="Task timed out",
                                  decision=partial_signal,
                                  reports=partial_reports or None,
                                  completed_at=datetime.now(timezone.utc))
                if partial_reports:
                    await ws_manager.send_to_analysis(analysis_id, {
                        "type": "final_result",
                        "decision": partial_signal,
                        "full_report": partial_reports.get("final_trade_decision", ""),
                    })
                await ws_manager.send_to_analysis(analysis_id, {
                    "type": "error",
                    "message": "Analysis timed out - this may be caused by network issues or LLM API delays. You can try running the analysis again.",
                    "recoverable": False,
                })
            except asyncio.CancelledError:
                logger.warning("Analysis %s was cancelled", analysis_id)
                await repo.update(analysis_id, status="cancelled",
                                  completed_at=datetime.now(timezone.utc))
                await ws_manager.send_to_analysis(analysis_id, {
                    "type": "error", "message": "Analysis cancelled", "recoverable": False
                })
            except Exception as e:
                logger.exception("Unexpected error in analysis %s", analysis_id)
                await repo.update(analysis_id, status="failed",
                                  error_message=traceback.format_exc()[:2000],
                                  completed_at=datetime.now(timezone.utc))
                await ws_manager.send_to_analysis(analysis_id, {
                    "type": "error", "message": str(e)[:500], "recoverable": False
                })


async def recover_running_tasks():
    """Recover tasks that were interrupted by a process restart.

    Scans the database for analyses with status="running", re-submits them
    to the task manager. If there are more running tasks than the concurrency
    limit, the oldest tasks (by started_at) are recovered first and the rest
    are marked as failed.
    """
    from server.db.database import get_session_factory
    from server.db.models import Analysis
    from server.db.repositories import AnalysisRepository
    from sqlalchemy import select

    async with get_session_factory()() as session:
        result = await session.execute(
            select(Analysis).where(Analysis.status == "running")
                         .order_by(Analysis.started_at.asc().nullsfirst())
        )
        running_analyses = list(result.scalars().all())

    if not running_analyses:
        logger.info("No running tasks to recover")
        return

    cfg = get_config()
    max_concurrent = cfg.max_concurrent_tasks
    logger.info("Found %d running task(s) to recover, max_concurrent=%d",
                len(running_analyses), max_concurrent)

    for i, analysis in enumerate(running_analyses):
        if i < max_concurrent:
            submitted = await task_manager.submit(analysis.id)
            if submitted:
                logger.info("Recovered running task %s (%s)", analysis.id, analysis.ticker)
            else:
                logger.warning("Failed to re-submit task %s, marking as failed", analysis.id)
                async with get_session_factory()() as session:
                    repo = AnalysisRepository(session)
                    await repo.update(
                        analysis.id,
                        status="failed",
                        error_message="Failed to recover after server restart",
                        completed_at=datetime.now(timezone.utc),
                    )
        else:
            logger.warning(
                "Task %s exceeds concurrency limit (%d), marking as failed",
                analysis.id, max_concurrent,
            )
            async with get_session_factory()() as session:
                repo = AnalysisRepository(session)
                await repo.update(
                    analysis.id,
                    status="failed",
                    error_message="Server restarted while task was running, exceeded concurrency limit",
                    completed_at=datetime.now(timezone.utc),
                )


task_manager = TaskManager()

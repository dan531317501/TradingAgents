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

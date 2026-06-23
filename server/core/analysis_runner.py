import asyncio
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Optional

from server.core.stream_processor import StreamProcessorState, process_chunk

logger = logging.getLogger(__name__)

ANALYST_ORDER = ["market", "social", "news", "fundamentals"]
_graph_lock = threading.Lock()

_executor = ThreadPoolExecutor(max_workers=6)


def _build_config(analysis_data: dict, settings: dict, api_keys: dict) -> dict:
    from tradingagents.default_config import DEFAULT_CONFIG
    config = DEFAULT_CONFIG.copy()

    config["llm_provider"] = analysis_data.get("llm_provider") or settings.get("llm_provider", "openai")
    config["deep_think_llm"] = analysis_data.get("deep_think_llm") or settings.get("deep_think_llm", "gpt-5.4")
    config["quick_think_llm"] = analysis_data.get("quick_think_llm") or settings.get("quick_think_llm", "gpt-5.4-mini")
    config["backend_url"] = analysis_data.get("backend_url") or settings.get("backend_url", "https://api.openai.com/v1")
    config["output_language"] = analysis_data.get("output_language") or settings.get("output_language") or "Chinese"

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
    progress_container: list,
):
    """Run the analysis synchronously in a background thread.

    progress_container is a mutable list used as a thread-safe box so the
    caller can read the latest partial final_state in the event of a timeout.
    """
    from tradingagents.graph.trading_graph import TradingAgentsGraph
    from cli.stats_handler import StatsCallbackHandler

    analysts = [a for a in ANALYST_ORDER if a in analysts]

    stats_handler = StatsCallbackHandler()
    with _graph_lock:
        ta = TradingAgentsGraph(
            selected_analysts=analysts,
            debug=True,
            config=config,
            callbacks=[stats_handler],
        )
        init_state = ta.propagator.create_initial_state(ticker, analysis_date)
        args = ta.propagator.get_graph_args(callbacks=[stats_handler])

    processor_state = StreamProcessorState(selected_analysts=list(analysts))
    final_state = None
    start_time = time.time()
    error_message = None

    try:
        for chunk in ta.graph.stream(init_state, **args):
            final_state = chunk
            # Mirror latest partial state into the progress container so
            # the caller can recover partial reports on timeout
            progress_container.clear()
            progress_container.append(chunk)

            ws_messages = process_chunk(chunk, processor_state)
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
    except Exception as e:
        error_message = f"{type(e).__name__}: {e}"
        logger.exception("Analysis failed for %s on %s", ticker, analysis_date)

    if final_state and final_state.get("final_trade_decision"):
        signal = ta.process_signal(final_state["final_trade_decision"])
    else:
        signal = "UNKNOWN"

    return final_state, signal, error_message


async def run_analysis(
    analysis_id: str,
    ticker: str,
    analysis_date: str,
    analysts: list[str],
    config: dict,
    on_message,
) -> tuple[Optional[dict], str, Optional[str]]:
    loop = asyncio.get_event_loop()

    def sync_callback(msg: dict):
        asyncio.run_coroutine_threadsafe(on_message(analysis_id, msg), loop)

    # Shared container for reading partial state on timeout
    progress_container: list = []

    final_state, signal, error_message = await loop.run_in_executor(
        _executor,
        _run_analysis_sync,
        ticker,
        analysis_date,
        analysts,
        config,
        sync_callback,
        progress_container,
    )

    return final_state, signal, error_message, progress_container

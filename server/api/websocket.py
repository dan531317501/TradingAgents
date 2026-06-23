import json
import logging
from collections import defaultdict, deque
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

MAX_BUFFER_PER_ANALYSIS = 2000


class ConnectionManager:
    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = {}
        self._buffers: dict[str, deque[str]] = defaultdict(lambda: deque(maxlen=MAX_BUFFER_PER_ANALYSIS))

    async def connect(self, analysis_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        if analysis_id not in self._connections:
            self._connections[analysis_id] = []
        self._connections[analysis_id].append(websocket)
        logger.info("WS connected for analysis %s (total: %d)",
                     analysis_id, len(self._connections[analysis_id]))

        buf = self._buffers.get(analysis_id)
        if buf:
            for msg in buf:
                try:
                    await websocket.send_text(msg)
                except Exception:
                    break

    def disconnect(self, analysis_id: str, websocket: WebSocket) -> None:
        if analysis_id in self._connections:
            self._connections[analysis_id] = [
                ws for ws in self._connections[analysis_id] if ws is not websocket
            ]
            if not self._connections[analysis_id]:
                del self._connections[analysis_id]

    async def send_to_analysis(self, analysis_id: str, data: dict[str, Any]) -> None:
        message = json.dumps(data, default=str, ensure_ascii=False)
        self._buffers[analysis_id].append(message)

        if analysis_id not in self._connections:
            return
        dead = []
        for ws in self._connections[analysis_id]:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(analysis_id, ws)

    def clear_buffer(self, analysis_id: str) -> None:
        self._buffers.pop(analysis_id, None)

    def has_listeners(self, analysis_id: str) -> bool:
        return analysis_id in self._connections and len(self._connections[analysis_id]) > 0


ws_manager = ConnectionManager()

import os
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

load_dotenv()
load_dotenv(".env.enterprise", override=False)

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from server.config import get_config
from server.db.database import init_db, close_db
from server.utils.crypto import init_crypto
from server.api.routes import analyses, settings, models, markets
from server.api.websocket import ws_manager

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_WEB_DIR = _PROJECT_ROOT / "web"
_DIST_DIR = _WEB_DIR / "dist"


def _build_frontend_if_needed() -> bool:
    if _DIST_DIR.exists() and (_DIST_DIR / "index.html").exists():
        return True
    if not (_WEB_DIR / "package.json").exists():
        return False
    print("[TradingAgents] Building frontend (first run)...")
    if not (_WEB_DIR / "node_modules").exists():
        subprocess.run(["npm", "install"], cwd=str(_WEB_DIR), check=True)
    subprocess.run(["npm", "run", "build"], cwd=str(_WEB_DIR), check=True)
    return (_DIST_DIR / "index.html").exists()


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = get_config()
    init_crypto(cfg.encryption_key_path)
    await init_db(cfg.db_path)
    from server.core.task_manager import recover_running_tasks
    await recover_running_tasks()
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
app.include_router(markets.router)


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


_has_frontend = _build_frontend_if_needed()

if _has_frontend:
    app.mount("/assets", StaticFiles(directory=str(_DIST_DIR / "assets")), name="static")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = _DIST_DIR / full_path
        if full_path and file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(_DIST_DIR / "index.html"))


def run():
    cfg = get_config()
    is_dev = os.getenv("TRADINGAGENTS_DEV", "").lower() in ("1", "true", "yes")
    uvicorn.run(
        "server.main:app",
        host=cfg.host,
        port=cfg.port,
        reload=is_dev,
    )


if __name__ == "__main__":
    run()

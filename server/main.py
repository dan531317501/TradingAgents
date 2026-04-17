import uvicorn
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()
load_dotenv(".env.enterprise", override=False)

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from server.config import get_config
from server.db.database import init_db, close_db
from server.utils.crypto import init_crypto
from server.api.routes import analyses, settings, models, markets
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


def run():
    cfg = get_config()
    uvicorn.run("server.main:app", host=cfg.host, port=cfg.port, reload=True)


if __name__ == "__main__":
    run()

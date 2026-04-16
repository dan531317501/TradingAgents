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

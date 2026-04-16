import os
from dataclasses import dataclass, field
from pathlib import Path


_HOME = Path(os.getenv("TRADINGAGENTS_HOME", Path.home() / ".tradingagents"))


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8080
    db_path: str = str(_HOME / "web.db")
    max_concurrent_tasks: int = 3
    task_timeout_seconds: int = 1800  # 30 minutes
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173"])
    encryption_key_path: str = str(_HOME / ".fernet.key")


def get_config() -> ServerConfig:
    return ServerConfig(
        host=os.getenv("TRADINGAGENTS_HOST", "127.0.0.1"),
        port=int(os.getenv("TRADINGAGENTS_PORT", "8080")),
        db_path=os.getenv("TRADINGAGENTS_DB_PATH", str(_HOME / "web.db")),
        max_concurrent_tasks=int(os.getenv("TRADINGAGENTS_MAX_TASKS", "3")),
        task_timeout_seconds=int(os.getenv("TRADINGAGENTS_TASK_TIMEOUT", "1800")),
    )

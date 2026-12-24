"""Runtime configuration. The process binds to loopback unless RESCUE_BIND is set."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel


ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
FIXTURE_PATH = ROOT / "frontend" / "public" / "fixtures" / "catalog.json"


class Settings(BaseModel):
    bind_host: str = "127.0.0.1"
    port: int = 8017
    database_url: str = ""
    cors_origins: list[str] = [
        "http://127.0.0.1:4179",
        "http://localhost:4179",
    ]
    max_ticks: int = 120
    max_people: int = 526_502
    max_groups: int = 200
    max_benchmark_runs: int = 80
    requests_per_minute: int = 60

    @classmethod
    def from_env(cls) -> "Settings":
        origins = os.environ.get("RESCUE_CORS", "")
        extra = [o.strip() for o in origins.split(",") if o.strip()]
        cors = extra or list(cls().cors_origins)
        if os.environ.get("VERCEL"):
            cors = ["*"]
        return cls(
            bind_host=os.environ.get("RESCUE_BIND", "127.0.0.1"),
            port=int(os.environ.get("RESCUE_PORT", "8017")),
            database_url=os.environ.get("DATABASE_URL", ""),
            cors_origins=cors,
        )


settings = Settings.from_env()

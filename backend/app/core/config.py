"""
Backend configuration for FocusTrack AI Milestone 2 FastAPI service.

Reuses root `config.py` for shared paths, SQLite DB_PATH, and Groq settings,
and adds JWT & CORS configuration without hardcoding secrets.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

import config as root_config

JWT_ALGORITHM: str = "HS256"
JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
JWT_SECRET_PATH: Path = root_config.DATA_DIR / ".jwt_secret"


def get_jwt_secret_key() -> str:
    """Load JWT secret from env or persist a random local secret in data/.jwt_secret."""
    env_secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if env_secret:
        return env_secret

    JWT_SECRET_PATH.parent.mkdir(parents=True, exist_ok=True)
    if JWT_SECRET_PATH.exists():
        existing = JWT_SECRET_PATH.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    generated = secrets.token_urlsafe(48)
    JWT_SECRET_PATH.write_text(generated, encoding="utf-8")
    return generated


ALLOWED_FRONTEND_ORIGINS: list[str] = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8501",
    "http://127.0.0.1:8501",
]
_extra_origins = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()
]
ALLOWED_FRONTEND_ORIGINS.extend(_extra_origins)

"""
Pairing token management, origin validation, and sync status tracking
for the FocusTrack AI localhost browser telemetry receiver.
"""

from __future__ import annotations

import hmac
import logging
import os
import re
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import config

logger = logging.getLogger(__name__)

_CHROME_EXT_ORIGIN_RE = re.compile(r"^chrome-extension://[a-p]{32}$")
_LOCALHOST_ORIGIN_RE = re.compile(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$")


def load_or_create_pairing_token(
    token_path: Path = config.PAIRING_TOKEN_PATH,
) -> str:
    """
    Load the local pairing token from env or `data/.pairing_token`.

    Generates a cryptographically random 32-byte URL-safe token on first run.
    Never hardcodes a secret in source code.
    """
    env_token = os.getenv("FOCUSTRACK_PAIRING_TOKEN", "").strip()
    if env_token:
        return env_token

    token_path.parent.mkdir(parents=True, exist_ok=True)
    if token_path.exists():
        existing = token_path.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    new_token = secrets.token_urlsafe(32)
    token_path.write_text(new_token, encoding="utf-8")
    logger.info("Generated new local browser pairing token at %s.", token_path.name)
    return new_token


def is_allowed_origin(
    origin: str,
    allowed_extension_id: str = config.ALLOWED_EXTENSION_ID,
) -> bool:
    """
    Validate request Origin without using wildcard '*'.

    Allows Chrome extension origins (or a specific configured extension ID)
    and loopback localhost origins for local diagnostics.
    """
    if not origin:
        return False
    clean = origin.strip()
    if allowed_extension_id:
        if clean == f"chrome-extension://{allowed_extension_id}":
            return True
    elif _CHROME_EXT_ORIGIN_RE.match(clean):
        return True

    return bool(_LOCALHOST_ORIGIN_RE.match(clean))


class SyncManager:
    """Thread-safe tracker for browser receiver health and sync metrics."""

    def __init__(self, token: Optional[str] = None) -> None:
        self._lock = threading.Lock()
        self._token = token or load_or_create_pairing_token()
        self._receiver_running: bool = False
        self._host: str = config.RECEIVER_HOST
        self._port: int = config.RECEIVER_PORT
        self._last_error: str = ""
        self._last_sync_at: Optional[datetime] = None
        self._total_accepted: int = 0
        self._total_duplicates: int = 0

    @property
    def pairing_token(self) -> str:
        return self._token

    def verify_token(self, provided_token: Optional[str]) -> bool:
        """Constant-time comparison of the X-FocusTrack-Token header."""
        if not provided_token:
            return False
        return hmac.compare_digest(
            provided_token.strip().encode("utf-8"),
            self._token.encode("utf-8"),
        )

    def set_receiver_state(
        self, running: bool, host: str, port: int, error: str = ""
    ) -> None:
        with self._lock:
            self._receiver_running = running
            self._host = host
            self._port = port
            self._last_error = error

    def record_sync(self, accepted: int, duplicates: int) -> None:
        with self._lock:
            self._last_sync_at = datetime.now(timezone.utc)
            self._total_accepted += accepted
            self._total_duplicates += duplicates

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "receiver_running": self._receiver_running,
                "endpoint": f"http://{self._host}:{self._port}/api/browser-telemetry",
                "last_error": self._last_error,
                "last_sync_at": self._last_sync_at,
                "total_accepted": self._total_accepted,
                "total_duplicates": self._total_duplicates,
            }

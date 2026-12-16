"""
Shared FastAPI dependencies: DatabaseManager, Milestone 1 services,
and JWT authentication with SQLite token revocation checks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Optional

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import config as root_config
from backend.app.core.security import decode_access_token
from database.db_manager import DatabaseManager
from integration.receiver import BrowserTelemetryReceiver
from integration.sync_manager import SyncManager

if TYPE_CHECKING:
    from monitor.activity_tracker import ActivityTracker

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthenticatedContext:
    user: dict[str, Any]
    jti: str
    expires_at: str


def get_db(request: Request) -> DatabaseManager:
    db: Optional[DatabaseManager] = getattr(request.app.state, "db", None)
    if db is None:
        db = DatabaseManager(root_config.DB_PATH)
        request.app.state.db = db
    return db


def get_tracker(request: Request) -> Optional[ActivityTracker]:
    return getattr(request.app.state, "tracker", None)


def get_sync_manager(request: Request) -> Optional[SyncManager]:
    return getattr(request.app.state, "sync_manager", None)


def get_receiver(request: Request) -> Optional[BrowserTelemetryReceiver]:
    return getattr(request.app.state, "receiver", None)


def get_current_auth(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: DatabaseManager = Depends(get_db),
) -> AuthenticatedContext:
    """Validate Bearer JWT, check revocation table, and load user."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    jti = str(payload.get("jti", ""))
    sub = payload.get("sub")
    exp = str(payload.get("exp", ""))
    if not jti or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token payload.",
        )

    if db.is_token_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(sub)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user subject in token.",
        )

    user = db.get_user_by_id(user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account no longer exists.",
        )

    return AuthenticatedContext(user=user, jti=jti, expires_at=exp)

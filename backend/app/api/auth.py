"""Authentication routes: register, login, and token-revoking logout."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.api.deps import AuthenticatedContext, get_current_auth, get_db
from backend.app.core.security import create_access_token, hash_password, verify_password
from backend.app.schemas.models import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
    serialize_user_row,
)
from database.db_manager import DatabaseManager

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: DatabaseManager = Depends(get_db)) -> UserOut:
    """Register a new user account with bcrypt password hashing."""
    existing = db.get_user_by_email(payload.email)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    pw_hash = hash_password(payload.password)
    try:
        user_row = db.create_user(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=pw_hash,
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    pref_row = db.get_user_preferences(int(user_row["id"]))
    return serialize_user_row(user_row, pref_row)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DatabaseManager = Depends(get_db)) -> TokenResponse:
    """Verify credentials and issue a signed JWT access token."""
    user_row = db.get_user_by_email(payload.email)
    if user_row is None or not verify_password(payload.password, user_row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token, _, expires_at = create_access_token(
        user_id=int(user_row["id"]),
        email=user_row["email"],
    )
    pref_row = db.get_user_preferences(int(user_row["id"]))
    return TokenResponse(
        access_token=token,
        expires_at=expires_at.isoformat(),
        user=serialize_user_row(user_row, pref_row),
    )


@router.post("/logout")
def logout(
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> dict[str, str]:
    """Revoke the current JWT token in SQLite so it cannot be reused."""
    db.revoke_token(auth.jti, int(auth.user["id"]), auth.expires_at)
    return {"status": "logged_out", "message": "Token revoked successfully."}

"""User management routes with strict ownership & authorization checks."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.api.deps import AuthenticatedContext, get_current_auth, get_db
from backend.app.schemas.models import (
    ProfilePatchRequest,
    ProfilePutRequest,
    UserOut,
    serialize_user_row,
)
from database.db_manager import DatabaseManager

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserOut)
def get_me(
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> UserOut:
    """Return the authenticated user's profile and preferences."""
    pref_row = db.get_user_preferences(int(auth.user["id"]))
    return serialize_user_row(auth.user, pref_row)


@router.get("", response_model=list[UserOut])
def list_users(
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> list[UserOut]:
    """Return all users for admins, or only the authenticated user's own record."""
    is_admin = auth.user.get("role") == "admin"
    rows = db.list_users(user_id=None if is_admin else int(auth.user["id"]))
    return [serialize_user_row(r, db.get_user_preferences(int(r["id"]))) for r in rows]


@router.get("/{user_id}", response_model=UserOut)
def get_user_by_id(
    user_id: int,
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> UserOut:
    """Retrieve a user by ID with ownership/admin authorization."""
    is_admin = auth.user.get("role") == "admin"
    if user_id != int(auth.user["id"]) and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access another user's profile.",
        )

    target = db.get_user_by_id(user_id)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return serialize_user_row(target, db.get_user_preferences(user_id))


@router.put("/me", response_model=UserOut)
def replace_my_profile(
    payload: ProfilePutRequest,
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> UserOut:
    """Replace the authenticated user's complete profile and preferences."""
    uid = int(auth.user["id"])
    updated_user = db.update_user_profile(
        uid,
        full_name=payload.full_name,
        avatar_color=payload.avatar_color,
        onboarding_completed=payload.onboarding_completed,
    )
    updated_pref = db.upsert_user_preferences(
        uid,
        productivity_goals_json=json.dumps(payload.productivity_goals),
        daily_focus_target_minutes=payload.daily_focus_target_minutes,
        work_start_hour=payload.work_start_hour,
        work_end_hour=payload.work_end_hour,
        theme=payload.theme,
        ai_consent=payload.ai_consent,
        focus_interval_minutes=payload.focus_interval_minutes,
        short_break_minutes=payload.short_break_minutes,
        long_break_minutes=payload.long_break_minutes,
        language=payload.language,
    )
    return serialize_user_row(updated_user, updated_pref)


@router.patch("/me", response_model=UserOut)
def patch_my_profile(
    payload: ProfilePatchRequest,
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> UserOut:
    """Partially update the authenticated user's profile and/or preferences."""
    uid = int(auth.user["id"])
    updated_user = db.update_user_profile(
        uid,
        full_name=payload.full_name,
        avatar_color=payload.avatar_color,
        onboarding_completed=payload.onboarding_completed,
    )
    updated_pref = db.upsert_user_preferences(
        uid,
        productivity_goals_json=(
            json.dumps(payload.productivity_goals)
            if payload.productivity_goals is not None
            else None
        ),
        daily_focus_target_minutes=payload.daily_focus_target_minutes,
        work_start_hour=payload.work_start_hour,
        work_end_hour=payload.work_end_hour,
        theme=payload.theme,
        ai_consent=payload.ai_consent,
        focus_interval_minutes=payload.focus_interval_minutes,
        short_break_minutes=payload.short_break_minutes,
        long_break_minutes=payload.long_break_minutes,
        language=payload.language,
    )
    return serialize_user_row(updated_user, updated_pref)


@router.delete("/me")
def delete_my_account(
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> dict[str, str]:
    """Delete the authenticated user's account and revoke their active token."""
    uid = int(auth.user["id"])
    db.revoke_token(auth.jti, uid, auth.expires_at)
    deleted = db.delete_user_account(uid)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found.",
        )
    return {"status": "deleted", "message": "Account deleted and token revoked."}

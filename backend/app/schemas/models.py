"""
Pydantic v2 schemas for authentication, users, study tasks, focus sessions,
and unified analytics endpoints.
"""

from __future__ import annotations

import json
from typing import Any, Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


# ------------------------------------------------------------------
# Auth Schemas
# ------------------------------------------------------------------
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserPreferencesOut(BaseModel):
    productivity_goals: list[str] = Field(default_factory=list)
    daily_focus_target_minutes: int = 240
    work_start_hour: str = "09:00"
    work_end_hour: str = "18:00"
    theme: Literal["dark", "light"] = "dark"
    ai_consent: bool = False
    focus_interval_minutes: int = 25
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    language: Literal["en", "te", "hi", "ta", "ml", "kn"] = "en"


class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: str
    avatar_color: str
    onboarding_completed: bool
    created_at: str
    preferences: Optional[UserPreferencesOut] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: str
    user: UserOut


# ------------------------------------------------------------------
# User Profile & Preferences Schemas
# ------------------------------------------------------------------
class ProfilePutRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    avatar_color: str = Field(default="#80EBD3", pattern=r"^#[0-9A-Fa-f]{6}$")
    onboarding_completed: bool = False
    productivity_goals: list[str] = Field(default_factory=list)
    daily_focus_target_minutes: int = Field(default=240, ge=15, le=720)
    work_start_hour: str = Field(default="09:00", pattern=r"^\d{2}:\d{2}$")
    work_end_hour: str = Field(default="18:00", pattern=r"^\d{2}:\d{2}$")
    theme: Literal["dark", "light"] = "dark"
    ai_consent: bool = False
    focus_interval_minutes: int = Field(default=25, ge=5, le=180)
    short_break_minutes: int = Field(default=5, ge=1, le=60)
    long_break_minutes: int = Field(default=15, ge=5, le=90)
    language: Literal["en", "te", "hi", "ta", "ml", "kn"] = "en"


class ProfilePatchRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    avatar_color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    onboarding_completed: Optional[bool] = None
    productivity_goals: Optional[list[str]] = None
    daily_focus_target_minutes: Optional[int] = Field(default=None, ge=15, le=720)
    work_start_hour: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    work_end_hour: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    theme: Optional[Literal["dark", "light"]] = None
    ai_consent: Optional[bool] = None
    focus_interval_minutes: Optional[int] = Field(default=None, ge=5, le=180)
    short_break_minutes: Optional[int] = Field(default=None, ge=1, le=60)
    long_break_minutes: Optional[int] = Field(default=None, ge=5, le=90)
    language: Optional[Literal["en", "te", "hi", "ta", "ml", "kn"]] = None


# ------------------------------------------------------------------
# Study Task Schemas
# ------------------------------------------------------------------
class StudyTaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    status: Literal["todo", "in_progress", "completed"] = "todo"
    priority: Literal["low", "medium", "high"] = "medium"
    due_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    estimated_minutes: int = Field(default=25, ge=5, le=480)


class StudyTaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=1000)
    status: Optional[Literal["todo", "in_progress", "completed"]] = None
    priority: Optional[Literal["low", "medium", "high"]] = None
    due_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=480)


class StudyTaskOut(BaseModel):
    id: int
    user_id: int
    title: str
    description: str
    status: str
    priority: str
    due_date: Optional[str] = None
    estimated_minutes: int
    completed_at: Optional[str] = None
    created_at: str
    updated_at: str


# ------------------------------------------------------------------
# Focus Session & Analytics Schemas
# ------------------------------------------------------------------
class FocusSessionCreate(BaseModel):
    task_id: Optional[int] = None
    mode: Literal["focus", "short_break", "long_break"] = "focus"
    planned_minutes: int = Field(..., ge=1, le=240)
    actual_seconds: float = Field(..., ge=1.0, le=86400.0)
    start_time: str
    end_time: str
    notes: str = Field(default="", max_length=500)
    client_session_id: Optional[str] = Field(default=None, max_length=64)

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_iso_dt(cls, value: str) -> str:
        from datetime import datetime

        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        datetime.fromisoformat(raw)
        return value.strip()


class FocusSessionOut(BaseModel):
    id: int
    user_id: int
    task_id: Optional[int] = None
    mode: str
    planned_minutes: int
    actual_seconds: float
    start_time: str
    end_time: str
    session_date: str
    notes: str
    created_at: str


def serialize_user_row(
    user_row: dict[str, Any],
    pref_row: Optional[dict[str, Any]] = None,
) -> UserOut:
    """Convert raw SQLite user + preferences rows into safe UserOut (no password_hash)."""
    prefs = None
    if pref_row is not None:
        try:
            goals = json.loads(pref_row.get("productivity_goals") or "[]")
            if not isinstance(goals, list):
                goals = []
        except json.JSONDecodeError:
            goals = []
        prefs = UserPreferencesOut(
            productivity_goals=[str(g) for g in goals],
            daily_focus_target_minutes=int(pref_row.get("daily_focus_target_minutes", 240)),
            work_start_hour=str(pref_row.get("work_start_hour", "09:00")),
            work_end_hour=str(pref_row.get("work_end_hour", "18:00")),
            theme="light" if pref_row.get("theme") == "light" else "dark",
            ai_consent=bool(pref_row.get("ai_consent", 0)),
            focus_interval_minutes=int(pref_row.get("focus_interval_minutes", 25)),
            short_break_minutes=int(pref_row.get("short_break_minutes", 5)),
            long_break_minutes=int(pref_row.get("long_break_minutes", 15)),
            language=str(pref_row.get("language") or "en") if pref_row.get("language") in ("en", "te", "hi", "ta", "ml", "kn") else "en",
        )
    return UserOut(
        id=int(user_row["id"]),
        email=user_row["email"],
        full_name=user_row["full_name"],
        role=user_row["role"],
        avatar_color=user_row["avatar_color"],
        onboarding_completed=bool(user_row["onboarding_completed"]),
        created_at=user_row["created_at"],
        preferences=prefs,
    )

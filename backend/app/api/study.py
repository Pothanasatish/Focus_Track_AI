"""Study task CRUD and daily productivity report routes."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from analytics.unified_analyzer import compute_unified_analytics
from backend.app.api.deps import AuthenticatedContext, get_current_auth, get_db
from backend.app.schemas.models import StudyTaskCreate, StudyTaskOut, StudyTaskUpdate
from database.db_manager import DatabaseManager

router = APIRouter(prefix="/study", tags=["Study Management"])


@router.post("/tasks", response_model=StudyTaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: StudyTaskCreate,
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> StudyTaskOut:
    """Create a study task owned by the authenticated user."""
    row = db.create_study_task(
        user_id=int(auth.user["id"]),
        title=payload.title,
        description=payload.description,
        status=payload.status,
        priority=payload.priority,
        due_date=payload.due_date,
        estimated_minutes=payload.estimated_minutes,
    )
    return StudyTaskOut(**row)


@router.get("/tasks", response_model=list[StudyTaskOut])
def list_tasks(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority: Optional[str] = Query(default=None),
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> list[StudyTaskOut]:
    """List study tasks belonging to the authenticated user."""
    rows = db.list_study_tasks(
        user_id=int(auth.user["id"]),
        status=status_filter,
        priority=priority,
    )
    return [StudyTaskOut(**r) for r in rows]


@router.patch("/tasks/{task_id}", response_model=StudyTaskOut)
def update_task(
    task_id: int,
    payload: StudyTaskUpdate,
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> StudyTaskOut:
    """Update a study task owned by the authenticated user."""
    updates = payload.model_dump(exclude_unset=True)
    updated = db.update_study_task(task_id, int(auth.user["id"]), **updates)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Study task not found.",
        )
    return StudyTaskOut(**updated)


@router.delete("/tasks/{task_id}")
def delete_task(
    task_id: int,
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> dict[str, str]:
    """Delete a study task owned by the authenticated user."""
    deleted = db.delete_study_task(task_id, int(auth.user["id"]))
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Study task not found.",
        )
    return {"status": "deleted"}


@router.get("/daily-report")
def get_daily_report(
    target_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> dict[str, Any]:
    """Generate a daily productivity and task completion report."""
    uid = int(auth.user["id"])
    day = target_date or date.today().isoformat()

    tasks = db.list_study_tasks(uid)
    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t["status"] == "completed")
    in_progress_tasks = sum(1 for t in tasks if t["status"] == "in_progress")
    todo_tasks = sum(1 for t in tasks if t["status"] == "todo")
    completion_rate = round((completed_tasks / total_tasks) * 100.0, 1) if total_tasks else 0.0

    focus_sessions = db.list_focus_sessions(uid, session_date=day)
    manual_focus_minutes = round(
        sum(s["actual_seconds"] for s in focus_sessions if s["mode"] == "focus") / 60.0, 1
    )

    desktop_sessions = db.get_sessions_by_date(day)
    desktop_switches = db.get_switches_by_date(day, limit=500)
    idle_sessions = db.get_idle_sessions_by_date(day)
    categories = db.get_app_categories()
    browser_sessions = db.get_browser_sessions_by_date(day)

    unified = compute_unified_analytics(
        desktop_sessions, desktop_switches, idle_sessions, categories, browser_sessions
    )
    pref = db.get_user_preferences(uid) or {}
    daily_target_min = int(pref.get("daily_focus_target_minutes", 240))
    observed_min = round(unified.total_observed_active_seconds / 60.0, 1)
    productive_min = round(unified.productive_seconds / 60.0, 1)
    total_focus_min = round(productive_min + manual_focus_minutes, 1)
    target_progress_pct = min(
        100.0, round((total_focus_min / max(1, daily_target_min)) * 100.0, 1)
    )

    return {
        "date": day,
        "tasks": {
            "total": total_tasks,
            "todo": todo_tasks,
            "in_progress": in_progress_tasks,
            "completed": completed_tasks,
            "completion_rate_pct": completion_rate,
        },
        "focus_sessions": {
            "count": len(focus_sessions),
            "manual_focus_minutes": manual_focus_minutes,
        },
        "activity": {
            "unified_focus_score": unified.unified_focus_score,
            "insufficient_data": unified.insufficient_data,
            "observed_active_minutes": observed_min,
            "productive_minutes": productive_min,
            "entertainment_minutes": round(unified.entertainment_seconds / 60.0, 1),
            "idle_minutes": round(unified.total_idle_seconds / 60.0, 1),
            "daily_target_minutes": daily_target_min,
            "daily_target_progress_pct": target_progress_pct,
        },
    }

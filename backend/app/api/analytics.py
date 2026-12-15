"""
Analytics, Focus Mode sessions, Focus DNA, AI Insights, and Milestone 1
desktop/browser monitor integration routes.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ai.groq_service import build_unified_payload, generate_productivity_report, get_api_status
from analytics.unified_analyzer import BROWSER_EXECUTABLES, compute_unified_analytics
from backend.app.api.deps import (
    AuthenticatedContext,
    get_current_auth,
    get_db,
    get_receiver,
    get_sync_manager,
    get_tracker,
)
from backend.app.schemas.models import FocusSessionCreate, FocusSessionOut
from backend.app.services.gamification_service import (
    evaluate_and_get_achievements,
    get_break_summary,
)
from database.db_manager import DatabaseManager
from integration.telemetry_schema import BROWSER_TO_UNIFIED_TIER

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _dates_for_range(target_date: str, range_type: str) -> list[str]:
    anchor = date.fromisoformat(target_date)
    days = {"day": 1, "week": 7, "month": 30, "year": 365}.get(range_type, 1)
    return [(anchor - timedelta(days=offset)).isoformat() for offset in range(days)]


def _build_hourly_timeline(
    desktop_sessions: list[dict[str, Any]],
    browser_sessions: list[dict[str, Any]],
    idle_sessions: list[dict[str, Any]],
    categories: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    """Aggregate productive, distracting, communication, and idle minutes by hour (0-23)."""
    buckets = {
        h: {
            "hour": f"{h:02d}:00",
            "productive_minutes": 0.0,
            "communication_minutes": 0.0,
            "distracting_minutes": 0.0,
            "idle_minutes": 0.0,
            "top_source": "",
        }
        for h in range(24)
    }

    def _parse_hour(raw_ts: str) -> int:
        s = raw_ts.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.hour

    for s in desktop_sessions:
        exe = str(s.get("executable_name", "")).lower()
        if exe in BROWSER_EXECUTABLES and browser_sessions:
            continue
        try:
            hr = _parse_hour(s["start_time"])
        except ValueError:
            continue
        mins = max(0.0, float(s.get("duration_seconds", 0.0))) / 60.0
        cat = categories.get(exe, {}).get("category", "Neutral")
        if cat == "Productive":
            buckets[hr]["productive_minutes"] += mins
        elif cat == "Communication":
            buckets[hr]["communication_minutes"] += mins
        elif cat == "Entertainment":
            buckets[hr]["distracting_minutes"] += mins
        if not buckets[hr]["top_source"]:
            buckets[hr]["top_source"] = s.get("app_name", "")

    for b in browser_sessions:
        try:
            hr = _parse_hour(b["start_time"])
        except ValueError:
            continue
        mins = max(0.0, float(b.get("duration_seconds", 0.0))) / 60.0
        tier = BROWSER_TO_UNIFIED_TIER.get(b.get("category", "Other"), "Neutral")
        if tier == "Productive":
            buckets[hr]["productive_minutes"] += mins
        elif tier == "Communication":
            buckets[hr]["communication_minutes"] += mins
        elif tier == "Entertainment":
            buckets[hr]["distracting_minutes"] += mins
        if not buckets[hr]["top_source"]:
            buckets[hr]["top_source"] = b.get("domain", "")

    for i in idle_sessions:
        try:
            hr = _parse_hour(i["start_time"])
        except ValueError:
            continue
        buckets[hr]["idle_minutes"] += max(0.0, float(i.get("duration_seconds", 0.0))) / 60.0

    for b in buckets.values():
        b["productive_minutes"] = round(b["productive_minutes"], 1)
        b["communication_minutes"] = round(b["communication_minutes"], 1)
        b["distracting_minutes"] = round(b["distracting_minutes"], 1)
        b["idle_minutes"] = round(b["idle_minutes"], 1)

    return list(buckets.values())


@router.post("/sessions", response_model=FocusSessionOut, status_code=status.HTTP_201_CREATED)
def save_focus_session(
    payload: FocusSessionCreate,
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> FocusSessionOut:
    """Save a completed Focus Mode session for the authenticated user."""
    start_s = payload.start_time.replace("Z", "+00:00")
    end_s = payload.end_time.replace("Z", "+00:00")
    start_dt = datetime.fromisoformat(start_s)
    end_dt = datetime.fromisoformat(end_s)
    if end_dt < start_dt:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_time cannot be earlier than start_time.",
        )

    uid = int(auth.user["id"])
    if payload.task_id is not None:
        task = db.get_study_task(payload.task_id)
        if task is None or int(task["user_id"]) != uid:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced study task not found.",
            )

    session_date = (
        start_dt.astimezone().strftime("%Y-%m-%d")
        if start_dt.tzinfo is not None
        else start_dt.strftime("%Y-%m-%d")
    )
    row = db.create_focus_session(
        user_id=uid,
        task_id=payload.task_id,
        mode=payload.mode,
        planned_minutes=payload.planned_minutes,
        actual_seconds=payload.actual_seconds,
        start_time=payload.start_time,
        end_time=payload.end_time,
        session_date=session_date,
        notes=payload.notes,
        client_session_id=payload.client_session_id,
    )
    return FocusSessionOut(**row)


@router.get("/sessions", response_model=list[FocusSessionOut])
def list_focus_sessions(
    target_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> list[FocusSessionOut]:
    """List saved Focus Mode sessions for the authenticated user."""
    rows = db.list_focus_sessions(int(auth.user["id"]), session_date=target_date)
    return [FocusSessionOut(**r) for r in rows]


@router.get("/overview")
def get_analytics_overview(
    target_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    range_type: str = Query(default="day", pattern=r"^(day|week|month|year)$"),
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> dict[str, Any]:
    """Return unified Desktop + Browser + Focus Mode analytics for the dashboard."""
    uid = int(auth.user["id"])
    anchor_date = target_date or date.today().isoformat()
    date_list = _dates_for_range(anchor_date, range_type)

    desktop_sessions: list[dict[str, Any]] = []
    desktop_switches: list[dict[str, Any]] = []
    idle_sessions: list[dict[str, Any]] = []
    browser_sessions: list[dict[str, Any]] = []
    focus_sessions: list[dict[str, Any]] = []

    for d in date_list:
        desktop_sessions.extend(db.get_sessions_by_date(d))
        desktop_switches.extend(db.get_switches_by_date(d, limit=500))
        idle_sessions.extend(db.get_idle_sessions_by_date(d))
        browser_sessions.extend(db.get_browser_sessions_by_date(d))
        focus_sessions.extend(db.list_focus_sessions(uid, session_date=d))

    categories = db.get_app_categories()
    unified = compute_unified_analytics(
        desktop_sessions, desktop_switches, idle_sessions, categories, browser_sessions
    )
    manual_focus_secs = sum(
        s["actual_seconds"] for s in focus_sessions if s["mode"] == "focus"
    )
    manual_break_secs = sum(
        s["actual_seconds"] for s in focus_sessions if s["mode"] != "focus"
    )

    pref = db.get_user_preferences(uid) or {}
    daily_target_min = int(pref.get("daily_focus_target_minutes", 240)) * len(date_list)
    total_work_secs = unified.total_observed_active_seconds + manual_focus_secs
    productive_secs = unified.productive_seconds + manual_focus_secs
    target_pct = min(
        100.0, round(((productive_secs / 60.0) / max(1, daily_target_min)) * 100.0, 1)
    )

    # Weekly 7-day trend for comparison charts
    weekly_trend = []
    for offset in range(6, -1, -1):
        d = (date.fromisoformat(anchor_date) - timedelta(days=offset)).isoformat()
        d_u = compute_unified_analytics(
            db.get_sessions_by_date(d),
            db.get_switches_by_date(d, limit=500),
            db.get_idle_sessions_by_date(d),
            categories,
            db.get_browser_sessions_by_date(d),
        )
        d_manual = sum(
            s["actual_seconds"]
            for s in db.list_focus_sessions(uid, session_date=d)
            if s["mode"] == "focus"
        )
        weekly_trend.append(
            {
                "date": d,
                "productive_minutes": round((d_u.productive_seconds + d_manual) / 60.0, 1),
                "distracting_minutes": round(d_u.entertainment_seconds / 60.0, 1),
                "focus_score": d_u.unified_focus_score or 0.0,
            }
        )

    hourly = _build_hourly_timeline(
        desktop_sessions, browser_sessions, idle_sessions, categories
    )

    return {
        "date": anchor_date,
        "range": range_type,
        "available_dates": db.get_available_dates(),
        "summary": {
            "unified_focus_score": unified.unified_focus_score,
            "desktop_focus_score": unified.desktop_focus.score,
            "browser_focus_score": unified.browser_focus_score,
            "insufficient_data": unified.insufficient_data,
            "total_work_seconds": round(total_work_secs, 1),
            "observed_active_seconds": unified.total_observed_active_seconds,
            "desktop_active_seconds": unified.desktop_active_seconds,
            "browser_active_seconds": unified.browser_active_seconds,
            "productive_seconds": round(productive_secs, 1),
            "communication_seconds": unified.communication_seconds,
            "distracting_seconds": unified.entertainment_seconds,
            "idle_seconds": unified.total_idle_seconds,
            "break_seconds": round(unified.total_idle_seconds + manual_break_secs, 1),
            "daily_target_minutes": daily_target_min,
            "daily_target_pct": target_pct,
            "desktop_switches": unified.desktop_switches,
            "browser_tab_switches": unified.browser_tab_switches,
        },
        "hourly_timeline": hourly,
        "weekly_trend": weekly_trend,
        "top_applications": unified.desktop_usage.top_applications if unified.desktop_usage else [],
        "top_domains": unified.top_domains,
        "browser_categories": unified.browser_category_totals,
        "distraction_indicators": [
            {"severity": i.severity, "title": i.title, "description": i.description}
            for i in unified.distraction_indicators
        ],
        "focus_sessions_count": len(focus_sessions),
    }


@router.get("/focus-dna")
def get_focus_dna(
    target_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    include_ai: bool = Query(default=False),
    language: Optional[str] = Query(default=None, pattern=r"^(en|te|hi|ta|ml|kn)$"),
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> dict[str, Any]:
    """Generate personalized Focus DNA profile and optional Groq AI insights."""
    uid = int(auth.user["id"])
    anchor = target_date or date.today().isoformat()
    dates = _dates_for_range(anchor, "week")

    desktop_sessions: list[dict[str, Any]] = []
    desktop_switches: list[dict[str, Any]] = []
    idle_sessions: list[dict[str, Any]] = []
    browser_sessions: list[dict[str, Any]] = []
    focus_sessions: list[dict[str, Any]] = []

    for d in dates:
        desktop_sessions.extend(db.get_sessions_by_date(d))
        desktop_switches.extend(db.get_switches_by_date(d, limit=500))
        idle_sessions.extend(db.get_idle_sessions_by_date(d))
        browser_sessions.extend(db.get_browser_sessions_by_date(d))
        focus_sessions.extend(db.list_focus_sessions(uid, session_date=d))

    categories = db.get_app_categories()
    unified = compute_unified_analytics(
        desktop_sessions, desktop_switches, idle_sessions, categories, browser_sessions
    )
    hourly = _build_hourly_timeline(
        desktop_sessions, browser_sessions, idle_sessions, categories
    )

    peak_bucket = max(hourly, key=lambda b: b["productive_minutes"])
    total_active = max(1.0, unified.total_observed_active_seconds)
    prod_ratio = round(min(100.0, (unified.productive_seconds / total_active) * 100.0), 1)
    distraction_resistance = round(
        max(0.0, 100.0 - (unified.entertainment_seconds / total_active) * 100.0), 1
    )
    switching_resilience = round(
        max(0.0, 100.0 - min(100.0, unified.combined_switches_per_hour * 1.5)), 1
    )
    deep_work_consistency = round(
        min(100.0, len([s for s in focus_sessions if s["actual_seconds"] >= 900]) * 20.0 + prod_ratio * 0.4),
        1,
    )
    browser_balance = round(
        (unified.browser_active_seconds / total_active) * 100.0
        if unified.total_observed_active_seconds > 0
        else 0.0,
        1,
    )

    if prod_ratio >= 75 and switching_resilience >= 70:
        archetype = "Deep-Work Architect"
    elif prod_ratio >= 55:
        archetype = "Balanced Builder"
    elif unified.total_observed_active_seconds < 60:
        archetype = "Awaiting Activity Data"
    else:
        archetype = "Context-Switching Explorer"

    pref = db.get_user_preferences(uid) or {}
    ai_consent = bool(pref.get("ai_consent", 0))
    resolved_lang = language or pref.get("language") or "en"
    api_configured, api_msg = get_api_status()

    ai_report_data: Optional[dict[str, Any]] = None
    if include_ai:
        payload = build_unified_payload(unified, anchor)
        res = generate_productivity_report(
            payload=payload,
            user_consent=ai_consent,
            language=resolved_lang,
        )
        ai_report_data = {
            "success": res.success,
            "report_markdown": res.report_markdown,
            "structured_report": res.structured_report,
            "language": resolved_lang,
            "model_used": res.model_used,
            "error_message": res.error_message,
            "generated_at": res.generated_at.isoformat() if res.generated_at else None,
        }

    return {
        "date": anchor,
        "archetype": archetype,
        "peak_focus_hour": peak_bucket["hour"] if peak_bucket["productive_minutes"] > 0 else "Insufficient Data",
        "dimensions": {
            "deep_work_consistency": deep_work_consistency,
            "distraction_resistance": distraction_resistance,
            "switching_resilience": switching_resilience,
            "productive_ratio": prod_ratio,
            "browser_share": browser_balance,
        },
        "ai_status": {
            "configured": api_configured,
            "message": api_msg,
            "user_consent": ai_consent,
        },
        "ai_report": ai_report_data,
    }


@router.get("/monitor/status")
def get_monitor_status(
    auth: AuthenticatedContext = Depends(get_current_auth),
    tracker=Depends(get_tracker),
    sync_manager=Depends(get_sync_manager),
) -> dict[str, Any]:
    """Return live Milestone 1 desktop tracker & browser receiver status."""
    desktop_live = tracker.get_live_status() if tracker else {"status": "unavailable"}
    if desktop_live.get("session_start_time"):
        desktop_live["session_start_time"] = desktop_live["session_start_time"].isoformat()
    if desktop_live.get("split_screen") is not None:
        ss = desktop_live["split_screen"]
        desktop_live["split_screen"] = {
            "is_split_screen": ss.is_split_screen,
            "layout_type": ss.layout_type,
            "windows_count": len(ss.windows),
        }

    rx = sync_manager.get_status() if sync_manager else {"receiver_running": False}
    if rx.get("last_sync_at"):
        rx["last_sync_at"] = rx["last_sync_at"].isoformat()
    if sync_manager:
        rx["pairing_token"] = sync_manager.pairing_token

    return {"desktop": desktop_live, "browser_receiver": rx}


@router.post("/monitor/{action}")
def control_desktop_monitor(
    action: str,
    auth: AuthenticatedContext = Depends(get_current_auth),
    tracker=Depends(get_tracker),
) -> dict[str, str]:
    """Start, pause, resume, or stop the Milestone 1 desktop ActivityTracker."""
    if tracker is None:
        raise HTTPException(status_code=503, detail="Desktop tracker not initialized.")
    if action == "start":
        tracker.start()
    elif action == "pause":
        tracker.pause()
    elif action == "resume":
        tracker.resume()
    elif action == "stop":
        tracker.stop()
    else:
        raise HTTPException(status_code=400, detail="Unsupported monitor action.")
    return {"status": tracker.status}


@router.get("/breaks")
def get_smart_break_summary(
    target_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> dict[str, Any]:
    """Return Smart Break recommendations, focus vs. break totals, and history."""
    return get_break_summary(db, int(auth.user["id"]), anchor_date=target_date)


@router.get("/achievements")
def get_streaks_and_achievements(
    target_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    auth: AuthenticatedContext = Depends(get_current_auth),
    db: DatabaseManager = Depends(get_db),
) -> dict[str, Any]:
    """Evaluate and return streaks, 8 achievement badges, heatmap, and records."""
    return evaluate_and_get_achievements(
        db, int(auth.user["id"]), anchor_date=target_date, month=month
    )

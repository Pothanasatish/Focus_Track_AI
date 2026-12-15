"""
Smart Break & Recovery Assistant + Productivity Streaks & Achievements service.

Computes genuine break recommendations, daily/weekly focus vs. break
summaries, consecutive-day streaks, 8 achievement badges (persisted with
duplicate prevention), monthly calendar heatmap, and personal records.
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Any, Optional

from database.db_manager import DatabaseManager

ACHIEVEMENT_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "badge_key": "first_focus_session",
        "title": "First Focus Session",
        "description": "Complete your first recorded focus session.",
        "category": "Milestone",
    },
    {
        "badge_key": "first_daily_goal",
        "title": "First Daily Goal Completed",
        "description": "Reach your daily focus target for the first time.",
        "category": "Goal",
    },
    {
        "badge_key": "streak_3_days",
        "title": "3-Day Focus Streak",
        "description": "Hit your daily focus goal for 3 consecutive days.",
        "category": "Streak",
    },
    {
        "badge_key": "streak_5_days",
        "title": "5-Day Focus Streak",
        "description": "Hit your daily focus goal for 5 consecutive days.",
        "category": "Streak",
    },
    {
        "badge_key": "streak_7_days",
        "title": "7-Day Focus Streak",
        "description": "Hit your daily focus goal for 7 consecutive days.",
        "category": "Streak",
    },
    {
        "badge_key": "total_focus_10h",
        "title": "10 Hours of Total Focus",
        "description": "Accumulate 10 hours (600 minutes) of completed focus sessions.",
        "category": "Endurance",
    },
    {
        "badge_key": "total_focus_25h",
        "title": "25 Hours of Total Focus",
        "description": "Accumulate 25 hours (1,500 minutes) of completed focus sessions.",
        "category": "Endurance",
    },
    {
        "badge_key": "weekly_goal_champion",
        "title": "Weekly Goal Champion",
        "description": "Achieve your daily focus goal on at least 5 days within a 7-day window.",
        "category": "Mastery",
    },
)


def get_break_summary(
    db: DatabaseManager,
    user_id: int,
    anchor_date: Optional[str] = None,
) -> dict[str, Any]:
    """Compute Smart Break recommendations and daily/weekly focus vs. break summaries."""
    today_str = anchor_date or date.today().isoformat()
    anchor_dt = date.fromisoformat(today_str)
    week_dates = {(anchor_dt - timedelta(days=i)).isoformat() for i in range(7)}

    pref = db.get_user_preferences(user_id) or {}
    focus_interval = int(pref.get("focus_interval_minutes", 25))
    short_break_mins = int(pref.get("short_break_minutes", 5))
    long_break_mins = int(pref.get("long_break_minutes", 15))

    all_sessions = db.list_focus_sessions(user_id)  # newest first
    focus_list = [s for s in all_sessions if s["mode"] == "focus"]
    break_list = [s for s in all_sessions if s["mode"] in ("short_break", "long_break")]

    today_focus_secs = sum(s["actual_seconds"] for s in focus_list if s["session_date"] == today_str)
    today_breaks = [s for s in break_list if s["session_date"] == today_str]
    today_break_secs = sum(s["actual_seconds"] for s in today_breaks)

    week_focus_secs = sum(s["actual_seconds"] for s in focus_list if s["session_date"] in week_dates)
    week_breaks = [s for s in break_list if s["session_date"] in week_dates]
    week_break_secs = sum(s["actual_seconds"] for s in week_breaks)

    # Continuous focus since the most recent break
    continuous_focus_secs = 0.0
    focus_sessions_since_long_break = 0
    for sess in all_sessions:
        if sess["mode"] == "long_break":
            break
        if sess["mode"] == "short_break":
            continue
        if sess["mode"] == "focus":
            focus_sessions_since_long_break += 1

    for sess in all_sessions:
        if sess["mode"] in ("short_break", "long_break"):
            break
        if sess["mode"] == "focus":
            continuous_focus_secs += float(sess["actual_seconds"])

    last_focus = focus_list[0] if focus_list else None
    unfinished_task = None
    if last_focus and last_focus.get("task_id"):
        task = db.get_study_task(int(last_focus["task_id"]))
        if task and int(task["user_id"]) == user_id and task["status"] != "completed":
            unfinished_task = {"id": task["id"], "title": task["title"], "status": task["status"]}

    if unfinished_task is None:
        open_tasks = [t for t in db.list_study_tasks(user_id) if t["status"] != "completed"]
        if open_tasks:
            unfinished_task = {
                "id": open_tasks[0]["id"],
                "title": open_tasks[0]["title"],
                "status": open_tasks[0]["status"],
            }

    threshold_secs = focus_interval * 60
    should_recommend = continuous_focus_secs >= threshold_secs and threshold_secs > 0
    if focus_sessions_since_long_break >= 3 or continuous_focus_secs >= threshold_secs * 2:
        rec_mode = "long_break"
        rec_minutes = long_break_mins
        reason = (
            f"You completed {round(continuous_focus_secs / 60, 1)}m of focus across "
            f"{focus_sessions_since_long_break} session(s). Take a {long_break_mins}m long break to recharge."
        )
    elif should_recommend:
        rec_mode = "short_break"
        rec_minutes = short_break_mins
        reason = (
            f"You focused continuously for {round(continuous_focus_secs / 60, 1)}m "
            f"(target interval: {focus_interval}m). A {short_break_mins}m short break is recommended."
        )
    else:
        rec_mode = "short_break"
        rec_minutes = short_break_mins
        reason = (
            f"Complete {focus_interval}m of focus to trigger your next {short_break_mins}m break recommendation."
        )

    return {
        "date": today_str,
        "preferences": {
            "focus_interval_minutes": focus_interval,
            "short_break_minutes": short_break_mins,
            "long_break_minutes": long_break_mins,
        },
        "recommendation": {
            "should_recommend": should_recommend,
            "recommended_mode": rec_mode,
            "recommended_minutes": rec_minutes,
            "continuous_focus_minutes": round(continuous_focus_secs / 60.0, 1),
            "reason": reason,
            "unfinished_task": unfinished_task,
        },
        "last_focus_session": last_focus,
        "today": {
            "total_breaks": len(today_breaks),
            "focus_minutes": round(today_focus_secs / 60.0, 1),
            "break_minutes": round(today_break_secs / 60.0, 1),
        },
        "weekly": {
            "total_breaks": len(week_breaks),
            "focus_minutes": round(week_focus_secs / 60.0, 1),
            "break_minutes": round(week_break_secs / 60.0, 1),
        },
        "recent_breaks": break_list[:10],
    }


def _compute_streaks(
    qualifying_dates: set[str],
    anchor_date: date,
) -> tuple[int, int]:
    """
    Calculate (current_streak, longest_streak) from qualifying YYYY-MM-DD dates.

    Current streak counts consecutive qualifying days ending on `anchor_date`,
    or `anchor_date - 1 day` if today's goal is still in progress.
    """
    if not qualifying_dates:
        return 0, 0

    sorted_days = sorted(date.fromisoformat(d) for d in qualifying_dates)

    # Longest streak across all history
    longest = 1
    run = 1
    for i in range(1, len(sorted_days)):
        if (sorted_days[i] - sorted_days[i - 1]).days == 1:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 1

    # Current streak anchored to today (or yesterday if today not yet met)
    current = 0
    cursor = anchor_date if anchor_date.isoformat() in qualifying_dates else (anchor_date - timedelta(days=1))
    while cursor.isoformat() in qualifying_dates:
        current += 1
        cursor -= timedelta(days=1)

    return current, longest


def evaluate_and_get_achievements(
    db: DatabaseManager,
    user_id: int,
    anchor_date: Optional[str] = None,
    month: Optional[str] = None,
) -> dict[str, Any]:
    """
    Evaluate streaks, unlock earned badges in SQLite, build monthly calendar
    heatmap, and compute personal records from stored focus_sessions.
    """
    today_str = anchor_date or date.today().isoformat()
    anchor_dt = date.fromisoformat(today_str)
    target_month = month or today_str[:7]  # YYYY-MM

    pref = db.get_user_preferences(user_id) or {}
    daily_target_mins = max(1, int(pref.get("daily_focus_target_minutes", 240)))

    focus_sessions = [
        s for s in db.list_focus_sessions(user_id) if s["mode"] == "focus"
    ]

    daily_seconds: dict[str, float] = {}
    longest_session_secs = 0.0
    for s in focus_sessions:
        d = s["session_date"]
        secs = float(s["actual_seconds"])
        daily_seconds[d] = daily_seconds.get(d, 0.0) + secs
        if secs > longest_session_secs:
            longest_session_secs = secs

    total_focus_mins = round(sum(daily_seconds.values()) / 60.0, 1)
    highest_daily_mins = round(max(daily_seconds.values(), default=0.0) / 60.0, 1)

    qualifying_dates = {
        d for d, secs in daily_seconds.items() if (secs / 60.0) >= daily_target_mins
    }
    current_streak, longest_streak = _compute_streaks(qualifying_dates, anchor_dt)

    # Weekly Goal Champion: >= 5 qualifying days in any 7-day rolling window
    weekly_champion = False
    if len(qualifying_dates) >= 5:
        q_sorted = sorted(date.fromisoformat(d) for d in qualifying_dates)
        for i in range(len(q_sorted) - 4):
            if (q_sorted[i + 4] - q_sorted[i]).days <= 6:
                weekly_champion = True
                break

    # Evaluate and persist earned badges (INSERT OR IGNORE prevents duplicates)
    conditions = {
        "first_focus_session": len(focus_sessions) >= 1,
        "first_daily_goal": len(qualifying_dates) >= 1,
        "streak_3_days": longest_streak >= 3,
        "streak_5_days": longest_streak >= 5,
        "streak_7_days": longest_streak >= 7,
        "total_focus_10h": total_focus_mins >= 600.0,
        "total_focus_25h": total_focus_mins >= 1500.0,
        "weekly_goal_champion": weekly_champion,
    }

    newly_unlocked_keys: list[str] = []
    for meta in ACHIEVEMENT_CATALOG:
        key = meta["badge_key"]
        if conditions.get(key):
            created, _ = db.unlock_achievement(
                user_id, key, meta["title"], meta["description"]
            )
            if created:
                newly_unlocked_keys.append(key)

    unlocked_rows = {
        row["badge_key"]: row for row in db.list_user_achievements(user_id)
    }

    badges: list[dict[str, Any]] = []
    for meta in ACHIEVEMENT_CATALOG:
        key = meta["badge_key"]
        row = unlocked_rows.get(key)
        badges.append(
            {
                "badge_key": key,
                "title": meta["title"],
                "description": meta["description"],
                "category": meta["category"],
                "unlocked": row is not None,
                "unlocked_at": row["unlocked_at"] if row else None,
            }
        )

    # Next achievement progress
    progress_map = {
        "first_focus_session": (min(1, len(focus_sessions)), 1, "sessions"),
        "first_daily_goal": (min(1, len(qualifying_dates)), 1, "goals"),
        "streak_3_days": (min(3, current_streak), 3, "days"),
        "streak_5_days": (min(5, current_streak), 5, "days"),
        "streak_7_days": (min(7, current_streak), 7, "days"),
        "total_focus_10h": (min(600, int(total_focus_mins)), 600, "min"),
        "total_focus_25h": (min(1500, int(total_focus_mins)), 1500, "min"),
        "weekly_goal_champion": (min(5, len(qualifying_dates)), 5, "goal days"),
    }
    next_badge = None
    for b in badges:
        if not b["unlocked"]:
            cur, tgt, unit = progress_map[b["badge_key"]]
            next_badge = {
                "badge_key": b["badge_key"],
                "title": b["title"],
                "current": cur,
                "target": tgt,
                "unit": unit,
                "progress_pct": round((cur / max(1, tgt)) * 100.0, 1),
            }
            break

    # Monthly Calendar Heatmap
    year_num, month_num = map(int, target_month.split("-"))
    _, num_days = calendar.monthrange(year_num, month_num)
    heatmap_days: list[dict[str, Any]] = []
    for day_num in range(1, num_days + 1):
        d_str = f"{year_num:04d}-{month_num:02d}-{day_num:02d}"
        mins = round(daily_seconds.get(d_str, 0.0) / 60.0, 1)
        goal_met = d_str in qualifying_dates
        ratio = mins / daily_target_mins if daily_target_mins > 0 else 0.0
        if mins <= 0:
            intensity = 0
        elif ratio < 0.25:
            intensity = 1
        elif ratio < 0.60:
            intensity = 2
        elif ratio < 1.0:
            intensity = 3
        else:
            intensity = 4

        heatmap_days.append(
            {
                "date": d_str,
                "day": day_num,
                "focus_minutes": mins,
                "goal_met": goal_met,
                "is_streak_day": goal_met,
                "intensity": intensity,
            }
        )

    return {
        "date": today_str,
        "month": target_month,
        "daily_target_minutes": daily_target_mins,
        "streaks": {
            "current_streak": current_streak,
            "longest_streak": longest_streak,
            "qualifying_days_total": len(qualifying_dates),
        },
        "personal_records": {
            "longest_focus_session_minutes": round(longest_session_secs / 60.0, 1),
            "highest_daily_focus_minutes": highest_daily_mins,
            "longest_streak_days": longest_streak,
            "total_completed_focus_sessions": len(focus_sessions),
            "total_focus_hours": round(total_focus_mins / 60.0, 2),
        },
        "summary": {
            "unlocked_count": len(unlocked_rows),
            "total_badges": len(ACHIEVEMENT_CATALOG),
            "newly_unlocked": newly_unlocked_keys,
            "next_achievement": next_badge,
        },
        "badges": badges,
        "calendar_heatmap": heatmap_days,
    }

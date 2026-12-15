"""
Automated tests for Feature 6 (Smart Break & Recovery Assistant) and
Feature 7 (Productivity Streaks & Achievement System).
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app


@pytest.fixture()
def client(tmp_path: Path):
    app = create_app(db_path=str(tmp_path / "m2_features.db"), start_receiver=False)
    with TestClient(app) as tc:
        yield tc


def _auth_headers(client: TestClient, email: str = "feat@example.com") -> dict[str, str]:
    client.post(
        "/auth/register",
        json={"email": email, "full_name": "Feature Tester", "password": "Password123!"},
    )
    login = client.post(
        "/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_smart_break_recommendations_custom_intervals_and_dedup(client: TestClient) -> None:
    headers = _auth_headers(client, "breaks@example.com")

    # Customize focus/break intervals and create an unfinished task
    pref = client.patch(
        "/users/me",
        headers=headers,
        json={
            "focus_interval_minutes": 20,
            "short_break_minutes": 7,
            "long_break_minutes": 18,
        },
    )
    assert pref.status_code == 200
    assert pref.json()["preferences"]["short_break_minutes"] == 7

    task = client.post(
        "/study/tasks",
        headers=headers,
        json={"title": "Finish Milestone 2 Docs", "status": "in_progress"},
    ).json()

    # Log a 25-minute focus session (> 20m custom interval)
    day = "2026-11-30"
    s1 = client.post(
        "/analytics/sessions",
        headers=headers,
        json={
            "task_id": task["id"],
            "mode": "focus",
            "planned_minutes": 20,
            "actual_seconds": 1500,
            "start_time": f"{day}T09:00:00Z",
            "end_time": f"{day}T09:25:00Z",
            "client_session_id": "focus-1",
        },
    )
    assert s1.status_code == 201

    brk_summary = client.get(f"/analytics/breaks?target_date={day}", headers=headers).json()
    assert brk_summary["recommendation"]["should_recommend"] is True
    assert brk_summary["recommendation"]["recommended_mode"] == "short_break"
    assert brk_summary["recommendation"]["recommended_minutes"] == 7
    assert brk_summary["recommendation"]["unfinished_task"]["title"] == "Finish Milestone 2 Docs"

    # Save a break session and test duplicate prevention via client_session_id
    b_payload = {
        "mode": "short_break",
        "planned_minutes": 7,
        "actual_seconds": 420,
        "start_time": f"{day}T09:25:00Z",
        "end_time": f"{day}T09:32:00Z",
        "client_session_id": "break-dup-1",
    }
    b1 = client.post("/analytics/sessions", headers=headers, json=b_payload)
    b2 = client.post("/analytics/sessions", headers=headers, json=b_payload)
    assert b1.status_code == 201 and b2.status_code == 201
    assert b1.json()["id"] == b2.json()["id"]

    after_brk = client.get(f"/analytics/breaks?target_date={day}", headers=headers).json()
    assert after_brk["today"]["total_breaks"] == 1
    assert after_brk["today"]["break_minutes"] == 7.0
    assert after_brk["today"]["focus_minutes"] == 25.0
    assert after_brk["recommendation"]["should_recommend"] is False


def test_streaks_achievements_reset_heatmap_and_records(client: TestClient) -> None:
    headers = _auth_headers(client, "ach@example.com")

    # Set daily focus target to 60 minutes for deterministic streak testing
    client.patch("/users/me", headers=headers, json={"daily_focus_target_minutes": 60})

    # Log 3 consecutive qualifying days (Nov 25, 26, 27), skip Nov 28, then Nov 29 & 30
    days_and_mins = [
        ("2026-11-25", 70),
        ("2026-11-26", 80),
        ("2026-11-27", 90),
        # 2026-11-28 missed -> streak resets!
        ("2026-11-29", 65),
        ("2026-11-30", 75),
    ]
    for idx, (d, mins) in enumerate(days_and_mins):
        res = client.post(
            "/analytics/sessions",
            headers=headers,
            json={
                "mode": "focus",
                "planned_minutes": mins,
                "actual_seconds": mins * 60,
                "start_time": f"{d}T10:00:00",
                "end_time": f"{d}T11:10:00",
                "client_session_id": f"streak-sess-{idx}",
            },
        )
        assert res.status_code == 201

    ach1 = client.get(
        "/analytics/achievements?target_date=2026-11-30&month=2026-11",
        headers=headers,
    ).json()

    # Streak reset on Nov 28 -> current_streak = 2 (Nov 29-30), longest_streak = 3 (Nov 25-27)
    assert ach1["streaks"]["current_streak"] == 2
    assert ach1["streaks"]["longest_streak"] == 3

    unlocked_keys = {b["badge_key"] for b in ach1["badges"] if b["unlocked"]}
    assert "first_focus_session" in unlocked_keys
    assert "first_daily_goal" in unlocked_keys
    assert "streak_3_days" in unlocked_keys
    assert "streak_7_days" not in unlocked_keys

    # Personal records
    rec = ach1["personal_records"]
    assert rec["longest_focus_session_minutes"] == 90.0
    assert rec["highest_daily_focus_minutes"] == 90.0
    assert rec["total_completed_focus_sessions"] == 5
    assert rec["total_focus_hours"] == round((70 + 80 + 90 + 65 + 75) / 60.0, 2)

    # Calendar heatmap accuracy for 2026-11
    hm = {d["date"]: d for d in ach1["calendar_heatmap"]}
    assert len(hm) == 30
    assert hm["2026-11-27"]["goal_met"] is True
    assert hm["2026-11-27"]["intensity"] == 4
    assert hm["2026-11-28"]["focus_minutes"] == 0.0
    assert hm["2026-11-28"]["intensity"] == 0

    # Re-evaluating must NOT create duplicate badges
    ach2 = client.get(
        "/analytics/achievements?target_date=2026-11-30&month=2026-11",
        headers=headers,
    ).json()
    assert ach2["summary"]["newly_unlocked"] == []
    assert ach2["summary"]["unlocked_count"] == ach1["summary"]["unlocked_count"]

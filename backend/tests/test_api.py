"""
Comprehensive FastAPI backend test suite for FocusTrack AI Milestone 2.

Covers all 14 required backend test scenarios using an isolated temporary
SQLite database and FastAPI TestClient.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app


@pytest.fixture()
def client(tmp_path: Path):
    app = create_app(db_path=str(tmp_path / "m2_test.db"), start_receiver=False)
    with TestClient(app) as tc:
        yield tc


def _register_and_login(
    client: TestClient,
    email: str = "student@example.com",
    full_name: str = "Student User",
    password: str = "StrongPass123!",
) -> tuple[dict, str]:
    reg = client.post(
        "/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert reg.status_code == 201
    login = client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    data = login.json()
    return data["user"], data["access_token"]


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["schema_version"] == 5


def test_registration_duplicate_login_and_invalid_credentials(client: TestClient) -> None:
    reg = client.post(
        "/auth/register",
        json={
            "email": "alice@example.com",
            "full_name": "Alice",
            "password": "Password123!",
        },
    )
    assert reg.status_code == 201
    assert "password_hash" not in reg.json()

    dup = client.post(
        "/auth/register",
        json={
            "email": "alice@example.com",
            "full_name": "Alice Duplicate",
            "password": "Password123!",
        },
    )
    assert dup.status_code == 409

    bad_login = client.post(
        "/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401


def test_jwt_authorization_logout_and_revoked_token_rejection(client: TestClient) -> None:
    assert client.get("/users/me").status_code == 401
    assert client.get("/users/me", headers={"Authorization": "Bearer bad.jwt"}).status_code == 401

    _, token = _register_and_login(client, email="bob@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/users/me", headers=headers).status_code == 200

    logout = client.post("/auth/logout", headers=headers)
    assert logout.status_code == 200

    # Revoked token must be rejected
    assert client.get("/users/me", headers=headers).status_code == 401


def test_profile_update_user_ownership_and_account_deletion(client: TestClient) -> None:
    user1, tok1 = _register_and_login(client, email="u1@example.com", full_name="User One")
    user2, tok2 = _register_and_login(client, email="u2@example.com", full_name="User Two")
    h1 = {"Authorization": f"Bearer {tok1}"}
    h2 = {"Authorization": f"Bearer {tok2}"}

    # PUT /users/me (full replacement)
    put_res = client.put(
        "/users/me",
        headers=h1,
        json={
            "full_name": "User One Updated",
            "avatar_color": "#78D8F2",
            "onboarding_completed": True,
            "productivity_goals": ["Deep Work", "Exam Prep"],
            "daily_focus_target_minutes": 300,
            "work_start_hour": "08:30",
            "work_end_hour": "17:30",
            "theme": "dark",
            "ai_consent": True,
        },
    )
    assert put_res.status_code == 200
    assert put_res.json()["onboarding_completed"] is True
    assert put_res.json()["preferences"]["daily_focus_target_minutes"] == 300

    # PATCH /users/me (partial)
    patch_res = client.patch("/users/me", headers=h1, json={"theme": "light"})
    assert patch_res.status_code == 200
    assert patch_res.json()["preferences"]["theme"] == "light"

    # Ownership: User 1 cannot access User 2 by ID, and GET /users returns only User 1
    assert client.get(f"/users/{user2['id']}", headers=h1).status_code == 403
    assert client.get(f"/users/{user1['id']}", headers=h1).status_code == 200
    listed = client.get("/users", headers=h1).json()
    assert len(listed) == 1 and listed[0]["id"] == user1["id"]

    # Account deletion revokes active token
    del_res = client.delete("/users/me", headers=h2)
    assert del_res.status_code == 200
    assert client.get("/users/me", headers=h2).status_code == 401


def test_task_crud_ownership_focus_sessions_daily_report_and_focus_dna(client: TestClient) -> None:
    _, tok1 = _register_and_login(client, email="t1@example.com")
    _, tok2 = _register_and_login(client, email="t2@example.com")
    h1 = {"Authorization": f"Bearer {tok1}"}
    h2 = {"Authorization": f"Bearer {tok2}"}

    # Create task
    create_res = client.post(
        "/study/tasks",
        headers=h1,
        json={
            "title": "Implement FastAPI JWT",
            "description": "Milestone 2 auth module",
            "status": "todo",
            "priority": "high",
            "due_date": "2026-11-28",
            "estimated_minutes": 45,
        },
    )
    assert create_res.status_code == 201
    task_id = create_res.json()["id"]

    # User 2 cannot modify or delete User 1's task
    assert client.patch(f"/study/tasks/{task_id}", headers=h2, json={"status": "completed"}).status_code == 404
    assert client.delete(f"/study/tasks/{task_id}", headers=h2).status_code == 404

    # Update to completed
    upd = client.patch(f"/study/tasks/{task_id}", headers=h1, json={"status": "completed"})
    assert upd.status_code == 200
    assert upd.json()["completed_at"] is not None

    # Save focus session
    sess = client.post(
        "/analytics/sessions",
        headers=h1,
        json={
            "task_id": task_id,
            "mode": "focus",
            "planned_minutes": 25,
            "actual_seconds": 1500,
            "start_time": "2026-11-28T10:00:00Z",
            "end_time": "2026-11-28T10:25:00Z",
            "notes": "Completed auth endpoints",
        },
    )
    assert sess.status_code == 201

    # Daily report
    report = client.get("/study/daily-report?target_date=2026-11-28", headers=h1)
    assert report.status_code == 200
    rep_json = report.json()
    assert rep_json["tasks"]["completed"] == 1
    assert rep_json["focus_sessions"]["manual_focus_minutes"] == 25.0

    # Overview & Focus DNA
    overview = client.get("/analytics/overview?target_date=2026-11-28&range_type=day", headers=h1)
    assert overview.status_code == 200
    assert len(overview.json()["hourly_timeline"]) == 24

    dna = client.get("/analytics/focus-dna?target_date=2026-11-28", headers=h1)
    assert dna.status_code == 200
    assert "dimensions" in dna.json()

    # Delete task
    assert client.delete(f"/study/tasks/{task_id}", headers=h1).status_code == 200
    assert client.get("/study/tasks", headers=h1).json() == []

"""
Unit tests for SQLite persistence (DatabaseManager) and ActivityTracker
session & switching lifecycle (Phase 3).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from database.db_manager import DatabaseManager
from database.models import ApplicationSession, ApplicationSwitch, IdleSession
from monitor.activity_tracker import ActivityTracker
from monitor.idle_detector import IdleDetector
from monitor.window_monitor import ForegroundAppInfo


def test_database_session_insert_and_aggregation(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "test.db")
    day = "2026-11-26"
    t0 = datetime(2026, 11, 26, 10, 0, 0)

    db.insert_application_session(
        ApplicationSession(
            app_name="Visual Studio Code",
            executable_name="code.exe",
            start_time=t0,
            end_time=t0 + timedelta(minutes=10),
            duration_seconds=600.0,
            session_date=day,
        )
    )
    db.insert_application_session(
        ApplicationSession(
            app_name="Visual Studio Code",
            executable_name="code.exe",
            start_time=t0 + timedelta(minutes=15),
            end_time=t0 + timedelta(minutes=20),
            duration_seconds=300.0,
            session_date=day,
        )
    )
    db.insert_application_session(
        ApplicationSession(
            app_name="Google Chrome",
            executable_name="chrome.exe",
            start_time=t0 + timedelta(minutes=10),
            end_time=t0 + timedelta(minutes=15),
            duration_seconds=300.0,
            session_date=day,
        )
    )

    sessions = db.get_sessions_by_date(day)
    assert len(sessions) == 3

    summary = db.get_app_usage_summary(day)
    assert len(summary) == 2
    assert summary[0]["app_name"] == "Visual Studio Code"
    assert summary[0]["total_seconds"] == 900.0
    assert summary[0]["session_count"] == 2
    assert summary[0]["category"] == "Productive"
    assert summary[1]["app_name"] == "Google Chrome"
    assert summary[1]["total_seconds"] == 300.0


def test_database_switches_idle_and_categories(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "test.db")
    day = "2026-11-26"
    t0 = datetime(2026, 11, 26, 11, 0, 0)

    db.insert_application_switch(
        ApplicationSwitch(
            from_app="Visual Studio Code",
            from_executable="code.exe",
            to_app="Google Chrome",
            to_executable="chrome.exe",
            switch_time=t0,
            switch_date=day,
        )
    )
    db.insert_application_switch(
        ApplicationSwitch(
            from_app="Visual Studio Code",
            from_executable="code.exe",
            to_app="Google Chrome",
            to_executable="chrome.exe",
            switch_time=t0 + timedelta(seconds=30),
            switch_date=day,
        )
    )

    switches = db.get_switches_by_date(day)
    assert len(switches) == 2

    freq = db.get_frequent_transitions(day)
    assert freq[0]["from_app"] == "Visual Studio Code"
    assert freq[0]["to_app"] == "Google Chrome"
    assert freq[0]["transition_count"] == 2

    db.insert_idle_session(
        IdleSession(
            start_time=t0,
            end_time=t0 + timedelta(minutes=4),
            duration_seconds=240.0,
            session_date=day,
        )
    )
    idle_rows = db.get_idle_sessions_by_date(day)
    assert len(idle_rows) == 1
    assert idle_rows[0]["duration_seconds"] == 240.0

    db.upsert_app_category("chrome.exe", "Google Chrome", "Entertainment")
    cats = db.get_app_categories()
    assert cats["chrome.exe"]["category"] == "Entertainment"

    db.clear_history(target_date=day)
    assert db.get_sessions_by_date(day) == []
    assert db.get_switches_by_date(day) == []
    assert db.get_idle_sessions_by_date(day) == []
    # Categories must remain intact after clearing history
    assert "chrome.exe" in db.get_app_categories()


def test_activity_tracker_session_and_switching_lifecycle(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "tracker.db")

    vscode = ForegroundAppInfo(hwnd=1, pid=10, app_name="Visual Studio Code", executable_name="code.exe")
    chrome = ForegroundAppInfo(hwnd=2, pid=20, app_name="Google Chrome", executable_name="chrome.exe")
    sequence = iter([vscode, vscode, chrome, vscode])

    tracker = ActivityTracker(
        db_manager=db,
        foreground_provider=lambda: next(sequence, vscode),
        idle_detector=IdleDetector(180, idle_seconds_provider=lambda: 0.0),
    )
    # Put tracker in running state without spawning background thread for deterministic test
    tracker._status = "running"

    t0 = datetime(2026, 11, 26, 9, 0, 0)
    tracker.process_tick(now=t0)
    tracker.process_tick(now=t0 + timedelta(seconds=30))  # same app -> no duplicate session
    tracker.process_tick(now=t0 + timedelta(seconds=60))  # switch to Chrome
    tracker.process_tick(now=t0 + timedelta(seconds=75))  # rapid switch back to VS Code

    live = tracker.get_live_status(now=t0 + timedelta(seconds=80))
    assert live["current_app"] == "Visual Studio Code"
    assert live["current_session_duration"] == 5.0
    assert live["switches_count"] == 2

    # Clean shutdown closes the final active session
    tracker._close_current_session_locked(t0 + timedelta(seconds=85))
    tracker._status = "stopped"

    day = "2026-11-26"
    sessions = db.get_sessions_by_date(day)
    assert len(sessions) == 3
    durations = sorted(s["duration_seconds"] for s in sessions)
    assert durations == [10.0, 15.0, 60.0]

    switches = db.get_switches_by_date(day)
    assert len(switches) == 2

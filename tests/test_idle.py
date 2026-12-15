"""
Unit tests for Windows idle time detection and recovery (Phase 4).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pywintypes

from database.db_manager import DatabaseManager
from monitor.activity_tracker import ActivityTracker
from monitor.idle_detector import IdleDetector, get_idle_duration_seconds
from monitor.window_monitor import ForegroundAppInfo


def test_get_idle_duration_seconds_normal() -> None:
    secs = get_idle_duration_seconds(
        last_input_provider=lambda: 100_000,
        tick_count_provider=lambda: 145_500,
    )
    assert secs == 45.5


def test_get_idle_duration_seconds_tick_rollover() -> None:
    # Last input 256ms before 32-bit wrap, current tick 256ms after wrap -> 512ms
    secs = get_idle_duration_seconds(
        last_input_provider=lambda: 0xFFFFFF00,
        tick_count_provider=lambda: 0x00000100,
    )
    assert secs == 0.512


def test_get_idle_duration_seconds_api_failure() -> None:
    def _fail() -> int:
        raise pywintypes.error(5, "GetLastInputInfo", "Access denied")

    assert get_idle_duration_seconds(last_input_provider=_fail) is None


def test_idle_detector_180_second_threshold_and_recovery() -> None:
    idle_values = iter([60.0, 120.0, 179.9, 180.0, 240.0, 0.5])
    detector = IdleDetector(
        threshold_seconds=180,
        idle_seconds_provider=lambda: next(idle_values),
    )

    t0 = datetime(2026, 11, 26, 10, 0, 0)

    # 10:01 -> 60s (Active)
    s1, done1 = detector.check(now=t0 + timedelta(seconds=60))
    assert not s1.is_idle and done1 is None

    # 10:02 -> 120s (Active)
    s2, done2 = detector.check(now=t0 + timedelta(seconds=120))
    assert not s2.is_idle and done2 is None

    # 10:02:59.9 -> 179.9s (Active)
    s3, done3 = detector.check(now=t0 + timedelta(seconds=179.9))
    assert not s3.is_idle and done3 is None

    # 10:03:00 -> 180s (Idle detected, start time = 10:00:00)
    s4, done4 = detector.check(now=t0 + timedelta(seconds=180))
    assert s4.is_idle is True
    assert s4.idle_start_time == t0
    assert done4 is None

    # 10:04:00 -> 240s (Still idle)
    s5, done5 = detector.check(now=t0 + timedelta(seconds=240))
    assert s5.is_idle is True
    assert done5 is None

    # 10:04:05 -> input resumed (0.5s since input) -> Idle session closed (245s)
    resume_time = t0 + timedelta(seconds=245)
    s6, done6 = detector.check(now=resume_time)
    assert s6.is_idle is False
    assert done6 is not None
    start_t, end_t, duration = done6
    assert start_t == t0
    assert end_t == resume_time
    assert duration == 245.0


def test_activity_tracker_excludes_idle_from_active_app(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "idle_tracker.db")
    vscode = ForegroundAppInfo(hwnd=1, pid=10, app_name="Visual Studio Code", executable_name="code.exe")

    idle_vals = iter([0.0, 180.0, 0.0])
    detector = IdleDetector(
        threshold_seconds=180,
        idle_seconds_provider=lambda: next(idle_vals),
    )

    tracker = ActivityTracker(
        db_manager=db,
        foreground_provider=lambda: vscode,
        idle_detector=detector,
    )
    tracker._status = "running"

    t0 = datetime(2026, 11, 26, 10, 0, 0)
    tracker.process_tick(now=t0)  # Active in VS Code
    # At 10:04, user has been idle for 180s (since 10:01) -> VS Code closed at 10:01 (60s)
    tracker.process_tick(now=t0 + timedelta(minutes=4))
    assert tracker.get_live_status(now=t0 + timedelta(minutes=4))["is_idle"] is True

    # At 10:05, input resumes -> idle session (10:01 -> 10:05 = 240s) saved, VS Code restarts
    tracker.process_tick(now=t0 + timedelta(minutes=5))
    assert tracker.get_live_status(now=t0 + timedelta(minutes=5))["is_idle"] is False

    day = "2026-11-26"
    app_sessions = db.get_sessions_by_date(day)
    assert len(app_sessions) == 1
    assert app_sessions[0]["duration_seconds"] == 60.0

    idle_sessions = db.get_idle_sessions_by_date(day)
    assert len(idle_sessions) == 1
    assert idle_sessions[0]["duration_seconds"] == 240.0

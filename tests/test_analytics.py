"""
Unit tests for usage summarization, distraction detection, and focus score
calculation (Phase 6).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from analytics.distraction_detector import analyze_distractions, count_rapid_switch_bursts
from analytics.focus_analyzer import calculate_focus_score
from analytics.usage_analyzer import summarize_usage

CATEGORIES = {
    "code.exe": {"app_name": "Visual Studio Code", "category": "Productive"},
    "teams.exe": {"app_name": "Microsoft Teams", "category": "Communication"},
    "youtube.exe": {"app_name": "YouTube", "category": "Entertainment"},
}


def test_deep_work_yields_high_focus_score() -> None:
    sessions = [
        {"app_name": "Visual Studio Code", "executable_name": "code.exe", "duration_seconds": 1800.0},
        {"app_name": "Microsoft Teams", "executable_name": "teams.exe", "duration_seconds": 300.0},
    ]
    switches = [
        {"switch_time": "2026-11-26T10:30:00"},
    ]
    idle_sessions = [
        {"duration_seconds": 180.0},
    ]

    summary = summarize_usage(sessions, switches, idle_sessions, CATEGORIES)
    distractions = analyze_distractions(summary, switches, idle_sessions)
    focus = calculate_focus_score(summary, distractions)

    assert summary.total_active_seconds == 2100.0
    assert summary.productive_seconds == 1800.0
    assert summary.total_idle_seconds == 180.0
    assert distractions.indicators == []
    assert 85.0 <= focus.score <= 100.0


def test_distracted_session_triggers_indicators_and_lowers_score() -> None:
    t0 = datetime(2026, 11, 26, 14, 0, 0)
    sessions = [
        {"app_name": "Visual Studio Code", "executable_name": "code.exe", "duration_seconds": 300.0},
        {"app_name": "YouTube", "executable_name": "youtube.exe", "duration_seconds": 900.0},
    ]
    # 7 switches within 40 seconds -> 1 rapid burst + high switch rate
    switches = [
        {"switch_time": (t0 + timedelta(seconds=i * 5)).isoformat()}
        for i in range(7)
    ]
    idle_sessions = [
        {"duration_seconds": 700.0},  # Long idle >= 10 minutes
    ]

    summary = summarize_usage(sessions, switches, idle_sessions, CATEGORIES)
    distractions = analyze_distractions(summary, switches, idle_sessions)
    focus = calculate_focus_score(summary, distractions)

    titles = {ind.title for ind in distractions.indicators}
    assert "Rapid Application Switching" in titles
    assert "Elevated Switching Frequency" in titles
    assert "Long Idle Periods" in titles
    assert "Non-Productive App Usage" in titles
    assert distractions.rapid_switch_bursts == 1
    assert 0.0 <= focus.score < 45.0


def test_empty_activity_returns_zero_focus_score() -> None:
    summary = summarize_usage([], [], [{"duration_seconds": 600.0}], CATEGORIES)
    distractions = analyze_distractions(summary, [], [{"duration_seconds": 600.0}])
    focus = calculate_focus_score(summary, distractions)

    assert focus.score == 0.0
    assert focus.active_minutes == 0.0
    assert focus.idle_minutes == 10.0


def test_rapid_switch_bursts_sliding_window() -> None:
    t0 = datetime(2026, 11, 26, 9, 0, 0)
    # 6 switches in 25s -> 1 burst; then 2 minutes later another 6 switches in 25s -> 2 bursts
    switches = [
        {"switch_time": (t0 + timedelta(seconds=i * 5)).isoformat()} for i in range(6)
    ] + [
        {"switch_time": (t0 + timedelta(minutes=3, seconds=i * 5)).isoformat()} for i in range(6)
    ]
    assert count_rapid_switch_bursts(switches, window_seconds=60, threshold=6) == 2

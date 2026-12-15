"""
Unit tests for unified Desktop + Browser analytics (Phase 5).

Covers: desktop-only data, browser-only data, overlapping Chrome + website
sessions (no double counting), idle interval overlap exclusion, productive vs
non-productive classification, score boundaries, and insufficient-data state.
"""

from __future__ import annotations

from analytics.unified_analyzer import compute_unified_analytics

CATEGORIES = {
    "code.exe": {"app_name": "Visual Studio Code", "category": "Productive"},
    "chrome.exe": {"app_name": "Google Chrome", "category": "Neutral"},
}


def test_unified_desktop_only_data() -> None:
    desktop = [
        {
            "app_name": "Visual Studio Code",
            "executable_name": "code.exe",
            "start_time": "2026-11-27T09:00:00Z",
            "end_time": "2026-11-27T09:30:00Z",
            "duration_seconds": 1800.0,
        }
    ]
    res = compute_unified_analytics(desktop, [], [], CATEGORIES, [])
    assert res.insufficient_data is False
    assert res.desktop_active_seconds == 1800.0
    assert res.browser_active_seconds == 0.0
    assert res.total_observed_active_seconds == 1800.0
    assert res.unified_focus_score is not None and 90.0 <= res.unified_focus_score <= 100.0
    assert res.browser_focus_score is None


def test_unified_browser_only_data() -> None:
    browser = [
        {
            "domain": "docs.python.org",
            "category": "Learning",
            "start_time": "2026-11-27T10:00:00Z",
            "end_time": "2026-11-27T10:20:00Z",
            "duration_seconds": 1200.0,
            "idle_seconds": 0.0,
            "switch_count": 3,
            "browser_focus_score": 95.0,
        }
    ]
    res = compute_unified_analytics([], [], [], CATEGORIES, browser)
    assert res.insufficient_data is False
    assert res.desktop_active_seconds == 0.0
    assert res.browser_active_seconds == 1200.0
    assert res.total_observed_active_seconds == 1200.0
    assert res.productive_seconds == 1200.0
    assert res.browser_focus_score == 95.0
    assert res.unified_focus_score is not None and res.unified_focus_score >= 90.0


def test_overlapping_chrome_and_website_sessions_not_double_counted() -> None:
    # Chrome open 10:00 -> 10:30 (1800s); inside Chrome, GitHub 10:00 -> 10:20 (1200s)
    # and Instagram 10:20 -> 10:30 (600s). Total observed MUST be 1800s, NOT 3600s!
    desktop = [
        {
            "app_name": "Google Chrome",
            "executable_name": "chrome.exe",
            "start_time": "2026-11-27T10:00:00Z",
            "end_time": "2026-11-27T10:30:00Z",
            "duration_seconds": 1800.0,
        }
    ]
    browser = [
        {
            "domain": "github.com",
            "category": "Development",
            "start_time": "2026-11-27T10:00:00Z",
            "end_time": "2026-11-27T10:20:00Z",
            "duration_seconds": 1200.0,
            "idle_seconds": 0.0,
            "switch_count": 2,
        },
        {
            "domain": "instagram.com",
            "category": "Social Media",
            "start_time": "2026-11-27T10:20:00Z",
            "end_time": "2026-11-27T10:30:00Z",
            "duration_seconds": 600.0,
            "idle_seconds": 0.0,
            "switch_count": 4,
        },
    ]
    res = compute_unified_analytics(desktop, [], [], CATEGORIES, browser)
    assert res.total_observed_active_seconds == 1800.0
    assert res.productive_seconds == 1200.0
    assert res.entertainment_seconds == 600.0


def test_idle_interval_overlap_excluded_from_productive_time() -> None:
    # Browser tab open 11:00 -> 11:20 (1200s), but OS idle 11:10 -> 11:20 (600s)
    browser = [
        {
            "domain": "github.com",
            "category": "Development",
            "start_time": "2026-11-27T11:00:00Z",
            "end_time": "2026-11-27T11:20:00Z",
            "duration_seconds": 1200.0,
            "idle_seconds": 600.0,
            "switch_count": 1,
        }
    ]
    idle = [
        {
            "start_time": "2026-11-27T11:10:00Z",
            "end_time": "2026-11-27T11:20:00Z",
            "duration_seconds": 600.0,
        }
    ]
    res = compute_unified_analytics([], [], idle, CATEGORIES, browser)
    assert res.total_observed_active_seconds == 600.0
    assert res.productive_seconds == 600.0
    assert res.total_idle_seconds == 600.0


def test_insufficient_or_missing_data_state() -> None:
    res = compute_unified_analytics([], [], [], CATEGORIES, [])
    assert res.insufficient_data is True
    assert res.unified_focus_score is None
    assert res.total_observed_active_seconds == 0.0

"""
End-to-end integration tests for FocusTrack AI (Phase 9).

Verifies the complete pipeline from ActivityTracker lifecycle (start,
pause, resume, stop, no duplicate threads) through SQLite persistence,
usage/distraction/focus analytics, and privacy-safe Groq payload generation.
"""

from __future__ import annotations

import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from ai.groq_service import build_aggregated_payload, build_unified_payload, generate_productivity_report
from analytics.distraction_detector import analyze_distractions
from analytics.focus_analyzer import calculate_focus_score
from analytics.unified_analyzer import compute_unified_analytics
from analytics.usage_analyzer import summarize_usage
from database.db_manager import DatabaseManager
from database.models import ApplicationSession
from integration.receiver import BrowserTelemetryReceiver
from integration.sync_manager import SyncManager
from monitor.activity_tracker import ActivityTracker
from monitor.idle_detector import IdleDetector
from monitor.split_screen_detector import SplitScreenResult, WindowRectInfo
from monitor.window_monitor import ForegroundAppInfo


def test_end_to_end_pipeline_and_tracker_controls(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "e2e.db")
    vscode = ForegroundAppInfo(1, 100, "Visual Studio Code", "code.exe")
    chrome = ForegroundAppInfo(2, 200, "Google Chrome", "chrome.exe")

    split_mock = SplitScreenResult(
        is_split_screen=True,
        layout_type="Half-Screen Split (Left/Right)",
        windows=[
            WindowRectInfo(1, "Visual Studio Code", "code.exe", 0, 0, 960, 1040),
            WindowRectInfo(2, "Google Chrome", "chrome.exe", 960, 0, 1920, 1040),
        ],
        screen_width=1920,
        screen_height=1080,
    )

    apps = iter([vscode, vscode, chrome])
    idle_vals = iter([0.0, 0.0, 0.0, 180.0, 0.0])

    tracker = ActivityTracker(
        db_manager=db,
        poll_interval=0.2,
        foreground_provider=lambda: next(apps, chrome),
        idle_detector=IdleDetector(180, idle_seconds_provider=lambda: next(idle_vals, 0.0)),
        split_screen_provider=lambda: split_mock,
    )

    # Start -> prevents duplicate start -> pause -> resume -> stop
    assert tracker.start() is True
    assert tracker.start() is False  # Duplicate start blocked
    assert tracker.status == "running"

    tracker.pause()
    assert tracker.status == "paused"
    tracker.resume()
    assert tracker.status == "running"
    tracker.stop()
    assert tracker.status == "stopped"

    # Deterministic tick sequence on a fresh run
    tracker._status = "running"
    t0 = datetime(2026, 11, 26, 9, 0, 0)
    tracker.process_tick(now=t0)
    tracker.process_tick(now=t0 + timedelta(minutes=20))  # 20m VS Code
    tracker.process_tick(now=t0 + timedelta(minutes=25))  # 5m Chrome -> switch
    live = tracker.get_live_status(now=t0 + timedelta(minutes=25))
    assert live["split_screen"] is not None
    assert live["split_screen"].is_split_screen is True

    tracker._close_current_session_locked(t0 + timedelta(minutes=26))
    tracker._status = "stopped"

    day = "2026-11-26"
    sessions = db.get_sessions_by_date(day)
    switches = db.get_switches_by_date(day)
    idle_sessions = db.get_idle_sessions_by_date(day)
    categories = db.get_app_categories()

    usage = summarize_usage(sessions, switches, idle_sessions, categories)
    distractions = analyze_distractions(usage, switches, idle_sessions)
    focus = calculate_focus_score(usage, distractions)

    assert focus.score > 70.0
    assert usage.productive_seconds >= 1200.0

    payload = build_aggregated_payload(usage, focus, distractions, day)
    assert "window_title" not in str(payload)

    mock_choice = MagicMock()
    mock_choice.message.content = "Great focus today!"
    mock_resp = MagicMock()
    mock_resp.choices = [mock_choice]
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = mock_resp

    report = generate_productivity_report(
        payload,
        user_consent=True,
        api_key="gsk_test_key",
        client_factory=lambda **kwargs: mock_client,
    )
    assert report.success is True
    assert "Great focus today!" in report.report_markdown


def test_concurrent_database_reads_and_writes(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "concurrent.db")
    errors: list[Exception] = []
    day = "2026-11-26"
    t0 = datetime(2026, 11, 26, 12, 0, 0)

    def _writer() -> None:
        try:
            for i in range(15):
                db.insert_application_session(
                    ApplicationSession(
                        app_name="Visual Studio Code",
                        executable_name="code.exe",
                        start_time=t0 + timedelta(seconds=i * 10),
                        end_time=t0 + timedelta(seconds=i * 10 + 5),
                        duration_seconds=5.0,
                        session_date=day,
                    )
                )
                time.sleep(0.005)
        except Exception as exc:
            errors.append(exc)

    def _reader() -> None:
        try:
            for _ in range(15):
                db.get_app_usage_summary(day)
                time.sleep(0.005)
        except Exception as exc:
            errors.append(exc)

    w_thread = threading.Thread(target=_writer)
    r_thread = threading.Thread(target=_reader)
    w_thread.start()
    r_thread.start()
    w_thread.join(timeout=5)
    r_thread.join(timeout=5)

    assert errors == []
    assert len(db.get_sessions_by_date(day)) == 15


def test_real_js_to_python_receiver_and_restart_persistence(tmp_path: Path) -> None:
    """
    Real end-to-end integration: Node.js executing Browser-Team-Project/background.js
    sends real HTTP POST via fetch() -> Python BrowserTelemetryReceiver -> SQLite ->
    DatabaseManager restart -> compute_unified_analytics() -> build_unified_payload().
    """
    db_path = tmp_path / "e2e_unified.db"
    db = DatabaseManager(db_path)
    sync = SyncManager(token="e2e-integration-token")
    receiver = BrowserTelemetryReceiver(db, sync_manager=sync, port=0)
    assert receiver.start() is True
    url = f"http://127.0.0.1:{receiver.bound_port}/api/browser-telemetry"
    bg_path = str((Path(__file__).resolve().parent.parent / "Browser-Team-Project" / "background.js")).replace("\\", "\\\\")

    js_driver = f"""
    const assert = require('node:assert/strict');
    const storage = {{}};
    global.chrome = {{
        storage: {{
            local: {{
                get(keys, cb) {{
                    const out = {{}};
                    for (const k of (Array.isArray(keys) ? keys : [keys])) {{
                        if (k in storage) out[k] = storage[k];
                    }}
                    cb(out);
                }},
                set(obj, cb) {{ Object.assign(storage, obj); if (cb) cb(); }}
            }}
        }},
        idle: {{ setDetectionInterval() {{}}, onStateChanged: {{ addListener() {{}} }} }},
        tabs: {{ onActivated: {{ addListener() {{}} }}, onUpdated: {{ addListener() {{}} }}, query(_q, cb) {{ cb([]); }} }}
    }};
    const bg = require('{bg_path}');
    (async () => {{
        bg.logSession({{ url: 'https://github.com/infosys/focustrack?secret=1', title: 'Private Repo' }}, 'TAB_SWITCH');
        await new Promise(r => setTimeout(r, 20));
        bg.logSession({{ url: 'https://docs.python.org/3/', title: 'Python Docs' }}, 'TAB_SWITCH');
        await new Promise(r => setTimeout(r, 20));
        storage.focusTrackPairingToken = 'e2e-integration-token';
        const res = await bg.flushTelemetryQueue('{url}');
        assert.equal(res.status, 'accepted');
        assert.equal(storage.pendingTelemetryQueue.length, 0);
    }})().catch(e => {{ console.error(e); process.exit(1); }});
    """

    try:
        proc = subprocess.run(
            ["node", "-e", js_driver],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        assert proc.returncode == 0, f"Node E2E failed:\n{proc.stdout}\n{proc.stderr}"
    finally:
        receiver.stop()

    # Simulate dashboard/database restart by opening a fresh DatabaseManager
    db_restarted = DatabaseManager(db_path)
    today = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")
    browser_rows = db_restarted.get_browser_sessions_by_date(today)
    assert len(browser_rows) == 1
    assert browser_rows[0]["domain"] == "github.com"
    assert browser_rows[0]["category"] == "Development"
    assert "secret=1" not in str(browser_rows[0])

    unified = compute_unified_analytics([], [], [], db_restarted.get_app_categories(), browser_rows)
    payload = build_unified_payload(unified, today)
    assert payload["top_domains"][0]["domain"] == "github.com"

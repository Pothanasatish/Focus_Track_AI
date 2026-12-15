"""
FocusTrack AI - Command-Line Monitor & Summary Entrypoint.

Allows running the background activity tracker from the terminal or
printing a quick daily summary without launching the Streamlit UI.

Usage:
    python main.py           # Start terminal activity monitoring (Ctrl+C to stop)
    python main.py --summary # Print today's usage & focus score summary
"""

from __future__ import annotations

import argparse
import signal
import sys
import time
from datetime import date

import config
from analytics.distraction_detector import analyze_distractions
from analytics.focus_analyzer import calculate_focus_score
from analytics.usage_analyzer import summarize_usage
from database.db_manager import DatabaseManager
from monitor.activity_tracker import ActivityTracker


def print_daily_summary(db: DatabaseManager, target_date: str) -> None:
    """Print today's aggregated usage and estimated focus score."""
    sessions = db.get_sessions_by_date(target_date)
    switches = db.get_switches_by_date(target_date)
    idle_sessions = db.get_idle_sessions_by_date(target_date)
    categories = db.get_app_categories()

    usage = summarize_usage(sessions, switches, idle_sessions, categories)
    distractions = analyze_distractions(usage, switches, idle_sessions)
    focus = calculate_focus_score(usage, distractions)

    print(f"\n=== FocusTrack AI Summary ({target_date}) ===")
    print(f"Estimated Focus Score : {focus.score:.1f} / 100")
    print(f"Active Time           : {focus.active_minutes:.1f} min")
    print(f"Productive Time       : {focus.productive_minutes:.1f} min")
    print(f"Idle Time             : {focus.idle_minutes:.1f} min")
    print(f"Application Switches  : {focus.switches_count} ({focus.switches_per_hour:.1f}/hr)")
    if usage.top_applications:
        print("\nTop Applications:")
        for app in usage.top_applications[:5]:
            print(
                f"  - {app['app_name']} ({app['category']}): "
                f"{app['minutes']} min across {app['session_count']} session(s)"
            )
    print()


def run_cli_tracker(poll_interval: float, idle_threshold: int) -> None:
    """Run ActivityTracker in the terminal with graceful Ctrl+C shutdown."""
    db = DatabaseManager(config.DB_PATH)
    tracker = ActivityTracker(
        db_manager=db,
        poll_interval=poll_interval,
        idle_threshold_seconds=idle_threshold,
    )

    def _shutdown_handler(signum, frame) -> None:
        print("\nStopping FocusTrack AI monitor cleanly...")
        tracker.stop()
        print_daily_summary(db, date.today().isoformat())
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown_handler)
    signal.signal(signal.SIGTERM, _shutdown_handler)

    tracker.start()
    print("FocusTrack AI CLI Monitor started. Press Ctrl+C to stop.")
    last_app = None
    while True:
        status = tracker.get_live_status()
        current = status["current_app"]
        if status["is_idle"]:
            if last_app != "__IDLE__":
                print(f"[{time.strftime('%H:%M:%S')}] Status: IDLE ({status['idle_seconds']:.0f}s)")
                last_app = "__IDLE__"
        elif current and current != last_app:
            print(
                f"[{time.strftime('%H:%M:%S')}] Active: {current} "
                f"({status['current_executable']})"
            )
            last_app = current
        time.sleep(poll_interval)


def main() -> None:
    parser = argparse.ArgumentParser(description="FocusTrack AI CLI")
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print today's activity summary and exit.",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=config.POLL_INTERVAL_SECONDS,
        help="Polling interval in seconds (default: 1.0).",
    )
    parser.add_argument(
        "--idle-threshold",
        type=int,
        default=config.DEFAULT_IDLE_THRESHOLD_SECONDS,
        help="Idle threshold in seconds (default: 180).",
    )
    args = parser.parse_args()

    if args.summary:
        db = DatabaseManager(config.DB_PATH)
        print_daily_summary(db, date.today().isoformat())
    else:
        run_cli_tracker(args.interval, args.idle_threshold)


if __name__ == "__main__":
    main()

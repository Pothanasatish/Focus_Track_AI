"""
Background activity tracking coordinator for FocusTrack AI.

Polls the active foreground application at a configurable interval,
manages application session start/end timestamps, records application
switches in SQLite, and exposes thread-safe live status for the dashboard.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from typing import Any, Callable, Optional

import config
from database.db_manager import DatabaseManager
from database.models import ApplicationSession, ApplicationSwitch, IdleSession
from monitor.idle_detector import IdleDetector, IdleStatus
from monitor.split_screen_detector import SplitScreenResult, detect_split_screen
from monitor.window_monitor import ForegroundAppInfo, get_foreground_window_info

logger = logging.getLogger(__name__)


class ActivityTracker:
    """
    Coordinates foreground application monitoring and session persistence.

    Designed so monitoring can be started, paused, resumed, and stopped
    cleanly without creating duplicate threads or leaking background work.
    """

    def __init__(
        self,
        db_manager: DatabaseManager,
        poll_interval: float = config.POLL_INTERVAL_SECONDS,
        idle_threshold_seconds: int = config.DEFAULT_IDLE_THRESHOLD_SECONDS,
        foreground_provider: Callable[[], Optional[ForegroundAppInfo]] = get_foreground_window_info,
        idle_detector: Optional[IdleDetector] = None,
        split_screen_provider: Callable[[], SplitScreenResult] = detect_split_screen,
    ) -> None:
        self.db = db_manager
        self.poll_interval = max(0.2, float(poll_interval))
        self.idle_threshold_seconds = max(10, int(idle_threshold_seconds))
        self._foreground_provider = foreground_provider
        self._idle_detector = idle_detector or IdleDetector(
            threshold_seconds=self.idle_threshold_seconds
        )
        self._split_screen_provider = split_screen_provider

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self._status: str = "stopped"  # "stopped" | "running" | "paused"
        self._current_app: Optional[ForegroundAppInfo] = None
        self._session_start: Optional[datetime] = None
        self._session_switches_count: int = 0
        self._last_idle_status: IdleStatus = IdleStatus(idle_seconds=0.0, is_idle=False)
        self._last_split_screen: Optional[SplitScreenResult] = None

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    def set_idle_threshold(self, threshold_seconds: int) -> None:
        """Update the idle detection threshold in seconds."""
        with self._lock:
            self.idle_threshold_seconds = max(10, int(threshold_seconds))
            self._idle_detector.threshold_seconds = self.idle_threshold_seconds

    def start(self) -> bool:
        """Start the background monitoring thread if not already running."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                if self._status == "paused":
                    self._status = "running"
                    return True
                return False

            self._stop_event.clear()
            self._status = "running"
            self._current_app = None
            self._session_start = None
            self._thread = threading.Thread(
                target=self._run_loop,
                name="FocusTrack-ActivityMonitor",
                daemon=True,
            )
            self._thread.start()
            logger.info("Activity monitoring started.")
            return True

    def pause(self) -> None:
        """Pause monitoring and close any active or idle session cleanly."""
        with self._lock:
            if self._status != "running":
                return
            now = datetime.now()
            self._close_current_session_locked(now)
            self._close_active_idle_locked(now)
            self._status = "paused"
            logger.info("Activity monitoring paused.")

    def resume(self) -> None:
        """Resume monitoring from a paused state."""
        with self._lock:
            if self._status != "paused":
                return
            self._current_app = None
            self._session_start = None
            self._idle_detector.reset()
            self._last_idle_status = IdleStatus(idle_seconds=0.0, is_idle=False)
            self._status = "running"
            logger.info("Activity monitoring resumed.")

    def stop(self) -> None:
        """Stop monitoring cleanly and close any active or idle session."""
        thread_to_join: Optional[threading.Thread] = None
        with self._lock:
            if self._status == "stopped" and self._thread is None:
                return
            now = datetime.now()
            self._stop_event.set()
            self._close_current_session_locked(now)
            self._close_active_idle_locked(now)
            self._status = "stopped"
            thread_to_join = self._thread
            self._thread = None

        if thread_to_join is not None and thread_to_join.is_alive():
            thread_to_join.join(timeout=3.0)
        logger.info("Activity monitoring stopped.")

    def _run_loop(self) -> None:
        """Main polling loop executed in the background daemon thread."""
        while not self._stop_event.is_set():
            try:
                if self.status == "running":
                    self.process_tick()
            except Exception as exc:
                logger.exception("Unexpected error in monitoring loop: %s", exc)
            self._stop_event.wait(timeout=self.poll_interval)

    def process_tick(self, now: Optional[datetime] = None) -> None:
        """
        Execute one monitoring poll cycle.

        Exposed publicly so unit tests can drive deterministic transitions
        without sleeping on background threads.
        """
        current_time = now or datetime.now()

        with self._lock:
            if self._status != "running":
                return

            idle_status, completed_idle = self._idle_detector.check(now=current_time)
            self._last_idle_status = idle_status

            if completed_idle is not None:
                start_t, end_t, dur = completed_idle
                try:
                    self.db.insert_idle_session(
                        IdleSession(
                            start_time=start_t,
                            end_time=end_t,
                            duration_seconds=dur,
                            session_date=start_t.strftime("%Y-%m-%d"),
                        )
                    )
                except Exception as exc:
                    logger.error("Failed to persist idle session: %s", exc)

            if idle_status.is_idle:
                # Close any active app session at idle start so idle time is excluded
                if self._current_app is not None and self._session_start is not None:
                    cutoff = idle_status.idle_start_time or current_time
                    if cutoff < self._session_start:
                        cutoff = self._session_start
                    self._close_current_session_locked(cutoff)
                return

        foreground = self._foreground_provider()
        try:
            split_result = self._split_screen_provider()
        except Exception as exc:
            logger.debug("Split-screen detection skipped on tick: %s", exc)
            split_result = None

        with self._lock:
            if self._status != "running":
                return
            if split_result is not None:
                self._last_split_screen = split_result

            if foreground is None:
                return

            if self._current_app is None:
                # First application detected in this monitoring run
                self._current_app = foreground
                self._session_start = current_time
                return

            same_app = (
                foreground.executable_name.lower()
                == self._current_app.executable_name.lower()
                and foreground.app_name == self._current_app.app_name
            )
            if same_app:
                return

            # Active application changed: close previous session, record switch, start new
            prev_app = self._current_app
            self._close_current_session_locked(current_time)

            switch_record = ApplicationSwitch(
                from_app=prev_app.app_name,
                from_executable=prev_app.executable_name,
                to_app=foreground.app_name,
                to_executable=foreground.executable_name,
                switch_time=current_time,
                switch_date=current_time.strftime("%Y-%m-%d"),
            )
            try:
                self.db.insert_application_switch(switch_record)
                self._session_switches_count += 1
            except Exception as exc:
                logger.error("Failed to persist application switch: %s", exc)

            self._current_app = foreground
            self._session_start = current_time

    def _close_current_session_locked(self, end_time: datetime) -> None:
        """Close and persist the active session. Caller must hold self._lock."""
        if self._current_app is None or self._session_start is None:
            self._current_app = None
            self._session_start = None
            return

        duration = max(0.0, (end_time - self._session_start).total_seconds())
        session = ApplicationSession(
            app_name=self._current_app.app_name,
            executable_name=self._current_app.executable_name,
            start_time=self._session_start,
            end_time=end_time,
            duration_seconds=duration,
            session_date=self._session_start.strftime("%Y-%m-%d"),
        )
        try:
            self.db.insert_application_session(session)
        except Exception as exc:
            logger.error("Failed to persist application session: %s", exc)
        finally:
            self._current_app = None
            self._session_start = None

    def _close_active_idle_locked(self, end_time: datetime) -> None:
        """Close and persist an ongoing idle session on stop/pause. Caller holds lock."""
        if self._idle_detector.is_idle and self._idle_detector.idle_start_time is not None:
            start_t = self._idle_detector.idle_start_time
            duration = max(0.0, (end_time - start_t).total_seconds())
            try:
                self.db.insert_idle_session(
                    IdleSession(
                        start_time=start_t,
                        end_time=end_time,
                        duration_seconds=duration,
                        session_date=start_t.strftime("%Y-%m-%d"),
                    )
                )
            except Exception as exc:
                logger.error("Failed to persist idle session on shutdown: %s", exc)
        self._idle_detector.reset()
        self._last_idle_status = IdleStatus(idle_seconds=0.0, is_idle=False)

    def get_live_status(self, now: Optional[datetime] = None) -> dict[str, Any]:
        """Return a thread-safe snapshot of the current monitoring state."""
        current_time = now or datetime.now()
        with self._lock:
            duration = 0.0
            if self._session_start is not None and self._status == "running":
                duration = max(0.0, (current_time - self._session_start).total_seconds())

            return {
                "status": self._status,
                "current_app": self._current_app.app_name if self._current_app else None,
                "current_executable": (
                    self._current_app.executable_name if self._current_app else None
                ),
                "session_start_time": self._session_start,
                "current_session_duration": duration,
                "switches_count": self._session_switches_count,
                "is_idle": self._last_idle_status.is_idle,
                "idle_seconds": self._last_idle_status.idle_seconds,
                "idle_threshold_seconds": self.idle_threshold_seconds,
                "split_screen": self._last_split_screen,
            }

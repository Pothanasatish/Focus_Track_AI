"""
User idle time detection for FocusTrack AI using Windows GetLastInputInfo.

Privacy-first design: only queries the elapsed time since the last
keyboard or mouse input event. Never records keystrokes, mouse
coordinates, or click contents.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Optional

import pywintypes
import win32api

import config

logger = logging.getLogger(__name__)

_DWORD_MODULO = 1 << 32  # 2^32 for 32-bit Windows tick-count rollover


@dataclass(frozen=True)
class IdleStatus:
    """Point-in-time idle state snapshot."""

    idle_seconds: float
    is_idle: bool
    idle_start_time: Optional[datetime] = None


def get_idle_duration_seconds(
    last_input_provider: Callable[[], int] = win32api.GetLastInputInfo,
    tick_count_provider: Callable[[], int] = win32api.GetTickCount,
) -> Optional[float]:
    """
    Return seconds elapsed since the last keyboard or mouse input.

    Safely handles 32-bit Windows tick-count rollover (every ~49.7 days)
    and returns None if the Windows API call temporarily fails.
    """
    try:
        last_input_tick = int(last_input_provider())
        current_tick = int(tick_count_provider())
    except (pywintypes.error, OSError, ValueError, TypeError) as exc:
        logger.warning("Failed to query Windows last input info: %s", exc)
        return None

    # Unsigned 32-bit difference handles wrap-around across 0xFFFFFFFF -> 0
    elapsed_ms = (current_tick - last_input_tick) % _DWORD_MODULO
    return max(0.0, elapsed_ms / 1000.0)


class IdleDetector:
    """
    Tracks transitions between active and idle states using a configurable
    inactivity threshold (default: 180 seconds).
    """

    def __init__(
        self,
        threshold_seconds: int = config.DEFAULT_IDLE_THRESHOLD_SECONDS,
        idle_seconds_provider: Callable[[], Optional[float]] = get_idle_duration_seconds,
    ) -> None:
        self.threshold_seconds = max(10, int(threshold_seconds))
        self._idle_seconds_provider = idle_seconds_provider
        self._is_idle: bool = False
        self._idle_start_time: Optional[datetime] = None
        self._last_idle_seconds: float = 0.0

    @property
    def is_idle(self) -> bool:
        return self._is_idle

    @property
    def idle_start_time(self) -> Optional[datetime]:
        return self._idle_start_time

    def reset(self) -> None:
        """Reset idle tracking state (e.g., when monitoring stops or pauses)."""
        self._is_idle = False
        self._idle_start_time = None
        self._last_idle_seconds = 0.0

    def check(
        self, now: Optional[datetime] = None
    ) -> tuple[IdleStatus, Optional[tuple[datetime, datetime, float]]]:
        """
        Evaluate current inactivity against the threshold.

        Returns:
            (current_status, completed_idle_session)
            where completed_idle_session is (start_time, end_time, duration_seconds)
            only on the transition from idle back to active.
        """
        current_time = now or datetime.now()
        idle_secs = self._idle_seconds_provider()

        if idle_secs is None:
            # Temporary API failure: preserve current state without crashing
            return (
                IdleStatus(
                    idle_seconds=self._last_idle_seconds,
                    is_idle=self._is_idle,
                    idle_start_time=self._idle_start_time,
                ),
                None,
            )

        self._last_idle_seconds = idle_secs
        completed_session: Optional[tuple[datetime, datetime, float]] = None

        if not self._is_idle and idle_secs >= self.threshold_seconds:
            # Transition: Active -> Idle
            self._is_idle = True
            self._idle_start_time = current_time - timedelta(seconds=idle_secs)
            logger.info("User idle detected (%.1fs inactivity).", idle_secs)

        elif self._is_idle and idle_secs < self.threshold_seconds:
            # Transition: Idle -> Active (input resumed)
            start = self._idle_start_time or current_time
            duration = max(0.0, (current_time - start).total_seconds())
            completed_session = (start, current_time, duration)
            self._is_idle = False
            self._idle_start_time = None
            logger.info("User returned from idle after %.1fs.", duration)

        return (
            IdleStatus(
                idle_seconds=idle_secs,
                is_idle=self._is_idle,
                idle_start_time=self._idle_start_time,
            ),
            completed_session,
        )

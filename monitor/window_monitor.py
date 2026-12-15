"""
Foreground window monitoring for FocusTrack AI using PyWin32.

Detects the currently active Windows foreground window, resolves its
owning process via GetWindowThreadProcessId + psutil, and handles
invalid windows, desktop/shell windows, empty titles, and API errors.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Optional

import pywintypes
import win32gui
import win32process

import config
from monitor.process_monitor import get_process_info

logger = logging.getLogger(__name__)

# Windows shell/desktop class names that should be recognized cleanly
SHELL_WINDOW_CLASSES: dict[str, str] = {
    "Progman": "Windows Desktop",
    "WorkerW": "Windows Desktop",
    "Shell_TrayWnd": "Windows Taskbar",
    "Shell_SecondaryTrayWnd": "Windows Taskbar",
}


@dataclass(frozen=True)
class ForegroundAppInfo:
    """Snapshot of the currently active foreground application."""

    hwnd: int
    pid: int
    app_name: str
    executable_name: str
    window_title: Optional[str] = None
    is_shell_window: bool = False


def get_foreground_window_info(
    include_title: bool = config.STORE_WINDOW_TITLES,
) -> Optional[ForegroundAppInfo]:
    """
    Detect the currently active foreground application on Windows.

    Args:
        include_title: When False (privacy-first default), the window title
            is omitted (None) so sensitive titles are not stored or passed.

    Returns:
        ForegroundAppInfo if a valid foreground window is detected, or None
        if no valid foreground window is available or an API call fails.
    """
    try:
        hwnd = win32gui.GetForegroundWindow()
    except (pywintypes.error, OSError) as exc:
        logger.warning("GetForegroundWindow failed: %s", exc)
        return None

    if not hwnd:
        return None

    try:
        if not win32gui.IsWindow(hwnd):
            return None
    except (pywintypes.error, OSError):
        return None

    # Check if the foreground window is the Windows desktop or taskbar
    class_name = ""
    try:
        class_name = win32gui.GetClassName(hwnd) or ""
    except (pywintypes.error, OSError):
        class_name = ""

    is_shell = class_name in SHELL_WINDOW_CLASSES

    # Resolve the owning process ID
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
    except (pywintypes.error, OSError) as exc:
        logger.debug("GetWindowThreadProcessId failed for hwnd %s: %s", hwnd, exc)
        return None

    proc_info = get_process_info(pid)

    # Optionally retrieve window title only when explicitly enabled
    title: Optional[str] = None
    if include_title:
        try:
            raw_title = win32gui.GetWindowText(hwnd) or ""
            title = raw_title.strip() or None
        except (pywintypes.error, OSError):
            title = None

    app_name = (
        SHELL_WINDOW_CLASSES[class_name] if is_shell else proc_info.display_name
    )

    return ForegroundAppInfo(
        hwnd=hwnd,
        pid=pid,
        app_name=app_name,
        executable_name=proc_info.executable_name,
        window_title=title,
        is_shell_window=is_shell,
    )


def watch_foreground_in_terminal(
    poll_interval: float = config.POLL_INTERVAL_SECONDS,
    max_iterations: Optional[int] = None,
) -> None:
    """
    Simple CLI loop that prints active application changes in the terminal.

    Useful for standalone Phase 2 verification. Press Ctrl+C to stop.
    """
    last_key: Optional[tuple[str, str]] = None
    iterations = 0
    print("FocusTrack AI - Foreground Window Monitor (Press Ctrl+C to stop)")

    try:
        while max_iterations is None or iterations < max_iterations:
            info = get_foreground_window_info(include_title=config.STORE_WINDOW_TITLES)
            if info is not None:
                current_key = (info.app_name, info.executable_name)
                if current_key != last_key:
                    timestamp = time.strftime("%H:%M:%S")
                    print(
                        f"[{timestamp}] Active App: {info.app_name} "
                        f"({info.executable_name}, PID={info.pid})"
                    )
                    last_key = current_key
            iterations += 1
            time.sleep(poll_interval)
    except KeyboardInterrupt:
        print("\nForeground monitor stopped.")


if __name__ == "__main__":
    watch_foreground_in_terminal()

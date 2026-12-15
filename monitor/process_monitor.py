"""
Process inspection utilities for FocusTrack AI.

Uses psutil to safely resolve a process ID (PID) into an executable name
and a human-friendly application name, handling exited processes and
permission errors gracefully.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import psutil

logger = logging.getLogger(__name__)

# Friendly display names for common Windows executables (lowercase keys)
KNOWN_APP_NAMES: dict[str, str] = {
    "code.exe": "Visual Studio Code",
    "pycharm64.exe": "PyCharm",
    "devenv.exe": "Visual Studio",
    "chrome.exe": "Google Chrome",
    "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Mozilla Firefox",
    "brave.exe": "Brave Browser",
    "explorer.exe": "File Explorer",
    "windowsterminal.exe": "Windows Terminal",
    "cmd.exe": "Command Prompt",
    "powershell.exe": "PowerShell",
    "pwsh.exe": "PowerShell",
    "winword.exe": "Microsoft Word",
    "excel.exe": "Microsoft Excel",
    "powerpnt.exe": "Microsoft PowerPoint",
    "onenote.exe": "Microsoft OneNote",
    "outlook.exe": "Microsoft Outlook",
    "ms-teams.exe": "Microsoft Teams",
    "teams.exe": "Microsoft Teams",
    "slack.exe": "Slack",
    "zoom.exe": "Zoom",
    "discord.exe": "Discord",
    "spotify.exe": "Spotify",
    "vlc.exe": "VLC Media Player",
    "notepad.exe": "Notepad",
    "notepad++.exe": "Notepad++",
    "taskmgr.exe": "Task Manager",
    "python.exe": "Python",
    "pythonw.exe": "Python",
}


@dataclass(frozen=True)
class ProcessInfo:
    """Normalized process metadata for a running application."""

    pid: int
    executable_name: str
    display_name: str


def format_app_display_name(executable_name: str) -> str:
    """
    Convert an executable filename (e.g. 'code.exe') into a readable name.

    Falls back to stripping '.exe' and title-casing if not in KNOWN_APP_NAMES.
    """
    if not executable_name:
        return "Unknown Application"

    normalized = executable_name.strip().lower()
    if normalized in KNOWN_APP_NAMES:
        return KNOWN_APP_NAMES[normalized]

    stem = executable_name.strip()
    if stem.lower().endswith(".exe"):
        stem = stem[:-4]
    return stem.replace("_", " ").replace("-", " ").title() or "Unknown Application"


def get_process_info(pid: int) -> ProcessInfo:
    """
    Safely retrieve executable and display name for a given process ID.

    Handles invalid PIDs, processes that exit mid-inspection, and
    permission-restricted system processes without raising exceptions.
    """
    if not pid or pid <= 0:
        return ProcessInfo(
            pid=pid or 0,
            executable_name="unknown",
            display_name="Unknown Application",
        )

    try:
        proc = psutil.Process(pid)
        exe_name = proc.name()
        if not exe_name:
            return ProcessInfo(
                pid=pid,
                executable_name="unknown",
                display_name="Unknown Application",
            )
        return ProcessInfo(
            pid=pid,
            executable_name=exe_name,
            display_name=format_app_display_name(exe_name),
        )
    except psutil.NoSuchProcess:
        logger.debug("Process %s exited before inspection completed.", pid)
        return ProcessInfo(
            pid=pid,
            executable_name="exited_process",
            display_name="Exited Application",
        )
    except psutil.AccessDenied:
        logger.debug("Access denied inspecting process %s.", pid)
        return ProcessInfo(
            pid=pid,
            executable_name="protected_process",
            display_name="System / Protected App",
        )
    except (psutil.ZombieProcess, psutil.Error, OSError) as exc:
        logger.warning("Failed to inspect process %s: %s", pid, exc)
        return ProcessInfo(
            pid=pid,
            executable_name="unknown",
            display_name="Unknown Application",
        )

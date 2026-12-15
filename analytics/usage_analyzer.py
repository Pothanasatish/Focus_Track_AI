"""
Usage analytics aggregator for FocusTrack AI.

Transforms raw session, switch, idle, and category records into
structured daily or period summaries without depending on Windows APIs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class UsageSummary:
    """Aggregated activity metrics for a selected date or period."""

    total_active_seconds: float
    productive_seconds: float
    communication_seconds: float
    entertainment_seconds: float
    neutral_seconds: float
    total_idle_seconds: float
    total_switches: int
    switches_per_hour: float
    longest_productive_session_seconds: float
    top_applications: list[dict[str, Any]] = field(default_factory=list)
    idle_session_count: int = 0


def summarize_usage(
    sessions: list[dict[str, Any]],
    switches: list[dict[str, Any]],
    idle_sessions: list[dict[str, Any]],
    categories: dict[str, dict[str, str]],
) -> UsageSummary:
    """
    Compute aggregated usage statistics from session, switch, and idle records.

    All time values in the input dicts use seconds (`duration_seconds`).
    """
    app_totals: dict[str, dict[str, Any]] = {}
    productive_secs = 0.0
    communication_secs = 0.0
    entertainment_secs = 0.0
    neutral_secs = 0.0
    longest_productive = 0.0

    for sess in sessions:
        dur = max(0.0, float(sess.get("duration_seconds", 0.0)))
        exe = str(sess.get("executable_name", "unknown")).lower()
        app_name = str(sess.get("app_name", "Unknown Application"))
        cat = categories.get(exe, {}).get("category", "Neutral")

        if cat == "Productive":
            productive_secs += dur
            if dur > longest_productive:
                longest_productive = dur
        elif cat == "Communication":
            communication_secs += dur
        elif cat == "Entertainment":
            entertainment_secs += dur
        else:
            neutral_secs += dur

        if exe not in app_totals:
            app_totals[exe] = {
                "app_name": app_name,
                "executable_name": exe,
                "category": cat,
                "total_seconds": 0.0,
                "session_count": 0,
            }
        app_totals[exe]["total_seconds"] += dur
        app_totals[exe]["session_count"] += 1

    total_active = productive_secs + communication_secs + entertainment_secs + neutral_secs
    total_idle = sum(max(0.0, float(i.get("duration_seconds", 0.0))) for i in idle_sessions)
    total_switches = len(switches)

    if total_active > 0:
        switches_per_hour = total_switches / (total_active / 3600.0)
    else:
        switches_per_hour = 0.0

    top_apps = sorted(
        app_totals.values(),
        key=lambda item: item["total_seconds"],
        reverse=True,
    )
    for item in top_apps:
        item["minutes"] = round(item["total_seconds"] / 60.0, 1)

    return UsageSummary(
        total_active_seconds=round(total_active, 2),
        productive_seconds=round(productive_secs, 2),
        communication_seconds=round(communication_secs, 2),
        entertainment_seconds=round(entertainment_secs, 2),
        neutral_seconds=round(neutral_secs, 2),
        total_idle_seconds=round(total_idle, 2),
        total_switches=total_switches,
        switches_per_hour=round(switches_per_hour, 1),
        longest_productive_session_seconds=round(longest_productive, 2),
        top_applications=top_apps,
        idle_session_count=len(idle_sessions),
    )

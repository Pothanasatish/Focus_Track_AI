"""
Rule-based distraction pattern detector for FocusTrack AI.

Uses transparent, configurable thresholds on switching frequency, rapid
switching bursts, idle periods, and user-configured non-productive usage.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import config
from analytics.usage_analyzer import UsageSummary

DISTRACTION_DISCLAIMER = (
    "Distraction indicators are heuristic estimates based on activity patterns "
    "and user-defined categories, not a psychological diagnosis."
)


@dataclass(frozen=True)
class DistractionIndicator:
    """Single rule-based distraction alert or observation."""

    severity: str  # "low" | "medium" | "high"
    title: str
    description: str


@dataclass(frozen=True)
class DistractionReport:
    """Structured output of rule-based distraction analysis."""

    indicators: list[DistractionIndicator] = field(default_factory=list)
    rapid_switch_bursts: int = 0
    long_idle_count: int = 0
    switches_per_hour: float = 0.0
    disclaimer: str = DISTRACTION_DISCLAIMER


def count_rapid_switch_bursts(
    switches: list[dict[str, Any]],
    window_seconds: int = config.RAPID_SWITCH_WINDOW_SECONDS,
    threshold: int = config.RAPID_SWITCH_THRESHOLD,
) -> int:
    """
    Count non-overlapping rapid switching bursts where at least `threshold`
    switches occur within `window_seconds`.
    """
    timestamps: list[datetime] = []
    for sw in switches:
        raw_ts = sw.get("switch_time")
        if isinstance(raw_ts, datetime):
            timestamps.append(raw_ts)
        elif isinstance(raw_ts, str):
            try:
                timestamps.append(datetime.fromisoformat(raw_ts))
            except ValueError:
                continue

    if len(timestamps) < threshold:
        return 0

    timestamps.sort()
    bursts = 0
    i = 0
    while i < len(timestamps):
        j = i
        while (
            j < len(timestamps)
            and (timestamps[j] - timestamps[i]).total_seconds() <= window_seconds
        ):
            j += 1
        if (j - i) >= threshold:
            bursts += 1
            i = j  # Advance past this burst to avoid double-counting
        else:
            i += 1
    return bursts


def analyze_distractions(
    summary: UsageSummary,
    switches: list[dict[str, Any]],
    idle_sessions: list[dict[str, Any]],
) -> DistractionReport:
    """Evaluate transparent distraction rules against summarized activity."""
    indicators: list[DistractionIndicator] = []

    rapid_bursts = count_rapid_switch_bursts(switches)
    if rapid_bursts > 0:
        indicators.append(
            DistractionIndicator(
                severity="high" if rapid_bursts >= 3 else "medium",
                title="Rapid Application Switching",
                description=(
                    f"Detected {rapid_bursts} burst(s) of {config.RAPID_SWITCH_THRESHOLD}+ "
                    f"switches within {config.RAPID_SWITCH_WINDOW_SECONDS} seconds."
                ),
            )
        )

    if (
        summary.total_active_seconds >= 600
        and summary.switches_per_hour > config.FOCUS_ACCEPTABLE_SWITCHES_PER_HOUR
    ):
        indicators.append(
            DistractionIndicator(
                severity="medium",
                title="Elevated Switching Frequency",
                description=(
                    f"Averaging {summary.switches_per_hour:.1f} switches/hour "
                    f"(baseline target: <= {config.FOCUS_ACCEPTABLE_SWITCHES_PER_HOUR:.0f}/hour)."
                ),
            )
        )

    long_idles = [
        i for i in idle_sessions if float(i.get("duration_seconds", 0.0)) >= 600.0
    ]
    if long_idles:
        indicators.append(
            DistractionIndicator(
                severity="low",
                title="Long Idle Periods",
                description=(
                    f"Recorded {len(long_idles)} idle period(s) lasting 10 minutes or longer."
                ),
            )
        )

    if summary.total_active_seconds > 0:
        ent_ratio = summary.entertainment_seconds / summary.total_active_seconds
        if ent_ratio >= 0.15 or summary.entertainment_seconds >= 900.0:
            ent_mins = summary.entertainment_seconds / 60.0
            indicators.append(
                DistractionIndicator(
                    severity="high" if ent_ratio >= 0.30 else "medium",
                    title="Non-Productive App Usage",
                    description=(
                        f"{ent_mins:.1f} minutes ({ent_ratio * 100:.0f}% of active time) "
                        "spent in user-categorized Entertainment applications."
                    ),
                )
            )

    return DistractionReport(
        indicators=indicators,
        rapid_switch_bursts=rapid_bursts,
        long_idle_count=len(long_idles),
        switches_per_hour=summary.switches_per_hour,
    )

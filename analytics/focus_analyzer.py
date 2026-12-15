"""
Transparent activity-based focus score calculator for FocusTrack AI.

Produces an estimated score between 0 and 100 based on productive vs.
non-productive active time, deep work continuity, switching frequency,
and idle ratio. Excludes idle time from productive active time.
"""

from __future__ import annotations

from dataclasses import dataclass

import config
from analytics.distraction_detector import DistractionReport
from analytics.usage_analyzer import UsageSummary

FOCUS_SCORE_DISCLAIMER = (
    "Estimated activity-based focus score (0-100), not a scientifically "
    "validated measurement of human attention."
)


@dataclass(frozen=True)
class FocusScoreResult:
    """Breakdown of the estimated focus score and its contributing factors."""

    score: float
    productive_minutes: float
    non_productive_minutes: float
    idle_minutes: float
    active_minutes: float
    longest_focus_minutes: float
    switches_count: int
    switches_per_hour: float
    breakdown: dict[str, float]
    disclaimer: str = FOCUS_SCORE_DISCLAIMER


def calculate_focus_score(
    summary: UsageSummary,
    distractions: DistractionReport,
) -> FocusScoreResult:
    """
    Calculate an estimated focus score strictly bounded between 0.0 and 100.0.

    Formula (when total_active_seconds > 0):
      Base engagement           = +40.0
      Productive ratio bonus    = +40.0 * (productive_seconds / active_seconds)
      Deep work continuity      = +20.0 * min(1.0, longest_productive / 900s)
      Entertainment penalty     = -30.0 * (entertainment_seconds / active_seconds)
      Switching penalty         = up to -25.0 (excess switches/hr + rapid bursts)
      Excessive idle penalty    = up to -15.0 (when idle > 20% of total time)
    """
    active = summary.total_active_seconds
    if active <= 0:
        return FocusScoreResult(
            score=0.0,
            productive_minutes=0.0,
            non_productive_minutes=0.0,
            idle_minutes=round(summary.total_idle_seconds / 60.0, 1),
            active_minutes=0.0,
            longest_focus_minutes=0.0,
            switches_count=summary.total_switches,
            switches_per_hour=0.0,
            breakdown={
                "base_points": 0.0,
                "productive_bonus": 0.0,
                "deep_work_bonus": 0.0,
                "entertainment_penalty": 0.0,
                "switching_penalty": 0.0,
                "idle_penalty": 0.0,
            },
        )

    base_points = 40.0
    productive_bonus = 40.0 * (summary.productive_seconds / active)
    deep_work_bonus = 20.0 * min(
        1.0,
        summary.longest_productive_session_seconds
        / max(1, config.FOCUS_DEEP_WORK_SESSION_SECONDS),
    )

    entertainment_penalty = 30.0 * (summary.entertainment_seconds / active)

    excess_switches = max(
        0.0,
        summary.switches_per_hour - config.FOCUS_ACCEPTABLE_SWITCHES_PER_HOUR,
    )
    rate_penalty = 15.0 * min(1.0, excess_switches / 40.0)
    burst_penalty = min(10.0, distractions.rapid_switch_bursts * 2.5)
    switching_penalty = min(25.0, rate_penalty + burst_penalty)

    total_time = active + summary.total_idle_seconds
    idle_ratio = (summary.total_idle_seconds / total_time) if total_time > 0 else 0.0
    idle_penalty = (
        15.0 * min(1.0, (idle_ratio - 0.20) / 0.40) if idle_ratio > 0.20 else 0.0
    )

    raw_score = (
        base_points
        + productive_bonus
        + deep_work_bonus
        - entertainment_penalty
        - switching_penalty
        - idle_penalty
    )
    bounded_score = round(
        max(config.FOCUS_MIN_SCORE, min(config.FOCUS_MAX_SCORE, raw_score)), 1
    )

    return FocusScoreResult(
        score=bounded_score,
        productive_minutes=round(summary.productive_seconds / 60.0, 1),
        non_productive_minutes=round(summary.entertainment_seconds / 60.0, 1),
        idle_minutes=round(summary.total_idle_seconds / 60.0, 1),
        active_minutes=round(active / 60.0, 1),
        longest_focus_minutes=round(
            summary.longest_productive_session_seconds / 60.0, 1
        ),
        switches_count=summary.total_switches,
        switches_per_hour=summary.switches_per_hour,
        breakdown={
            "base_points": round(base_points, 1),
            "productive_bonus": round(productive_bonus, 1),
            "deep_work_bonus": round(deep_work_bonus, 1),
            "entertainment_penalty": round(-entertainment_penalty, 1),
            "switching_penalty": round(-switching_penalty, 1),
            "idle_penalty": round(-idle_penalty, 1),
        },
    )

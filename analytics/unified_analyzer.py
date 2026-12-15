"""
Unified Desktop + Browser activity analytics for FocusTrack AI (Phase 5).

Combines System Team (desktop) and Browser Team (Chrome extension) telemetry
using half-open time-interval union and subtraction so overlapping Chrome
and website sessions are never double-counted and OS idle intervals are
never rewarded as productive time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

import config
from analytics.distraction_detector import (
    DISTRACTION_DISCLAIMER,
    DistractionIndicator,
    DistractionReport,
    analyze_distractions,
)
from analytics.focus_analyzer import FOCUS_SCORE_DISCLAIMER, FocusScoreResult, calculate_focus_score
from analytics.usage_analyzer import UsageSummary, summarize_usage
from integration.telemetry_schema import BROWSER_TO_UNIFIED_TIER

BROWSER_EXECUTABLES: frozenset[str] = frozenset(
    {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}
)


def _to_utc_dt(raw: Any) -> Optional[datetime]:
    """Parse ISO string or datetime into UTC-aware datetime (naive = local)."""
    if isinstance(raw, datetime):
        dt = raw
    elif isinstance(raw, str) and raw.strip():
        s = raw.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return None
    else:
        return None

    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt.astimezone(timezone.utc)


def merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """Merge overlapping or adjacent [start, end] UTC intervals."""
    valid = sorted((s, e) for s, e in intervals if e > s)
    if not valid:
        return []
    merged: list[tuple[datetime, datetime]] = [valid[0]]
    for start, end in valid[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def subtract_intervals(
    base: list[tuple[datetime, datetime]],
    subtract: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    """Subtract `subtract` intervals from `base` intervals."""
    merged_base = merge_intervals(base)
    merged_sub = merge_intervals(subtract)
    if not merged_base or not merged_sub:
        return merged_base

    result: list[tuple[datetime, datetime]] = []
    for b_start, b_end in merged_base:
        cursor = b_start
        for s_start, s_end in merged_sub:
            if s_end <= cursor:
                continue
            if s_start >= b_end:
                break
            if s_start > cursor:
                result.append((cursor, min(s_start, b_end)))
            cursor = max(cursor, s_end)
            if cursor >= b_end:
                break
        if cursor < b_end:
            result.append((cursor, b_end))
    return result


def intervals_duration_seconds(intervals: list[tuple[datetime, datetime]]) -> float:
    """Return total duration in seconds of merged intervals."""
    return sum((e - s).total_seconds() for s, e in merge_intervals(intervals))


@dataclass(frozen=True)
class UnifiedAnalyticsResult:
    """Combined Desktop + Browser metrics, scores, and distraction alerts."""

    # Non-overlapping active & idle times (seconds)
    desktop_active_seconds: float
    browser_active_seconds: float
    total_observed_active_seconds: float
    total_idle_seconds: float
    browser_reported_idle_seconds: float

    # Unified tier breakdown (seconds)
    productive_seconds: float
    communication_seconds: float
    entertainment_seconds: float
    neutral_seconds: float

    # Switching metrics
    desktop_switches: int
    browser_tab_switches: int
    total_switches: int
    combined_switches_per_hour: float

    # Scores
    desktop_focus: FocusScoreResult
    browser_focus_score: Optional[float]
    unified_focus_score: Optional[float]
    insufficient_data: bool
    unified_breakdown: dict[str, float] = field(default_factory=dict)

    # Aggregated summaries & alerts
    desktop_usage: Optional[UsageSummary] = None
    top_domains: list[dict[str, Any]] = field(default_factory=list)
    browser_category_totals: dict[str, float] = field(default_factory=dict)
    distraction_indicators: list[DistractionIndicator] = field(default_factory=list)
    focus_disclaimer: str = FOCUS_SCORE_DISCLAIMER
    distraction_disclaimer: str = DISTRACTION_DISCLAIMER


def compute_unified_analytics(
    desktop_sessions: list[dict[str, Any]],
    desktop_switches: list[dict[str, Any]],
    idle_sessions: list[dict[str, Any]],
    categories: dict[str, dict[str, str]],
    browser_sessions: list[dict[str, Any]],
) -> UnifiedAnalyticsResult:
    """
    Compute non-overlapping Desktop + Browser analytics and Unified Focus Score.
    """
    # 1. Preserve existing desktop analytics & focus score untouched
    desktop_usage = summarize_usage(
        desktop_sessions, desktop_switches, idle_sessions, categories
    )
    desktop_distractions: DistractionReport = analyze_distractions(
        desktop_usage, desktop_switches, idle_sessions
    )
    desktop_focus = calculate_focus_score(desktop_usage, desktop_distractions)

    # 2. Build UTC intervals for OS idle, desktop sessions, and browser sessions
    idle_intervals: list[tuple[datetime, datetime]] = []
    for i in idle_sessions:
        s, e = _to_utc_dt(i.get("start_time")), _to_utc_dt(i.get("end_time"))
        if s and e and e > s:
            idle_intervals.append((s, e))
    merged_idle = merge_intervals(idle_intervals)
    total_idle_secs = (
        intervals_duration_seconds(merged_idle)
        if merged_idle
        else desktop_usage.total_idle_seconds
    )

    desktop_intervals: list[tuple[datetime, datetime]] = []
    non_browser_desktop_by_tier: dict[str, list[tuple[datetime, datetime]]] = {
        "Productive": [],
        "Communication": [],
        "Entertainment": [],
        "Neutral": [],
    }
    browser_exe_intervals: list[tuple[datetime, datetime]] = []

    for sess in desktop_sessions:
        s, e = _to_utc_dt(sess.get("start_time")), _to_utc_dt(sess.get("end_time"))
        if not (s and e and e > s):
            continue
        desktop_intervals.append((s, e))
        exe = str(sess.get("executable_name", "")).lower()
        if exe in BROWSER_EXECUTABLES:
            browser_exe_intervals.append((s, e))
        else:
            tier = categories.get(exe, {}).get("category", "Neutral")
            if tier not in non_browser_desktop_by_tier:
                tier = "Neutral"
            non_browser_desktop_by_tier[tier].append((s, e))

    browser_intervals: list[tuple[datetime, datetime]] = []
    browser_by_tier: dict[str, list[tuple[datetime, datetime]]] = {
        "Productive": [],
        "Communication": [],
        "Entertainment": [],
        "Neutral": [],
    }
    domain_totals: dict[str, dict[str, Any]] = {}
    browser_cat_totals: dict[str, float] = {}
    browser_tab_switches = 0
    browser_reported_idle = 0.0
    latest_browser_score: Optional[float] = None
    longest_productive_secs = desktop_usage.longest_productive_session_seconds

    for b in browser_sessions:
        dur = max(0.0, float(b.get("duration_seconds", 0.0)))
        s, e = _to_utc_dt(b.get("start_time")), _to_utc_dt(b.get("end_time"))
        cat = str(b.get("category", "Other"))
        dom = str(b.get("domain", "unknown")).lower()
        tier = BROWSER_TO_UNIFIED_TIER.get(cat, "Neutral")

        if s and e and e > s:
            browser_intervals.append((s, e))
            browser_by_tier[tier].append((s, e))
        if tier == "Productive":
            # Exclude idle portion from longest continuous productive browser session
            net_dur = max(0.0, dur - float(b.get("idle_seconds", 0.0)))
            if net_dur > longest_productive_secs:
                longest_productive_secs = net_dur

        browser_cat_totals[cat] = browser_cat_totals.get(cat, 0.0) + dur
        browser_reported_idle += max(0.0, float(b.get("idle_seconds", 0.0)))
        browser_tab_switches = max(browser_tab_switches, int(b.get("switch_count", 0)))
        if b.get("browser_focus_score") is not None and latest_browser_score is None:
            latest_browser_score = float(b["browser_focus_score"])

        if dom not in domain_totals:
            domain_totals[dom] = {
                "domain": dom,
                "category": cat,
                "total_seconds": 0.0,
                "session_count": 0,
            }
        domain_totals[dom]["total_seconds"] += dur
        domain_totals[dom]["session_count"] += 1

    # Fallback: if browser_tab_switches wasn't set on rows, count TAB_SWITCH events
    if browser_tab_switches == 0 and browser_sessions:
        browser_tab_switches = sum(
            1 for b in browser_sessions if b.get("event_type") == "TAB_SWITCH"
        )

    # Subtract OS idle from all active intervals so idle tabs never count as active
    active_desktop_clean = subtract_intervals(desktop_intervals, merged_idle)
    active_browser_clean = subtract_intervals(browser_intervals, merged_idle)
    combined_active_clean = merge_intervals(active_desktop_clean + active_browser_clean)

    desktop_active_secs = intervals_duration_seconds(active_desktop_clean)
    browser_active_secs = intervals_duration_seconds(active_browser_clean)
    total_observed_secs = intervals_duration_seconds(combined_active_clean)

    # 3. Classify non-overlapping active timeline into unified tiers
    # Browser-classified intervals take precedence over generic chrome.exe intervals
    tier_intervals: dict[str, list[tuple[datetime, datetime]]] = {}
    already_classified: list[tuple[datetime, datetime]] = []

    for tier in ("Productive", "Entertainment", "Communication", "Neutral"):
        clean = subtract_intervals(
            non_browser_desktop_by_tier[tier] + browser_by_tier[tier],
            merged_idle,
        )
        # Avoid overlap between tiers if intervals touched
        clean = subtract_intervals(clean, already_classified)
        tier_intervals[tier] = clean
        already_classified = merge_intervals(already_classified + clean)

    # Any remaining desktop browser-app time not covered by browser_sessions -> Neutral
    uncovered_browser_exe = subtract_intervals(
        subtract_intervals(browser_exe_intervals, merged_idle),
        already_classified,
    )
    tier_intervals["Neutral"] = merge_intervals(
        tier_intervals["Neutral"] + uncovered_browser_exe
    )

    prod_secs = intervals_duration_seconds(tier_intervals["Productive"])
    comm_secs = intervals_duration_seconds(tier_intervals["Communication"])
    ent_secs = intervals_duration_seconds(tier_intervals["Entertainment"])
    neut_secs = intervals_duration_seconds(tier_intervals["Neutral"])

    # Fallback if mock sessions lacked valid start/end timestamps
    if total_observed_secs == 0 and (desktop_usage.total_active_seconds > 0 or browser_sessions):
        desktop_active_secs = desktop_usage.total_active_seconds
        browser_active_secs = sum(
            max(0.0, float(b.get("duration_seconds", 0.0))) for b in browser_sessions
        )
        total_observed_secs = max(desktop_active_secs, browser_active_secs)
        prod_secs = desktop_usage.productive_seconds
        comm_secs = desktop_usage.communication_seconds
        ent_secs = desktop_usage.entertainment_seconds
        neut_secs = max(0.0, total_observed_secs - prod_secs - comm_secs - ent_secs)

    total_switches = len(desktop_switches) + browser_tab_switches
    combined_switches_per_hour = (
        round(total_switches / (total_observed_secs / 3600.0), 1)
        if total_observed_secs > 0
        else 0.0
    )

    # 4. Combined distraction indicators
    indicators = list(desktop_distractions.indicators)
    if browser_active_secs > 0:
        browser_ent = sum(
            v
            for k, v in browser_cat_totals.items()
            if BROWSER_TO_UNIFIED_TIER.get(k) == "Entertainment"
        )
        if browser_ent / max(1.0, browser_active_secs) >= 0.20:
            indicators.append(
                DistractionIndicator(
                    severity="medium",
                    title="High Distracting Web Usage",
                    description=(
                        f"{browser_ent / 60.0:.1f} minutes spent on Social Media, "
                        "Entertainment, or Shopping websites."
                    ),
                )
            )
    if browser_tab_switches >= 15:
        indicators.append(
            DistractionIndicator(
                severity="medium",
                title="Frequent Browser Tab Switching",
                description=f"Recorded {browser_tab_switches} browser tab switches.",
            )
        )

    # 5. Unified Focus Score (0-100) with Insufficient Data guard
    if total_observed_secs < 60.0:
        unified_score: Optional[float] = None
        insufficient = True
        breakdown = {
            "base_points": 0.0,
            "productive_bonus": 0.0,
            "deep_work_bonus": 0.0,
            "entertainment_penalty": 0.0,
            "switching_penalty": 0.0,
            "idle_penalty": 0.0,
        }
    else:
        insufficient = False
        base_pts = 40.0
        prod_bonus = 40.0 * (prod_secs / total_observed_secs)
        deep_bonus = 20.0 * min(
            1.0, longest_productive_secs / max(1, config.FOCUS_DEEP_WORK_SESSION_SECONDS)
        )
        ent_pen = 30.0 * (ent_secs / total_observed_secs)

        excess_sw = max(
            0.0, combined_switches_per_hour - config.FOCUS_ACCEPTABLE_SWITCHES_PER_HOUR
        )
        sw_pen = min(
            25.0,
            15.0 * min(1.0, excess_sw / 40.0)
            + min(10.0, desktop_distractions.rapid_switch_bursts * 2.5),
        )

        total_span = total_observed_secs + total_idle_secs
        idle_ratio = (total_idle_secs / total_span) if total_span > 0 else 0.0
        idle_pen = (
            15.0 * min(1.0, (idle_ratio - 0.20) / 0.40) if idle_ratio > 0.20 else 0.0
        )

        raw = base_pts + prod_bonus + deep_bonus - ent_pen - sw_pen - idle_pen
        unified_score = round(
            max(config.FOCUS_MIN_SCORE, min(config.FOCUS_MAX_SCORE, raw)), 1
        )
        breakdown = {
            "base_points": round(base_pts, 1),
            "productive_bonus": round(prod_bonus, 1),
            "deep_work_bonus": round(deep_bonus, 1),
            "entertainment_penalty": round(-ent_pen, 1),
            "switching_penalty": round(-sw_pen, 1),
            "idle_penalty": round(-idle_pen, 1),
        }

    top_domains = sorted(
        domain_totals.values(),
        key=lambda d: d["total_seconds"],
        reverse=True,
    )
    for d in top_domains:
        d["minutes"] = round(d["total_seconds"] / 60.0, 1)

    return UnifiedAnalyticsResult(
        desktop_active_seconds=round(desktop_active_secs, 2),
        browser_active_seconds=round(browser_active_secs, 2),
        total_observed_active_seconds=round(total_observed_secs, 2),
        total_idle_seconds=round(total_idle_secs, 2),
        browser_reported_idle_seconds=round(browser_reported_idle, 2),
        productive_seconds=round(prod_secs, 2),
        communication_seconds=round(comm_secs, 2),
        entertainment_seconds=round(ent_secs, 2),
        neutral_seconds=round(neut_secs, 2),
        desktop_switches=len(desktop_switches),
        browser_tab_switches=browser_tab_switches,
        total_switches=total_switches,
        combined_switches_per_hour=combined_switches_per_hour,
        desktop_focus=desktop_focus,
        browser_focus_score=latest_browser_score,
        unified_focus_score=unified_score,
        insufficient_data=insufficient,
        unified_breakdown=breakdown,
        desktop_usage=desktop_usage,
        top_domains=top_domains,
        browser_category_totals=browser_cat_totals,
        distraction_indicators=indicators,
    )

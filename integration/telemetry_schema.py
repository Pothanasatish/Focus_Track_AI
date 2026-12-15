"""
Normalized browser telemetry schema and exportTelemetryJSON() adapter.

Ensures all browser telemetry—whether received live over localhost or
imported from a manual JSON export—is normalized to a versioned,
privacy-sanitized format with UTC timestamps and hostname-only domains.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

SCHEMA_VERSION = 1

# Browser Team's 9 behavioral categories + fallback "Other"
ALLOWED_BROWSER_CATEGORIES: frozenset[str] = frozenset(
    {
        "Development",
        "Learning",
        "Professional",
        "Communication",
        "Entertainment",
        "Social Media",
        "Shopping",
        "News",
        "Browsing",
        "Other",
    }
)

# Canonical case-insensitive lookup
BROWSER_CATEGORY_MAP: dict[str, str] = {
    cat.lower(): cat for cat in ALLOWED_BROWSER_CATEGORIES
}

# Maps Browser Team categories into FocusTrack AI's unified productivity tiers
BROWSER_TO_UNIFIED_TIER: dict[str, str] = {
    "Development": "Productive",
    "Learning": "Productive",
    "Professional": "Productive",
    "Communication": "Communication",
    "Entertainment": "Entertainment",
    "Social Media": "Entertainment",
    "Shopping": "Entertainment",
    "News": "Neutral",
    "Browsing": "Neutral",
    "Other": "Neutral",
}


@dataclass(frozen=True)
class BrowserTelemetryEvent:
    """Validated, privacy-sanitized browser activity session."""

    event_id: str
    browser_name: str
    domain: str
    category: str
    start_time: datetime  # UTC-aware datetime
    end_time: datetime    # UTC-aware datetime
    duration_seconds: float
    idle_seconds: float = 0.0
    switch_count: int = 0
    event_type: str = "SESSION"
    browser_focus_score: Optional[float] = None
    schema_version: int = SCHEMA_VERSION

    @property
    def session_date(self) -> str:
        """Local YYYY-MM-DD date string for consistent daily aggregation."""
        return self.start_time.astimezone().strftime("%Y-%m-%d")

    @property
    def unified_tier(self) -> str:
        """Map browser category to FocusTrack AI's unified productivity tier."""
        return BROWSER_TO_UNIFIED_TIER.get(self.category, "Neutral")


def generate_stable_event_id(
    browser_name: str,
    domain: str,
    start_time_utc: datetime,
    duration_seconds: float,
    event_type: str = "SESSION",
) -> str:
    """Generate a deterministic event ID when the source payload omits one."""
    raw = (
        f"{browser_name.lower()}|{domain.lower()}|"
        f"{start_time_utc.astimezone(timezone.utc).isoformat()}|"
        f"{round(duration_seconds, 2)}|{event_type}"
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return f"brw_{digest}"

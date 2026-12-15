"""
Validation and privacy sanitization for incoming browser telemetry.

Used identically by both the localhost HTTP receiver and the manual
JSON fallback importer.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import urlparse

from integration.telemetry_schema import (
    BROWSER_CATEGORY_MAP,
    SCHEMA_VERSION,
    BrowserTelemetryEvent,
    generate_stable_event_id,
)

MAX_PAYLOAD_BYTES = 262_144  # 256 KB
MAX_DURATION_SECONDS = 86_400.0  # 24 hours sanity cap
_DOMAIN_PATTERN = re.compile(r"^[a-z0-9.-]{1,253}$")


class TelemetryValidationError(ValueError):
    """Raised when incoming browser telemetry fails schema or safety checks."""


def sanitize_domain(raw_domain: Any) -> str:
    """
    Extract and validate a clean hostname from a domain or URL string.

    Strips scheme, credentials, port, path, query parameters, and fragments
    so full URLs are never persisted.
    """
    if not isinstance(raw_domain, str) or not raw_domain.strip():
        raise TelemetryValidationError("Missing or empty 'domain' field.")

    candidate = raw_domain.strip().lower()
    if "://" in candidate or "/" in candidate or "?" in candidate or "#" in candidate:
        parsed = urlparse(candidate if "://" in candidate else f"https://{candidate}")
        candidate = (parsed.hostname or "").lower()
    elif ":" in candidate:
        candidate = candidate.split(":", 1)[0]

    candidate = candidate.strip(".")
    if not candidate or not _DOMAIN_PATTERN.match(candidate):
        raise TelemetryValidationError(f"Invalid domain format: '{raw_domain}'.")
    return candidate


def normalize_category(raw_category: Any) -> str:
    """Validate and normalize a browser category against the explicit allowlist."""
    if not isinstance(raw_category, str) or not raw_category.strip():
        raise TelemetryValidationError("Missing or empty 'category' field.")

    key = raw_category.strip().lower()
    if key not in BROWSER_CATEGORY_MAP:
        raise TelemetryValidationError(
            f"Unsupported browser category '{raw_category}'."
        )
    return BROWSER_CATEGORY_MAP[key]


def parse_utc_timestamp(value: Any, field_name: str) -> datetime:
    """Parse an ISO-8601 string or epoch timestamp (s or ms) into UTC datetime."""
    if isinstance(value, (int, float)):
        # Treat values > 1e12 as epoch milliseconds (JS Date.now())
        ts_sec = value / 1000.0 if abs(value) > 1e11 else float(value)
        try:
            return datetime.fromtimestamp(ts_sec, tz=timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise TelemetryValidationError(
                f"Invalid numeric timestamp in '{field_name}'."
            ) from exc

    if isinstance(value, str) and value.strip():
        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError as exc:
            raise TelemetryValidationError(
                f"Invalid ISO-8601 timestamp in '{field_name}': '{value}'."
            ) from exc
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    raise TelemetryValidationError(f"Missing or invalid timestamp in '{field_name}'.")


def validate_normalized_event(raw: dict[str, Any]) -> BrowserTelemetryEvent:
    """Validate a single normalized or raw Browser Team session dictionary."""
    if not isinstance(raw, dict):
        raise TelemetryValidationError("Telemetry event must be a JSON object.")

    schema_ver = raw.get("schema_version", SCHEMA_VERSION)
    if not isinstance(schema_ver, int) or schema_ver < 1:
        raise TelemetryValidationError("Invalid 'schema_version'.")

    domain = sanitize_domain(raw.get("domain"))
    category = normalize_category(raw.get("category"))

    browser_name = str(raw.get("browser_name") or "Chrome").strip()[:64] or "Chrome"
    event_type = str(raw.get("event_type") or raw.get("eventType") or "SESSION").strip()[:32]

    # Duration validation
    raw_duration = raw.get("duration_seconds", raw.get("durationSeconds"))
    if raw_duration is None:
        raise TelemetryValidationError("Missing 'duration_seconds'.")
    try:
        duration = float(raw_duration)
    except (TypeError, ValueError) as exc:
        raise TelemetryValidationError("Invalid numeric 'duration_seconds'.") from exc
    if duration < 0 or duration > MAX_DURATION_SECONDS:
        raise TelemetryValidationError(
            f"duration_seconds ({duration}) must be between 0 and {MAX_DURATION_SECONDS}."
        )

    # Idle seconds validation (optional)
    raw_idle = raw.get("idle_seconds", raw.get("idleSeconds", 0.0))
    try:
        idle_secs = float(raw_idle or 0.0)
    except (TypeError, ValueError) as exc:
        raise TelemetryValidationError("Invalid numeric 'idle_seconds'.") from exc
    if idle_secs < 0 or idle_secs > MAX_DURATION_SECONDS:
        raise TelemetryValidationError("idle_seconds cannot be negative or excessive.")

    # Switch count validation (optional)
    raw_switches = raw.get("switch_count", raw.get("switchCount", 0))
    try:
        switch_count = int(raw_switches or 0)
    except (TypeError, ValueError) as exc:
        raise TelemetryValidationError("Invalid integer 'switch_count'.") from exc
    if switch_count < 0:
        raise TelemetryValidationError("switch_count cannot be negative.")

    # Timestamp normalization: support ISO start_time/end_time OR JS startTimestamp
    if "start_time" in raw:
        start_dt = parse_utc_timestamp(raw["start_time"], "start_time")
    elif "startTimestamp" in raw:
        start_dt = parse_utc_timestamp(raw["startTimestamp"], "startTimestamp")
    else:
        raise TelemetryValidationError("Missing 'start_time' (or 'startTimestamp').")

    if "end_time" in raw and raw["end_time"] not in (None, "", "-"):
        end_dt = parse_utc_timestamp(raw["end_time"], "end_time")
    else:
        end_dt = start_dt + timedelta(seconds=duration)

    if end_dt < start_dt:
        raise TelemetryValidationError("'end_time' cannot be earlier than 'start_time'.")

    # Optional browser focus score
    raw_score = raw.get("browser_focus_score")
    focus_score: Optional[float] = None
    if raw_score is not None:
        try:
            focus_score = max(0.0, min(100.0, float(raw_score)))
        except (TypeError, ValueError) as exc:
            raise TelemetryValidationError("Invalid 'browser_focus_score'.") from exc

    raw_event_id = raw.get("event_id")
    if isinstance(raw_event_id, str) and raw_event_id.strip():
        event_id = raw_event_id.strip()[:128]
    else:
        event_id = generate_stable_event_id(
            browser_name=browser_name,
            domain=domain,
            start_time_utc=start_dt,
            duration_seconds=duration,
            event_type=event_type,
        )

    return BrowserTelemetryEvent(
        event_id=event_id,
        browser_name=browser_name,
        domain=domain,
        category=category,
        start_time=start_dt,
        end_time=end_dt,
        duration_seconds=round(duration, 3),
        idle_seconds=round(idle_secs, 3),
        switch_count=switch_count,
        event_type=event_type,
        browser_focus_score=focus_score,
        schema_version=schema_ver,
    )


def parse_telemetry_payload(
    raw_bytes_or_text: bytes | str,
    max_bytes: int = MAX_PAYLOAD_BYTES,
) -> tuple[list[BrowserTelemetryEvent], list[str]]:
    """
    Parse either:
      1) A single normalized BrowserTelemetryEvent JSON object
      2) A batch {"events": [...]} or list [...]
      3) Browser Team's exportTelemetryJSON() format {"summary": {...}, "activityLog": [...]}

    Returns (valid_events, validation_errors).
    """
    if isinstance(raw_bytes_or_text, bytes):
        if len(raw_bytes_or_text) > max_bytes:
            raise TelemetryValidationError(
                f"Payload exceeds maximum allowed size ({max_bytes} bytes)."
            )
        try:
            text = raw_bytes_or_text.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise TelemetryValidationError("Payload must be valid UTF-8.") from exc
    else:
        if len(raw_bytes_or_text.encode("utf-8")) > max_bytes:
            raise TelemetryValidationError(
                f"Payload exceeds maximum allowed size ({max_bytes} bytes)."
            )
        text = raw_bytes_or_text

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise TelemetryValidationError(f"Malformed JSON: {exc.msg}") from exc

    items: list[Any]
    default_score: Optional[float] = None
    default_switches: int = 0

    if isinstance(data, dict) and "activityLog" in data:
        # Browser Team exportTelemetryJSON() structure
        log = data.get("activityLog")
        if not isinstance(log, list):
            raise TelemetryValidationError("'activityLog' must be a JSON array.")
        summary = data.get("summary") or {}
        if isinstance(summary, dict):
            if "finalScore" in summary and summary["finalScore"] is not None:
                try:
                    default_score = float(summary["finalScore"])
                except (TypeError, ValueError):
                    default_score = None
            if "totalSwitches" in summary and summary["totalSwitches"] is not None:
                try:
                    default_switches = max(0, int(summary["totalSwitches"]))
                except (TypeError, ValueError):
                    default_switches = 0
        items = log
    elif isinstance(data, dict) and "events" in data:
        ev = data.get("events")
        if not isinstance(ev, list):
            raise TelemetryValidationError("'events' must be a JSON array.")
        items = ev
    elif isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = [data]
    else:
        raise TelemetryValidationError("JSON root must be an object or array.")

    if not items:
        return [], []

    valid_events: list[BrowserTelemetryEvent] = []
    errors: list[str] = []

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"Item {idx}: must be a JSON object.")
            continue
        enriched = dict(item)
        if "browser_focus_score" not in enriched and default_score is not None:
            enriched["browser_focus_score"] = default_score
        if (
            "switch_count" not in enriched
            and "switchCount" not in enriched
            and idx == len(items) - 1
            and default_switches > 0
        ):
            enriched["switch_count"] = default_switches
        try:
            valid_events.append(validate_normalized_event(enriched))
        except TelemetryValidationError as exc:
            errors.append(f"Item {idx}: {exc}")

    return valid_events, errors

"""
Shared browser telemetry ingestion service for FocusTrack AI.

Used identically by both the localhost HTTP receiver and the dashboard's
manual JSON import fallback so validation, sanitization, and deduplication
behave consistently across both paths.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from database.db_manager import DatabaseManager
from database.models import BrowserSession
from integration.telemetry_validator import (
    TelemetryValidationError,
    parse_telemetry_payload,
)


@dataclass(frozen=True)
class IngestionResult:
    """Summary of a browser telemetry batch ingestion."""

    accepted_count: int
    duplicate_count: int
    error_count: int
    errors: list[str] = field(default_factory=list)
    accepted_event_ids: list[str] = field(default_factory=list)


class TelemetryService:
    """Validates, deduplicates, and persists browser telemetry events."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db = db_manager

    def ingest_payload(self, raw_bytes_or_text: bytes | str) -> IngestionResult:
        """
        Parse, validate, and store one or more browser telemetry events.

        Raises:
            TelemetryValidationError: When the root payload is malformed JSON,
                oversized, or structurally invalid.
        """
        events, item_errors = parse_telemetry_payload(raw_bytes_or_text)
        accepted = 0
        duplicates = 0
        accepted_ids: list[str] = []
        now_utc = datetime.now(timezone.utc)

        for event in events:
            session = BrowserSession(
                event_id=event.event_id,
                browser_name=event.browser_name,
                domain=event.domain,
                category=event.category,
                start_time=event.start_time,
                end_time=event.end_time,
                duration_seconds=event.duration_seconds,
                idle_seconds=event.idle_seconds,
                switch_count=event.switch_count,
                event_type=event.event_type,
                browser_focus_score=event.browser_focus_score,
                session_date=event.session_date,
                received_at=now_utc,
                schema_version=event.schema_version,
            )
            inserted, _ = self.db.insert_browser_session(session)
            if inserted:
                accepted += 1
                accepted_ids.append(event.event_id)
            else:
                duplicates += 1

        return IngestionResult(
            accepted_count=accepted,
            duplicate_count=duplicates,
            error_count=len(item_errors),
            errors=item_errors,
            accepted_event_ids=accepted_ids,
        )

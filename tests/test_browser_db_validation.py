"""
Unit tests for Phase 2: database v2 migration, browser_sessions persistence,
deduplication, domain/URL sanitization, and exportTelemetryJSON() import.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from database.db_manager import DatabaseManager
from database.models import CURRENT_SCHEMA_VERSION
from integration.telemetry_service import TelemetryService
from integration.telemetry_validator import (
    TelemetryValidationError,
    sanitize_domain,
    validate_normalized_event,
)


def test_database_migration_preserves_existing_v1_data(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    # Simulate an existing v1 database before v2 migration
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE application_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            app_name TEXT NOT NULL,
            executable_name TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            duration_seconds REAL NOT NULL,
            session_date TEXT NOT NULL
        );
        """
    )
    conn.execute(
        """
        INSERT INTO application_sessions
            (app_name, executable_name, start_time, end_time, duration_seconds, session_date)
        VALUES ('Visual Studio Code', 'code.exe', '2026-11-27T09:00:00', '2026-11-27T09:10:00', 600.0, '2026-11-27');
        """
    )
    conn.commit()
    conn.close()

    db = DatabaseManager(db_path)
    assert db.get_schema_version() == CURRENT_SCHEMA_VERSION
    assert len(db.get_sessions_by_date("2026-11-27")) == 1
    assert db.get_browser_sessions_by_date("2026-11-27") == []


def test_domain_sanitization_strips_full_urls_and_queries() -> None:
    assert sanitize_domain("https://www.GitHub.com/user/repo?tab=repositories#readme") == "www.github.com"
    assert sanitize_domain("localhost:3000/dashboard") == "localhost"
    with pytest.raises(TelemetryValidationError):
        sanitize_domain("")
    with pytest.raises(TelemetryValidationError):
        sanitize_domain("invalid domain with spaces")


def test_validation_rejects_bad_categories_negative_duration_and_bad_timestamps() -> None:
    base = {
        "domain": "docs.python.org",
        "category": "Learning",
        "start_time": "2026-11-27T10:00:00Z",
        "end_time": "2026-11-27T10:05:00Z",
        "duration_seconds": 300,
    }
    assert validate_normalized_event(base).category == "Learning"

    bad_cat = dict(base, category="UnknownMaliciousCategory")
    with pytest.raises(TelemetryValidationError):
        validate_normalized_event(bad_cat)

    neg_dur = dict(base, duration_seconds=-5)
    with pytest.raises(TelemetryValidationError):
        validate_normalized_event(neg_dur)

    bad_order = dict(base, end_time="2026-11-27T09:55:00Z")
    with pytest.raises(TelemetryValidationError):
        validate_normalized_event(bad_order)


def test_telemetry_service_ingestion_deduplication_and_export_format(tmp_path: Path) -> None:
    db_path = tmp_path / "browser.db"
    db = DatabaseManager(db_path)
    service = TelemetryService(db)

    # Actual exportTelemetryJSON() structure from Browser-Team-Project/background.js
    start_ms = int(datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    export_payload = json.dumps(
        {
            "summary": {
                "finalScore": 92,
                "totalSwitches": 4,
                "totalIdleTimeSeconds": 0,
                "totalSessionsLogged": 2,
            },
            "activityLog": [
                {
                    "website": "Secret Page Title Should Not Be Stored",
                    "domain": "github.com",
                    "category": "Development",
                    "url": "https://github.com/private/repo?token=abc",
                    "eventType": "TAB_SWITCH",
                    "startTime": "10:00:00 AM",
                    "endTime": "10:05:00 AM",
                    "startTimestamp": start_ms,
                    "durationSeconds": 300,
                    "idleSeconds": 0,
                },
                {
                    "domain": "coursera.org",
                    "category": "Learning",
                    "eventType": "URL_CHANGE",
                    "startTimestamp": start_ms + 300_000,
                    "durationSeconds": 180,
                    "idleSeconds": 0,
                },
            ],
        }
    )

    res1 = service.ingest_payload(export_payload)
    assert res1.accepted_count == 2
    assert res1.duplicate_count == 0
    assert res1.error_count == 0

    # Re-importing the exact same export must be deduplicated
    res2 = service.ingest_payload(export_payload)
    assert res2.accepted_count == 0
    assert res2.duplicate_count == 2

    # Persistence across DatabaseManager re-instantiation
    db2 = DatabaseManager(db_path)
    day = datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc).astimezone().strftime("%Y-%m-%d")
    rows = db2.get_browser_sessions_by_date(day)
    assert len(rows) == 2
    assert all("token=abc" not in str(r) for r in rows)
    assert all("Secret Page Title" not in str(r) for r in rows)

    summary = db2.get_browser_domain_summary(day)
    assert summary[0]["domain"] == "github.com"
    assert summary[0]["total_seconds"] == 300.0

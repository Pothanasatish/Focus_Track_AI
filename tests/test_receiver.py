"""
Integration tests for the localhost browser telemetry receiver (Phase 3).

Covers all 12 receiver requirements: valid telemetry, invalid JSON, missing
fields, unsupported categories, negative durations, invalid timestamps,
oversized requests, missing/invalid auth, CORS preflight & origin rejection,
duplicate event IDs, and port-occupied/unavailable handling.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

from database.db_manager import DatabaseManager
from integration.receiver import BrowserTelemetryReceiver
from integration.sync_manager import SyncManager


def _make_request(
    url: str,
    method: str = "POST",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict]:
    req = urllib.request.Request(url, data=body, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, dict(resp.headers), json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        return err.code, dict(err.headers), json.loads(raw) if raw else {}


def test_receiver_valid_duplicate_and_validation_errors(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "recv.db")
    sync = SyncManager(token="test-pairing-token-123")
    receiver = BrowserTelemetryReceiver(db, sync_manager=sync, port=0)
    assert receiver.start() is True
    base_url = f"http://127.0.0.1:{receiver.bound_port}"
    telemetry_url = f"{base_url}/api/browser-telemetry"

    try:
        # 1. Health check
        code, _, health = _make_request(f"{base_url}/api/health", method="GET")
        assert code == 200 and health["status"] == "ok"

        # 2. CORS preflight for valid Chrome extension origin
        ext_origin = "chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        code, hdrs, _ = _make_request(
            telemetry_url,
            method="OPTIONS",
            headers={"Origin": ext_origin},
        )
        assert code == 204
        assert hdrs.get("Access-Control-Allow-Origin") == ext_origin

        # 3. Untrusted origin rejected
        code, _, _ = _make_request(
            telemetry_url,
            method="OPTIONS",
            headers={"Origin": "https://evil.example.com"},
        )
        assert code == 403

        # 4. Missing & invalid authentication
        valid_payload = json.dumps(
            {
                "event_id": "evt-001",
                "domain": "docs.python.org",
                "category": "Learning",
                "start_time": "2026-11-27T10:00:00Z",
                "end_time": "2026-11-27T10:05:00Z",
                "duration_seconds": 300,
                "switch_count": 2,
            }
        ).encode("utf-8")

        code, _, _ = _make_request(
            telemetry_url,
            body=valid_payload,
            headers={"Content-Type": "application/json"},
        )
        assert code == 401

        code, _, _ = _make_request(
            telemetry_url,
            body=valid_payload,
            headers={"Content-Type": "application/json", "X-FocusTrack-Token": "wrong"},
        )
        assert code == 401

        auth_headers = {
            "Content-Type": "application/json",
            "X-FocusTrack-Token": "test-pairing-token-123",
            "Origin": ext_origin,
        }

        # 5. Valid telemetry accepted
        code, hdrs, resp = _make_request(telemetry_url, body=valid_payload, headers=auth_headers)
        assert code == 200
        assert resp["status"] == "accepted"
        assert resp["accepted_count"] == 1
        assert hdrs.get("Access-Control-Allow-Origin") == ext_origin

        # 6. Duplicate event_id does not create duplicate DB row
        code, _, resp_dup = _make_request(telemetry_url, body=valid_payload, headers=auth_headers)
        assert code == 200
        assert resp_dup["status"] == "duplicate"
        assert resp_dup["duplicate_count"] == 1

        # 7. Invalid JSON
        code, _, _ = _make_request(telemetry_url, body=b"{not-json", headers=auth_headers)
        assert code == 400

        # 8. Missing fields
        code, _, _ = _make_request(
            telemetry_url,
            body=json.dumps({"domain": "github.com"}).encode("utf-8"),
            headers=auth_headers,
        )
        assert code == 400

        # 9. Unsupported category
        code, _, _ = _make_request(
            telemetry_url,
            body=json.dumps(
                {
                    "domain": "github.com",
                    "category": "NotACategory",
                    "start_time": "2026-11-27T10:00:00Z",
                    "duration_seconds": 10,
                }
            ).encode("utf-8"),
            headers=auth_headers,
        )
        assert code == 400

        # 10. Negative duration
        code, _, _ = _make_request(
            telemetry_url,
            body=json.dumps(
                {
                    "domain": "github.com",
                    "category": "Development",
                    "start_time": "2026-11-27T10:00:00Z",
                    "duration_seconds": -10,
                }
            ).encode("utf-8"),
            headers=auth_headers,
        )
        assert code == 400

        # 11. Invalid timestamp
        code, _, _ = _make_request(
            telemetry_url,
            body=json.dumps(
                {
                    "domain": "github.com",
                    "category": "Development",
                    "start_time": "not-a-timestamp",
                    "duration_seconds": 10,
                }
            ).encode("utf-8"),
            headers=auth_headers,
        )
        assert code == 400

        # 12. Oversized request (> 256 KB)
        oversized = b"{" + b'"x":"' + (b"a" * 270_000) + b'"}'
        code, _, _ = _make_request(telemetry_url, body=oversized, headers=auth_headers)
        assert code == 413
    finally:
        receiver.stop()


def test_receiver_handles_port_already_occupied(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "port.db")
    sync1 = SyncManager(token="tok1")
    r1 = BrowserTelemetryReceiver(db, sync_manager=sync1, port=0)
    assert r1.start() is True
    try:
        sync2 = SyncManager(token="tok2")
        r2 = BrowserTelemetryReceiver(db, sync_manager=sync2, port=r1.bound_port)
        assert r2.start() is False
        assert sync2.get_status()["receiver_running"] is False
        assert "unavailable" in sync2.get_status()["last_error"].lower()
    finally:
        r1.stop()

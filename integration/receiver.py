"""
Localhost HTTP receiver for live Chrome extension telemetry synchronization.

Binds strictly to 127.0.0.1 (never 0.0.0.0) using Python's standard-library
ThreadingHTTPServer. Enforces origin validation, constant-time pairing token
authentication, content-type checks, payload size limits, and structured JSON
acknowledgements.
"""

from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional

import config
from database.db_manager import DatabaseManager
from integration.sync_manager import SyncManager, is_allowed_origin
from integration.telemetry_service import TelemetryService
from integration.telemetry_validator import MAX_PAYLOAD_BYTES, TelemetryValidationError

logger = logging.getLogger(__name__)


class _TelemetryRequestHandler(BaseHTTPRequestHandler):
    """HTTP handler for /api/browser-telemetry and /api/health."""

    server: "_TelemetryHTTPServer"

    def log_message(self, format: str, *args: Any) -> None:
        # Route HTTP access logs to Python logging instead of stderr
        logger.debug("Receiver HTTP: " + format, *args)

    def _send_cors_headers(self, validated_origin: Optional[str]) -> None:
        if validated_origin:
            self.send_header("Access-Control-Allow-Origin", validated_origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
            self.send_header(
                "Access-Control-Allow-Headers", "Content-Type, X-FocusTrack-Token"
            )

    def _send_json(
        self,
        status_code: int,
        payload: dict[str, Any],
        validated_origin: Optional[str] = None,
    ) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if status_code >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self._send_cors_headers(validated_origin)
        self.end_headers()
        self.wfile.write(body)

    def _drain_small_body(self) -> None:
        """Drain small request bodies on early 401/415 rejection to avoid Windows TCP RST."""
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if 0 < length <= MAX_PAYLOAD_BYTES:
                self.rfile.read(length)
        except (ValueError, OSError):
            pass

    def _validate_origin_header(self) -> tuple[bool, Optional[str]]:
        origin = self.headers.get("Origin", "").strip()
        if not origin:
            # Non-browser local clients (e.g., curl / Python tests) omit Origin
            return True, None
        if is_allowed_origin(origin, self.server.allowed_extension_id):
            return True, origin
        return False, None

    def do_OPTIONS(self) -> None:
        allowed, origin = self._validate_origin_header()
        if not allowed:
            self._send_json(403, {"status": "error", "error": "Origin not allowed."})
            return
        self.send_response(204)
        self._send_cors_headers(origin)
        self.end_headers()

    def do_GET(self) -> None:
        allowed, origin = self._validate_origin_header()
        if not allowed:
            self._send_json(403, {"status": "error", "error": "Origin not allowed."})
            return

        if self.path == "/api/health":
            status = self.server.sync_manager.get_status()
            last_sync = status["last_sync_at"].isoformat() if status["last_sync_at"] else None
            self._send_json(
                200,
                {
                    "status": "ok",
                    "service": "FocusTrack AI Browser Telemetry Receiver",
                    "last_sync_at": last_sync,
                },
                origin,
            )
            return

        self._send_json(404, {"status": "error", "error": "Endpoint not found."}, origin)

    def do_POST(self) -> None:
        allowed, origin = self._validate_origin_header()
        if not allowed:
            self._send_json(403, {"status": "error", "error": "Origin not allowed."})
            return

        if self.path != "/api/browser-telemetry":
            self._send_json(404, {"status": "error", "error": "Endpoint not found."}, origin)
            return

        # 1. Authenticate via pairing token
        provided_token = self.headers.get("X-FocusTrack-Token")
        if not self.server.sync_manager.verify_token(provided_token):
            self._drain_small_body()
            self._send_json(
                401,
                {"status": "error", "error": "Missing or invalid pairing token."},
                origin,
            )
            return

        # 2. Validate Content-Type
        content_type = self.headers.get("Content-Type", "").lower()
        if "application/json" not in content_type:
            self._drain_small_body()
            self._send_json(
                415,
                {"status": "error", "error": "Content-Type must be application/json."},
                origin,
            )
            return

        # 3. Validate Content-Length & enforce size cap
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            self._send_json(
                411,
                {"status": "error", "error": "Content-Length header is required."},
                origin,
            )
            return
        try:
            content_length = int(raw_len)
        except ValueError:
            self._send_json(
                400,
                {"status": "error", "error": "Invalid Content-Length header."},
                origin,
            )
            return

        if content_length <= 0:
            self._send_json(
                400,
                {"status": "error", "error": "Request body cannot be empty."},
                origin,
            )
            return

        if content_length > MAX_PAYLOAD_BYTES:
            if content_length <= 1_048_576:
                self.rfile.read(content_length)
            self._send_json(
                413,
                {
                    "status": "error",
                    "error": f"Payload exceeds {MAX_PAYLOAD_BYTES} bytes limit.",
                },
                origin,
            )
            return

        body = self.rfile.read(content_length)

        # 4. Validate, sanitize, deduplicate, and persist
        try:
            result = self.server.telemetry_service.ingest_payload(body)
        except TelemetryValidationError as exc:
            self._send_json(400, {"status": "error", "error": str(exc)}, origin)
            return
        except Exception as exc:
            logger.error("Unexpected receiver ingestion failure: %s", type(exc).__name__)
            self._send_json(
                500,
                {"status": "error", "error": "Internal database ingestion error."},
                origin,
            )
            return

        if result.accepted_count == 0 and result.duplicate_count == 0 and result.error_count > 0:
            self._send_json(
                400,
                {
                    "status": "error",
                    "error": "All telemetry items failed validation.",
                    "errors": result.errors,
                },
                origin,
            )
            return

        self.server.sync_manager.record_sync(
            result.accepted_count, result.duplicate_count
        )
        ack_status = (
            "duplicate"
            if result.accepted_count == 0 and result.duplicate_count > 0
            else ("partial" if result.error_count > 0 else "accepted")
        )
        self._send_json(
            200,
            {
                "status": ack_status,
                "accepted_count": result.accepted_count,
                "duplicate_count": result.duplicate_count,
                "error_count": result.error_count,
                "errors": result.errors,
                "accepted_event_ids": result.accepted_event_ids,
            },
            origin,
        )


class _TelemetryHTTPServer(ThreadingHTTPServer):
    """Typed ThreadingHTTPServer carrying service dependencies."""

    allow_reuse_address = False

    def __init__(
        self,
        server_address: tuple[str, int],
        telemetry_service: TelemetryService,
        sync_manager: SyncManager,
        allowed_extension_id: str,
    ) -> None:
        self.telemetry_service = telemetry_service
        self.sync_manager = sync_manager
        self.allowed_extension_id = allowed_extension_id
        super().__init__(server_address, _TelemetryRequestHandler)


class BrowserTelemetryReceiver:
    """Manages the lifecycle of the localhost HTTP telemetry server."""

    def __init__(
        self,
        db_manager: DatabaseManager,
        sync_manager: Optional[SyncManager] = None,
        host: str = config.RECEIVER_HOST,
        port: int = config.RECEIVER_PORT,
        allowed_extension_id: str = config.ALLOWED_EXTENSION_ID,
    ) -> None:
        if host != "127.0.0.1":
            raise ValueError("Receiver must bind exclusively to 127.0.0.1.")
        self.host = host
        self.port = int(port)
        self.allowed_extension_id = allowed_extension_id
        self.sync_manager = sync_manager or SyncManager()
        self.telemetry_service = TelemetryService(db_manager)

        self._lock = threading.Lock()
        self._server: Optional[_TelemetryHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def bound_port(self) -> int:
        with self._lock:
            if self._server is not None:
                return int(self._server.server_address[1])
            return self.port

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._server is not None and self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        """Start the localhost receiver idempotently in a daemon thread."""
        with self._lock:
            if self._server is not None and self._thread is not None and self._thread.is_alive():
                return True

            try:
                server = _TelemetryHTTPServer(
                    (self.host, self.port),
                    self.telemetry_service,
                    self.sync_manager,
                    self.allowed_extension_id,
                )
            except OSError as exc:
                msg = f"Port {self.port} unavailable ({exc})."
                logger.warning("Could not start localhost receiver: %s", msg)
                self.sync_manager.set_receiver_state(False, self.host, self.port, msg)
                return False

            self._server = server
            actual_port = int(server.server_address[1])
            self._thread = threading.Thread(
                target=server.serve_forever,
                name="FocusTrack-BrowserReceiver",
                daemon=True,
            )
            self._thread.start()
            self.sync_manager.set_receiver_state(True, self.host, actual_port, "")
            logger.info(
                "Browser telemetry receiver listening on http://%s:%s/api/browser-telemetry",
                self.host,
                actual_port,
            )
            return True

    def stop(self) -> None:
        """Stop the localhost receiver cleanly."""
        with self._lock:
            server = self._server
            thread = self._thread
            self._server = None
            self._thread = None

        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None and thread.is_alive():
            thread.join(timeout=3.0)
        self.sync_manager.set_receiver_state(False, self.host, self.port, "")

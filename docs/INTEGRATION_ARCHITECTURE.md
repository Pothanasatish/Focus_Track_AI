# Integration Architecture

This document explains how **FocusTrack AI** (System Team) and **Browser-Team-Project** (Browser Team) communicate and synchronize data safely.

## End-to-End Data Flow

```mermaid
flowchart LR
    Ext["Chrome Extension (background.js)"] -->|"1. Sanitize & Queue (chrome.storage.local)"| Queue["Pending Telemetry Queue"]
    Queue -->|"2. POST 127.0.0.1:8765/api/browser-telemetry\n(X-FocusTrack-Token + Origin)"| Rx["integration/receiver.py"]
    JSON["Manual JSON Upload/Paste"] -->|"exportTelemetryJSON()"| Val
    Rx -->|"3. Origin, Token, Size, Content-Type"| Val["integration/telemetry_validator.py"]
    Val -->|"4. Normalized UTC Event"| Svc["integration/telemetry_service.py"]
    Svc -->|"5. INSERT OR IGNORE (event_id)"| DB["SQLite (browser_sessions)"]
    Desktop["monitor/activity_tracker.py"] -->|"Desktop Sessions + OS Idle"| DB2["SQLite (application_sessions, idle_sessions)"]
    DB --> Unified["analytics/unified_analyzer.py\n(Interval Union - No Double Counting)"]
    DB2 --> Unified
    Unified --> UI["app.py (Streamlit + Plotly)"]
    Unified -->|"Consent-Gated Aggregated Summary"| AI["ai/groq_service.py (Groq SDK)"]
```

## Key Design Decisions

1. **Loopback-Only Binding (`127.0.0.1:8765`)**: `BrowserTelemetryReceiver` uses Python's `ThreadingHTTPServer` bound strictly to `127.0.0.1` so it is unreachable from the LAN or internet.
2. **Pairing Token & Strict CORS**: `SyncManager` generates a 32-byte random token in `data/.pairing_token` (gitignored) and verifies `X-FocusTrack-Token` using `hmac.compare_digest()`. CORS echoes only validated `chrome-extension://` or loopback origins (`Vary: Origin`), never `*`.
   - *Limitation*: Localhost + pairing token prevents drive-by web CSRF, but any process under the same OS user could read `data/.pairing_token`; localhost alone is not a multi-user security boundary.
3. **Offline Resilience**: `background.js` stores completed sanitized sessions in `chrome.storage.local` (capped at 500 items), retries with bounded exponential backoff (`2s → 30s`), and deletes items only after a `200` server acknowledgement.
4. **Shared Ingestion Path**: Both live HTTP POSTs and manual `exportTelemetryJSON()` imports flow through `TelemetryService.ingest_payload()`, guaranteeing identical validation, domain sanitization, and `event_id` deduplication.

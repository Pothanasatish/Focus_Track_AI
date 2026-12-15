# FocusTrack AI – 30+ Mentor Viva Questions & Answers

1. **What problem does integrating System Team and Browser Team solve?**
   Desktop monitoring alone cannot tell whether `chrome.exe` is being used for GitHub or Instagram, while the Chrome extension alone cannot see VS Code, OS idle, or persist data across restarts. Combining them gives complete, persistent visibility.
2. **Do both projects still work independently?**
   Yes. Desktop monitoring works without the Chrome extension installed, and the Chrome extension continues logging locally even when the Python receiver is offline.
3. **How do the Chrome extension and Python backend communicate?**
   The Chrome extension sends sanitized JSON via `fetch()` to `POST http://127.0.0.1:8765/api/browser-telemetry`, hosted by Python's `ThreadingHTTPServer`.
4. **Why bind the receiver to `127.0.0.1` instead of `0.0.0.0`?**
   `127.0.0.1` restricts access strictly to the local machine, preventing other devices on the network from reaching the telemetry endpoint.
5. **How do you authenticate requests from the Chrome extension?**
   FocusTrack AI generates a 32-byte random pairing token in `data/.pairing_token` (excluded from Git) and verifies the `X-FocusTrack-Token` header using constant-time `hmac.compare_digest()`.
6. **How is CORS handled securely?**
   Instead of `Access-Control-Allow-Origin: *`, the receiver validates the `Origin` header against `chrome-extension://` and loopback patterns and echoes only the validated origin with `Vary: Origin`.
7. **What are the limitations of localhost authentication?**
   Any process running under the same Windows user account could read local files like `data/.pairing_token`, so localhost + pairing token prevents casual web CSRF rather than providing multi-user OS isolation.
8. **What happens in the Chrome extension if the Python dashboard is closed?**
   `fetch()` fails gracefully without crashing monitoring. The sanitized event is stored in `chrome.storage.local` (`pendingTelemetryQueue`, max 500 items) and retried with bounded exponential backoff (`2s → 30s`).
9. **When is an item removed from the extension's retry queue?**
   Only after the Python receiver returns a `200` acknowledgement (`accepted`, `duplicate`, or `partial`).
10. **How do you prevent duplicate browser sessions in SQLite?**
    Each event has a deterministic `event_id` and `browser_sessions.event_id` has a `UNIQUE` constraint; inserts use `INSERT OR IGNORE`.
11. **What does the `manifest.json` change do?**
    It adds `"storage"` permission for `chrome.storage.local` persistence and `"http://127.0.0.1:8765/*"` host permission so the service worker can reach the local receiver.
12. **How do you protect browsing privacy?**
    The extension strips `url` and `website` (tab title) before sending, and `telemetry_validator.py` sanitizes domains to hostnames only—never storing full URLs, query parameters, passwords, or keystrokes.
13. **Why did you use `startTimestamp` from `background.js` instead of `startTime`?**
    `startTime` in `background.js` was formatted with `toLocaleTimeString()` (missing date and timezone), whereas `startTimestamp` is exact UTC epoch milliseconds.
14. **How did you add `browser_sessions` without breaking existing SQLite data?**
    Using a versioned `schema_migrations` table (`v1 → v2`) that runs `CREATE TABLE IF NOT EXISTS browser_sessions` without touching existing tables.
15. **How do you prevent double-counting when Chrome and a website are open at the same time?**
    `analytics/unified_analyzer.py` merges desktop and browser `[start_time, end_time]` intervals using interval union (`merge_intervals`) so overlapping time is counted once.
16. **How is OS idle time handled if a browser tab stays open?**
    `subtract_intervals()` removes OS idle intervals from both desktop and browser active intervals so idle tabs are never rewarded as productive time.
17. **Why are OS idle and browser-reported idle displayed separately?**
    Because they measure overlapping inactivity periods; adding them together would double-count idle time.
18. **How does the Unified Focus Score work?**
    It evaluates unified non-overlapping active intervals (`+40` base, `+40` productive ratio, `+20` deep-work continuity, minus penalties for entertainment, switching, and excess idle), clamped to `0–100`.
19. **What happens if there is less than 60 seconds of activity?**
    The dashboard displays `"Insufficient Data"` instead of inventing a misleading score.
20. **Did you replace the Desktop or Browser focus score formulas?**
    No. Both original scores are preserved and displayed alongside the Unified Focus Score.
21. **What is the JSON fallback feature?**
    Users can paste or upload `exportTelemetryJSON()` output in **Settings & Integration**; it runs through the exact same `TelemetryService` validator and deduplicator as live sync.
22. **How does `ActivityTracker` detect the active Windows app?**
    `GetForegroundWindow()` gets the window handle, `GetWindowThreadProcessId()` gets the PID, and `psutil.Process(pid)` gets the executable name.
23. **How does Windows idle detection handle 49.7-day tick rollover?**
    By computing `(GetTickCount() - GetLastInputInfo()) % 2**32`.
24. **How does split-screen detection work and what is its limitation?**
    It uses `EnumWindows()`, `IsWindowVisible()`, `GetWindowRect()`, and `GetSystemMetrics()` to find non-overlapping substantial windows. It is a geometric heuristic, not an official Snap Layout API.
25. **Why does Groq AI require explicit user consent?**
    Even though only aggregated summaries are sent, sending user metrics to an external cloud LLM must always be opt-in.
26. **Where is the Groq API key stored?**
    In `.env` (gitignored), loaded via `python-dotenv`, and never hardcoded in Python or JavaScript.
27. **What happens if Groq API fails or the key is missing?**
    `groq_service.py` catches auth, rate-limit, timeout, and connection errors, displays a clear error without fabricating advice, and keeps monitoring running.
28. **How do you prevent Streamlit reruns from spawning duplicate receivers or trackers?**
    `get_services()` is decorated with `@st.cache_resource`, creating one singleton instance per server process and registering `atexit` cleanup.
29. **How did you test the Chrome extension without a live browser in CI?**
    `tests/test_extension.js` runs `background.js` in Node.js with mocked `chrome.*` and `fetch()` APIs, and `tests/test_integration.py` runs a real Node.js `fetch()` → Python `BrowserTelemetryReceiver` → SQLite E2E test.
30. **What future enhancements would you add in Milestone 2?**
    Multi-monitor split-screen support, weekly/monthly trend charts, PDF/CSV report exports, and automatic extension-to-desktop pairing discovery.

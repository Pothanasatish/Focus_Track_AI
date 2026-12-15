# FocusTrack AI – Project Explanation

## 1. Objective
FocusTrack AI is a unified Windows desktop and Chrome browser attention analytics system built for **Infosys Virtual Internship 7.0 – Milestone 1**. It combines OS-level monitoring with website-level categorization while keeping all data local and privacy-first.

## 2. Module-by-Module Guide

- **`config.py`**: Centralizes polling intervals, privacy flags (`STORE_WINDOW_TITLES = False`), idle threshold (`180s`), split-screen ratios, focus score constants, Groq `.env` settings, and localhost receiver settings (`127.0.0.1:8765`).
- **`monitor/` (System Team)**:
  - `process_monitor.py`: Uses `psutil` to map PIDs to executable names and friendly display names, handling exited/protected processes safely.
  - `window_monitor.py`: Uses `GetForegroundWindow()`, `IsWindow()`, `GetClassName()`, and `GetWindowThreadProcessId()` to detect active apps and Windows desktop/taskbar shells.
  - `idle_detector.py`: Uses `GetLastInputInfo()` and `GetTickCount()` with 32-bit rollover math (`% 2^32`) to detect 180s inactivity without logging keystrokes or mouse coordinates.
  - `split_screen_detector.py`: Uses `EnumWindows()`, `IsWindowVisible()`, `IsIconic()`, `GetWindowRect()`, and `GetSystemMetrics()` to heuristically detect side-by-side and tiled windows.
  - `activity_tracker.py`: Runs the background polling thread (`start`, `pause`, `resume`, `stop`), closes app sessions at `idle_start_time`, and persists sessions/switches/idle periods.
- **`Browser-Team-Project/` (Browser Team)**:
  - `manifest.json`: Chrome MV3 manifest with `tabs`, `idle`, `storage`, and `http://127.0.0.1:8765/*` permissions.
  - `background.js`: Tracks tab/URL changes, 9 behavioral categories (with title-aware overrides for YouTube tutorials and AI coding assistants), local focus score, `exportTelemetryJSON()`, and asynchronous `chrome.storage.local` sync to FocusTrack AI.
- **`integration/` (Bridge Layer)**:
  - `telemetry_schema.py`: Normalized `BrowserTelemetryEvent` dataclass and category tier mappings.
  - `telemetry_validator.py`: Size limits, JSON parsing, domain/URL sanitization, UTC normalization, and `exportTelemetryJSON()` adapter.
  - `telemetry_service.py`: Shared ingestion + `event_id` deduplication used by both HTTP receiver and JSON fallback.
  - `sync_manager.py`: Pairing token generation/verification (`hmac.compare_digest`) and origin allowlisting.
  - `receiver.py`: `ThreadingHTTPServer` bound to `127.0.0.1:8765`.
- **`database/`**: `models.py` and `db_manager.py` manage SQLite WAL persistence and versioned migrations (`v2`).
- **`analytics/`**:
  - `usage_analyzer.py`, `distraction_detector.py`, `focus_analyzer.py`: Original desktop analytics & score (preserved).
  - `unified_analyzer.py`: Interval-union engine combining desktop + browser timelines without double-counting, subtracting OS idle intervals, and computing the Unified Focus Score (`0–100`).
- **`ai/groq_service.py`**: Consent-gated Groq SDK client sending only aggregated desktop + browser summaries.
- **`dashboard/components.py` & `app.py`**: Dark-mode Streamlit + Plotly dashboard with 9 sections.

## 3. Focus Score Formulas

- **Desktop Focus Score** (`analytics/focus_analyzer.py`): `40` base + up to `40` productive ratio + up to `20` deep-work continuity (`>= 15m`) − penalties for entertainment (`-30`), excess/burst switching (`-25`), and excess idle (`-15`), clamped `0–100`.
- **Browser Focus Score** (`Browser-Team-Project/background.js`): Starts at `100`, subtracts `3 pts/min` for distracting categories, `-5` for `>10%` idle ratio, `-5` every 5 tab switches, and recovers `+5` for `>=10m` low-idle productive work, clamped `0–100`.
- **Unified Focus Score** (`analytics/unified_analyzer.py`): Computed over non-overlapping merged active intervals (OS idle subtracted), using unified productive/non-productive tiers and combined app+tab switching rate. Displays `"Insufficient Data"` when `< 60s` of observed active time exists.

*Disclaimer: All focus scores and distraction alerts are activity-based heuristic estimates, not scientifically validated or psychological measurements.*

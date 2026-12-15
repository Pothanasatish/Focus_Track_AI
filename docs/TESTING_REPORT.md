# Testing Report

**Command Executed**: `.\venv\Scripts\python.exe -m pytest -v`  
**Result**: **42 passed, 0 failed, 0 skipped** in `5.52s`

## Test Coverage Summary

| Test File | Count | Status | Scope Covered |
| :--- | :---: | :---: | :--- |
| `tests/test_monitor.py` | 10 | Passed | Foreground detection, process lookup, exited/denied handling, shell windows, split-screen geometry |
| `tests/test_idle.py` | 5 | Passed | 180s threshold, recovery, 32-bit tick rollover, API failure, idle exclusion from active app |
| `tests/test_database.py` | 3 | Passed | SQLite session aggregation, switches, idle, categories, `ActivityTracker` lifecycle |
| `tests/test_analytics.py` | 4 | Passed | Desktop focus score, distraction indicators, rapid switch bursts, empty data |
| `tests/test_ai.py` | 5 | Passed | Missing key, consent gate, Groq success, API failures, unified AI payload privacy & metadata |
| `tests/test_browser_db_validation.py` | 4 | Passed | v1→v2 DB migration, URL/domain sanitization, validation errors, `exportTelemetryJSON()` deduplication |
| `tests/test_receiver.py` | 2 | Passed | All 12 receiver scenarios (valid, duplicate, bad JSON, missing fields, bad category, negative duration, bad timestamp, >256KB payload, missing/wrong token, CORS preflight/reject, port occupied) |
| `tests/test_browser_extension.py` (`test_extension.js`) | 1 (4 JS scenarios) | Passed | Offline monitoring, `chrome.storage.local` queue persistence, retry after recovery, zero duplicate resend |
| `tests/test_unified_analytics.py` | 5 | Passed | Desktop-only, browser-only, overlapping Chrome+website no-double-counting, idle overlap exclusion, insufficient data |
| `tests/test_integration.py` | 3 | Passed | End-to-end tracker lifecycle, concurrent DB read/write, **real Node.js `background.js` `fetch()` → Python receiver → SQLite → DB restart → Unified Analytics** |

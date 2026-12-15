# Database Schema (`data/focustrack.db`)

FocusTrack AI uses SQLite in **WAL (Write-Ahead Logging)** mode (`PRAGMA journal_mode=WAL`) with parameterized queries and thread-safe locking. Existing v1 tables are preserved via versioned migrations (`schema_migrations`).

## Tables

### 1. `application_sessions` (Desktop)
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT` | Row ID |
| `app_name` | `TEXT NOT NULL` | Friendly display name (e.g., `Visual Studio Code`) |
| `executable_name` | `TEXT NOT NULL` | Lowercase executable (e.g., `code.exe`) |
| `start_time` | `TEXT NOT NULL` | ISO-8601 start timestamp |
| `end_time` | `TEXT NOT NULL` | ISO-8601 end timestamp |
| `duration_seconds` | `REAL NOT NULL` | `CHECK (duration_seconds >= 0)` |
| `session_date` | `TEXT NOT NULL` | `YYYY-MM-DD` (indexed) |

### 2. `application_switches` (Desktop)
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT` | Row ID |
| `from_app`, `from_executable` | `TEXT NOT NULL` | Previous app |
| `to_app`, `to_executable` | `TEXT NOT NULL` | Newly active app |
| `switch_time` | `TEXT NOT NULL` | ISO-8601 timestamp |
| `switch_date` | `TEXT NOT NULL` | `YYYY-MM-DD` (indexed) |

### 3. `idle_sessions` (Desktop OS Idle)
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT` | Row ID |
| `start_time`, `end_time` | `TEXT NOT NULL` | ISO-8601 timestamps |
| `duration_seconds` | `REAL NOT NULL` | `CHECK (duration_seconds >= 0)` |
| `session_date` | `TEXT NOT NULL` | `YYYY-MM-DD` (indexed) |

### 4. `application_categories` (User Preferences)
| Column | Type | Notes |
| :--- | :--- | :--- |
| `executable_name` | `TEXT PRIMARY KEY` | Lowercase executable |
| `app_name` | `TEXT NOT NULL` | Display name |
| `category` | `TEXT NOT NULL` | `Productive`, `Communication`, `Entertainment`, `Neutral` |
| `updated_at` | `TEXT NOT NULL` | ISO-8601 timestamp |

### 5. `schema_migrations` (Migration Tracking)
| Column | Type | Notes |
| :--- | :--- | :--- |
| `version` | `INTEGER PRIMARY KEY` | Currently `2` |
| `description` | `TEXT NOT NULL` | Migration summary |
| `applied_at` | `TEXT NOT NULL` | ISO-8601 timestamp |

### 6. `browser_sessions` (Migration v2 – Browser Telemetry)
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `INTEGER PRIMARY KEY AUTOINCREMENT` | Row ID |
| `event_id` | `TEXT NOT NULL UNIQUE` | Enforces deduplication across retries & imports |
| `browser_name` | `TEXT NOT NULL` | e.g., `Chrome` |
| `domain` | `TEXT NOT NULL` | Sanitized hostname only (indexed) |
| `category` | `TEXT NOT NULL` | Browser Team 9 categories + `Other` |
| `start_time`, `end_time` | `TEXT NOT NULL` | Normalized UTC ISO-8601 timestamps |
| `duration_seconds` | `REAL NOT NULL` | `CHECK (duration_seconds >= 0)` |
| `idle_seconds` | `REAL NOT NULL DEFAULT 0` | `CHECK (idle_seconds >= 0)` |
| `switch_count` | `INTEGER NOT NULL DEFAULT 0` | `CHECK (switch_count >= 0)` |
| `event_type` | `TEXT NOT NULL DEFAULT 'SESSION'` | `INITIAL_TAB`, `TAB_SWITCH`, `URL_CHANGE`, `SESSION` |
| `browser_focus_score` | `REAL` | Optional snapshot from extension |
| `session_date` | `TEXT NOT NULL` | Local `YYYY-MM-DD` (indexed) |
| `received_at` | `TEXT NOT NULL` | UTC ISO-8601 ingestion timestamp |
| `schema_version` | `INTEGER NOT NULL DEFAULT 1` | Telemetry schema version |

"""
Data models and SQLite schema definitions for FocusTrack AI.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class ApplicationSession:
    """Represents a completed or active application usage session."""

    app_name: str
    executable_name: str
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    session_date: str
    id: Optional[int] = None


@dataclass(frozen=True)
class ApplicationSwitch:
    """Represents a transition from one active application to another."""

    from_app: str
    from_executable: str
    to_app: str
    to_executable: str
    switch_time: datetime
    switch_date: str
    id: Optional[int] = None


@dataclass(frozen=True)
class IdleSession:
    """Represents a completed period of user inactivity."""

    start_time: datetime
    end_time: datetime
    duration_seconds: float
    session_date: str
    id: Optional[int] = None


@dataclass(frozen=True)
class AppCategory:
    """Represents a user-configurable category mapping for an application."""

    executable_name: str
    app_name: str
    category: str
    updated_at: datetime


@dataclass(frozen=True)
class BrowserSession:
    """Represents a persisted browser domain session from Chrome extension."""

    event_id: str
    browser_name: str
    domain: str
    category: str
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    idle_seconds: float
    switch_count: int
    event_type: str
    browser_focus_score: Optional[float]
    session_date: str
    received_at: datetime
    schema_version: int = 1
    id: Optional[int] = None


CURRENT_SCHEMA_VERSION = 5


SCHEMA_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS application_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        app_name TEXT NOT NULL,
        executable_name TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        duration_seconds REAL NOT NULL CHECK (duration_seconds >= 0),
        session_date TEXT NOT NULL
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_app_sessions_date
    ON application_sessions (session_date);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_app_sessions_exe
    ON application_sessions (executable_name);
    """,
    """
    CREATE TABLE IF NOT EXISTS application_switches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_app TEXT NOT NULL,
        from_executable TEXT NOT NULL,
        to_app TEXT NOT NULL,
        to_executable TEXT NOT NULL,
        switch_time TEXT NOT NULL,
        switch_date TEXT NOT NULL
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_app_switches_date
    ON application_switches (switch_date);
    """,
    """
    CREATE TABLE IF NOT EXISTS idle_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        duration_seconds REAL NOT NULL CHECK (duration_seconds >= 0),
        session_date TEXT NOT NULL
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_idle_sessions_date
    ON idle_sessions (session_date);
    """,
    """
    CREATE TABLE IF NOT EXISTS application_categories (
        executable_name TEXT PRIMARY KEY,
        app_name TEXT NOT NULL,
        category TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY,
        description TEXT NOT NULL,
        applied_at TEXT NOT NULL
    );
    """,
)

MIGRATION_V2_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS browser_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL UNIQUE,
        browser_name TEXT NOT NULL,
        domain TEXT NOT NULL,
        category TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        duration_seconds REAL NOT NULL CHECK (duration_seconds >= 0),
        idle_seconds REAL NOT NULL DEFAULT 0 CHECK (idle_seconds >= 0),
        switch_count INTEGER NOT NULL DEFAULT 0 CHECK (switch_count >= 0),
        event_type TEXT NOT NULL DEFAULT 'SESSION',
        browser_focus_score REAL,
        session_date TEXT NOT NULL,
        received_at TEXT NOT NULL,
        schema_version INTEGER NOT NULL DEFAULT 1
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_browser_sessions_date
    ON browser_sessions (session_date);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_browser_sessions_domain
    ON browser_sessions (domain);
    """,
)

MIGRATION_V3_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL UNIQUE,
        full_name TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        avatar_color TEXT NOT NULL DEFAULT '#80EBD3',
        onboarding_completed INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_users_email ON users (email);
    """,
    """
    CREATE TABLE IF NOT EXISTS revoked_tokens (
        jti TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        expires_at TEXT NOT NULL,
        revoked_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS user_preferences (
        user_id INTEGER PRIMARY KEY,
        productivity_goals TEXT NOT NULL DEFAULT '[]',
        daily_focus_target_minutes INTEGER NOT NULL DEFAULT 240,
        work_start_hour TEXT NOT NULL DEFAULT '09:00',
        work_end_hour TEXT NOT NULL DEFAULT '18:00',
        theme TEXT NOT NULL DEFAULT 'dark',
        ai_consent INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS study_tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'todo',
        priority TEXT NOT NULL DEFAULT 'medium',
        due_date TEXT,
        estimated_minutes INTEGER NOT NULL DEFAULT 25,
        completed_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_study_tasks_user ON study_tasks (user_id, status);
    """,
    """
    CREATE TABLE IF NOT EXISTS focus_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        task_id INTEGER,
        mode TEXT NOT NULL DEFAULT 'focus',
        planned_minutes INTEGER NOT NULL DEFAULT 25,
        actual_seconds REAL NOT NULL CHECK (actual_seconds >= 0),
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        session_date TEXT NOT NULL,
        notes TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_focus_sessions_user_date ON focus_sessions (user_id, session_date);
    """,
)

MIGRATION_V4_STATEMENTS: tuple[str, ...] = (
    """
    ALTER TABLE focus_sessions ADD COLUMN client_session_id TEXT;
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_focus_sessions_client_id
    ON focus_sessions (user_id, client_session_id)
    WHERE client_session_id IS NOT NULL;
    """,
    """
    ALTER TABLE user_preferences ADD COLUMN focus_interval_minutes INTEGER NOT NULL DEFAULT 25;
    """,
    """
    ALTER TABLE user_preferences ADD COLUMN short_break_minutes INTEGER NOT NULL DEFAULT 5;
    """,
    """
    ALTER TABLE user_preferences ADD COLUMN long_break_minutes INTEGER NOT NULL DEFAULT 15;
    """,
    """
    CREATE TABLE IF NOT EXISTS user_achievements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        badge_key TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        unlocked_at TEXT NOT NULL,
        UNIQUE (user_id, badge_key),
        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_user_achievements_user ON user_achievements (user_id);
    """,
)

MIGRATION_V5_STATEMENTS: tuple[str, ...] = (
    """
    ALTER TABLE user_preferences ADD COLUMN language TEXT NOT NULL DEFAULT 'en';
    """,
)

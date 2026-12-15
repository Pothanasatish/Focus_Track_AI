"""
SQLite database manager for FocusTrack AI.

Provides thread-safe, parameterized CRUD operations and analytical queries
using SQLite WAL mode so background monitoring and the Streamlit dashboard
can access the database concurrently without locking errors.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, Optional

import config
from database.models import (
    ApplicationSession,
    ApplicationSwitch,
    BrowserSession,
    IdleSession,
    MIGRATION_V2_STATEMENTS,
    MIGRATION_V3_STATEMENTS,
    MIGRATION_V4_STATEMENTS,
    MIGRATION_V5_STATEMENTS,
    SCHEMA_STATEMENTS,
)
from monitor.process_monitor import format_app_display_name

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages SQLite connections, schema initialization, and queries."""

    def __init__(self, db_path: Path | str = config.DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.initialize_database()

    @contextmanager
    def _get_connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured SQLite connection with row_factory and timeout."""
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=15.0,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            yield conn
            conn.commit()
        except sqlite3.Error:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize_database(self) -> None:
        """Create required tables/indexes and seed default app categories."""
        with self._lock:
            try:
                with self._get_connection() as conn:
                    for stmt in SCHEMA_STATEMENTS:
                        conn.execute(stmt)

                    now_iso = datetime.now().isoformat()
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO schema_migrations
                            (version, description, applied_at)
                        VALUES (?, ?, ?);
                        """,
                        (1, "Baseline desktop monitoring schema", now_iso),
                    )

                    # Apply v2 migration: browser_sessions table
                    v2_applied = conn.execute(
                        "SELECT 1 FROM schema_migrations WHERE version = 2;"
                    ).fetchone()
                    if not v2_applied:
                        for stmt in MIGRATION_V2_STATEMENTS:
                            conn.execute(stmt)
                        conn.execute(
                            """
                            INSERT INTO schema_migrations
                                (version, description, applied_at)
                            VALUES (?, ?, ?);
                            """,
                            (2, "Add browser_sessions table for Chrome extension telemetry", now_iso),
                        )

                    # Apply v3 migration: Milestone 2 users, tokens, preferences, tasks, focus_sessions
                    v3_applied = conn.execute(
                        "SELECT 1 FROM schema_migrations WHERE version = 3;"
                    ).fetchone()
                    if not v3_applied:
                        for stmt in MIGRATION_V3_STATEMENTS:
                            conn.execute(stmt)
                        conn.execute(
                            """
                            INSERT INTO schema_migrations
                                (version, description, applied_at)
                            VALUES (?, ?, ?);
                            """,
                            (3, "Add Milestone 2 users, revoked_tokens, preferences, tasks, and focus_sessions", now_iso),
                        )

                    # Apply v4 migration: Smart Break preferences, client_session_id dedup, user_achievements
                    v4_applied = conn.execute(
                        "SELECT 1 FROM schema_migrations WHERE version = 4;"
                    ).fetchone()
                    if not v4_applied:
                        for stmt in MIGRATION_V4_STATEMENTS:
                            try:
                                conn.execute(stmt)
                            except sqlite3.OperationalError as exc:
                                if "duplicate column name" not in str(exc).lower():
                                    raise
                        conn.execute(
                            """
                            INSERT INTO schema_migrations
                                (version, description, applied_at)
                            VALUES (?, ?, ?);
                            """,
                            (4, "Add break preferences, session dedup, and user_achievements", now_iso),
                        )

                    # Apply v5 migration: User language preference
                    v5_applied = conn.execute(
                        "SELECT 1 FROM schema_migrations WHERE version = 5;"
                    ).fetchone()
                    if not v5_applied:
                        for stmt in MIGRATION_V5_STATEMENTS:
                            try:
                                conn.execute(stmt)
                            except sqlite3.OperationalError as exc:
                                if "duplicate column name" not in str(exc).lower():
                                    raise
                        conn.execute(
                            """
                            INSERT INTO schema_migrations
                                (version, description, applied_at)
                            VALUES (?, ?, ?);
                            """,
                            (5, "Add language preference column to user_preferences", now_iso),
                        )

                    for exe, category in config.DEFAULT_APP_CATEGORIES.items():
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO application_categories
                                (executable_name, app_name, category, updated_at)
                            VALUES (?, ?, ?, ?);
                            """,
                            (
                                exe.lower(),
                                format_app_display_name(exe),
                                category,
                                now_iso,
                            ),
                        )
            except sqlite3.Error as exc:
                logger.error("Failed to initialize database: %s", exc)
                raise

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def insert_application_session(self, session: ApplicationSession) -> int:
        """Persist a completed application session and return its row ID."""
        duration = max(0.0, float(session.duration_seconds))
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO application_sessions
                        (app_name, executable_name, start_time, end_time,
                         duration_seconds, session_date)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        session.app_name,
                        session.executable_name.lower(),
                        session.start_time.isoformat(),
                        session.end_time.isoformat(),
                        duration,
                        session.session_date,
                    ),
                )
                return int(cursor.lastrowid)

    def insert_application_switch(self, switch: ApplicationSwitch) -> int:
        """Persist an application switch event and return its row ID."""
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO application_switches
                        (from_app, from_executable, to_app, to_executable,
                         switch_time, switch_date)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        switch.from_app,
                        switch.from_executable.lower(),
                        switch.to_app,
                        switch.to_executable.lower(),
                        switch.switch_time.isoformat(),
                        switch.switch_date,
                    ),
                )
                return int(cursor.lastrowid)

    def insert_idle_session(self, idle: IdleSession) -> int:
        """Persist a completed idle period and return its row ID."""
        duration = max(0.0, float(idle.duration_seconds))
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO idle_sessions
                        (start_time, end_time, duration_seconds, session_date)
                    VALUES (?, ?, ?, ?);
                    """,
                    (
                        idle.start_time.isoformat(),
                        idle.end_time.isoformat(),
                        duration,
                        idle.session_date,
                    ),
                )
                return int(cursor.lastrowid)

    def insert_browser_session(
        self, session: BrowserSession
    ) -> tuple[bool, Optional[int]]:
        """
        Persist a normalized browser session with event_id deduplication.

        Returns:
            (True, row_id) if newly inserted, or (False, None) if duplicate event_id.
        """
        duration = max(0.0, float(session.duration_seconds))
        idle_secs = max(0.0, float(session.idle_seconds))
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO browser_sessions
                        (event_id, browser_name, domain, category, start_time,
                         end_time, duration_seconds, idle_seconds, switch_count,
                         event_type, browser_focus_score, session_date,
                         received_at, schema_version)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        session.event_id,
                        session.browser_name,
                        session.domain.lower(),
                        session.category,
                        session.start_time.isoformat(),
                        session.end_time.isoformat(),
                        duration,
                        idle_secs,
                        max(0, int(session.switch_count)),
                        session.event_type,
                        session.browser_focus_score,
                        session.session_date,
                        session.received_at.isoformat(),
                        session.schema_version,
                    ),
                )
                if cursor.rowcount == 0:
                    return False, None
                return True, int(cursor.lastrowid)

    def upsert_app_category(
        self, executable_name: str, app_name: str, category: str
    ) -> None:
        """Insert or update an application's category mapping."""
        if category not in config.VALID_CATEGORIES:
            raise ValueError(
                f"Invalid category '{category}'. Must be one of {config.VALID_CATEGORIES}."
            )
        exe_key = executable_name.strip().lower()
        if not exe_key:
            raise ValueError("executable_name cannot be empty.")

        with self._lock:
            with self._get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO application_categories
                        (executable_name, app_name, category, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(executable_name) DO UPDATE SET
                        app_name = excluded.app_name,
                        category = excluded.category,
                        updated_at = excluded.updated_at;
                    """,
                    (exe_key, app_name.strip() or exe_key, category, datetime.now().isoformat()),
                )

    def clear_history(self, target_date: Optional[str] = None) -> None:
        """
        Delete recorded activity history.

        If target_date (YYYY-MM-DD) is provided, deletes only that day's records.
        Otherwise clears all sessions, switches, and idle records while keeping
        user-configured application categories intact.
        """
        with self._lock:
            with self._get_connection() as conn:
                if target_date:
                    conn.execute(
                        "DELETE FROM application_sessions WHERE session_date = ?;",
                        (target_date,),
                    )
                    conn.execute(
                        "DELETE FROM application_switches WHERE switch_date = ?;",
                        (target_date,),
                    )
                    conn.execute(
                        "DELETE FROM idle_sessions WHERE session_date = ?;",
                        (target_date,),
                    )
                    conn.execute(
                        "DELETE FROM browser_sessions WHERE session_date = ?;",
                        (target_date,),
                    )
                else:
                    conn.execute("DELETE FROM application_sessions;")
                    conn.execute("DELETE FROM application_switches;")
                    conn.execute("DELETE FROM idle_sessions;")
                    conn.execute("DELETE FROM browser_sessions;")

    # ------------------------------------------------------------------
    # Read / query operations
    # ------------------------------------------------------------------

    def get_sessions_by_date(self, session_date: str) -> list[dict[str, Any]]:
        """Return all application sessions for a given date (YYYY-MM-DD)."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, app_name, executable_name, start_time, end_time,
                       duration_seconds, session_date
                FROM application_sessions
                WHERE session_date = ?
                ORDER BY start_time DESC;
                """,
                (session_date,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_app_usage_summary(self, session_date: str) -> list[dict[str, Any]]:
        """Aggregate total duration and session count per application for a date."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    s.app_name,
                    s.executable_name,
                    COALESCE(c.category, 'Neutral') AS category,
                    SUM(s.duration_seconds) AS total_seconds,
                    COUNT(s.id) AS session_count
                FROM application_sessions s
                LEFT JOIN application_categories c
                    ON LOWER(s.executable_name) = LOWER(c.executable_name)
                WHERE s.session_date = ?
                GROUP BY LOWER(s.executable_name), s.app_name
                ORDER BY total_seconds DESC;
                """,
                (session_date,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_switches_by_date(
        self, switch_date: str, limit: int = 200
    ) -> list[dict[str, Any]]:
        """Return recent application switches for a given date."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, from_app, from_executable, to_app, to_executable,
                       switch_time, switch_date
                FROM application_switches
                WHERE switch_date = ?
                ORDER BY switch_time DESC
                LIMIT ?;
                """,
                (switch_date, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_frequent_transitions(
        self, switch_date: str, limit: int = 10
    ) -> list[dict[str, Any]]:
        """Return the most frequently repeated app-to-app transitions for a date."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT from_app, to_app, COUNT(*) AS transition_count
                FROM application_switches
                WHERE switch_date = ?
                GROUP BY from_app, to_app
                ORDER BY transition_count DESC
                LIMIT ?;
                """,
                (switch_date, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_idle_sessions_by_date(self, session_date: str) -> list[dict[str, Any]]:
        """Return all idle sessions for a given date."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, start_time, end_time, duration_seconds, session_date
                FROM idle_sessions
                WHERE session_date = ?
                ORDER BY start_time DESC;
                """,
                (session_date,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_app_categories(self) -> dict[str, dict[str, str]]:
        """Return all configured executable -> {app_name, category} mappings."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT executable_name, app_name, category
                FROM application_categories
                ORDER BY app_name ASC;
                """
            ).fetchall()
            return {
                row["executable_name"]: {
                    "app_name": row["app_name"],
                    "category": row["category"],
                }
                for row in rows
            }

    def get_available_dates(self) -> list[str]:
        """Return distinct dates that have recorded sessions, newest first."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT session_date FROM application_sessions
                UNION
                SELECT DISTINCT switch_date FROM application_switches
                UNION
                SELECT DISTINCT session_date FROM idle_sessions
                UNION
                SELECT DISTINCT session_date FROM browser_sessions
                ORDER BY 1 DESC;
                """
            ).fetchall()
            return [row[0] for row in rows]

    def get_schema_version(self) -> int:
        """Return the highest applied database migration version."""
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) AS ver FROM schema_migrations;"
            ).fetchone()
            return int(row["ver"]) if row else 0

    def get_browser_sessions_by_date(self, session_date: str) -> list[dict[str, Any]]:
        """Return all synchronized browser sessions for a given date."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT id, event_id, browser_name, domain, category, start_time,
                       end_time, duration_seconds, idle_seconds, switch_count,
                       event_type, browser_focus_score, session_date,
                       received_at, schema_version
                FROM browser_sessions
                WHERE session_date = ?
                ORDER BY start_time DESC;
                """,
                (session_date,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_browser_domain_summary(self, session_date: str) -> list[dict[str, Any]]:
        """Aggregate total duration and session count per browser domain."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    domain,
                    category,
                    SUM(duration_seconds) AS total_seconds,
                    COUNT(id) AS session_count
                FROM browser_sessions
                WHERE session_date = ?
                GROUP BY LOWER(domain), category
                ORDER BY total_seconds DESC;
                """,
                (session_date,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_latest_browser_session(self) -> Optional[dict[str, Any]]:
        """Return the most recently received browser telemetry record."""
        with self._get_connection() as conn:
            row = conn.execute(
                """
                SELECT id, event_id, browser_name, domain, category, start_time,
                       end_time, duration_seconds, idle_seconds, switch_count,
                       event_type, browser_focus_score, session_date, received_at
                FROM browser_sessions
                ORDER BY received_at DESC, id DESC
                LIMIT 1;
                """
            ).fetchone()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    # Milestone 2: Users, Token Revocation, Preferences, Tasks, Focus Sessions
    # ------------------------------------------------------------------

    def create_user(
        self,
        email: str,
        full_name: str,
        password_hash: str,
        role: str = "user",
        avatar_color: str = "#80EBD3",
    ) -> dict[str, Any]:
        """Create a new user and default preferences row."""
        now_iso = datetime.now().isoformat()
        clean_email = email.strip().lower()
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO users
                        (email, full_name, password_hash, role, avatar_color,
                         onboarding_completed, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, 0, ?, ?);
                    """,
                    (clean_email, full_name.strip(), password_hash, role, avatar_color, now_iso, now_iso),
                )
                user_id = int(cursor.lastrowid)
                conn.execute(
                    """
                    INSERT INTO user_preferences
                        (user_id, productivity_goals, daily_focus_target_minutes,
                         work_start_hour, work_end_hour, theme, ai_consent, updated_at)
                    VALUES (?, '[]', 240, '09:00', '18:00', 'dark', 0, ?);
                    """,
                    (user_id, now_iso),
                )
                row = conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()
                return dict(row)

    def get_user_by_email(self, email: str) -> Optional[dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = LOWER(?);",
                (email.strip(),),
            ).fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: int) -> Optional[dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()
            return dict(row) if row else None

    def list_users(self, user_id: Optional[int] = None) -> list[dict[str, Any]]:
        with self._get_connection() as conn:
            if user_id is not None:
                rows = conn.execute(
                    "SELECT * FROM users WHERE id = ? ORDER BY id ASC;", (user_id,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM users ORDER BY id ASC;").fetchall()
            return [dict(r) for r in rows]

    def update_user_profile(
        self,
        user_id: int,
        full_name: Optional[str] = None,
        avatar_color: Optional[str] = None,
        onboarding_completed: Optional[bool] = None,
    ) -> Optional[dict[str, Any]]:
        now_iso = datetime.now().isoformat()
        with self._lock:
            with self._get_connection() as conn:
                existing = conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()
                if not existing:
                    return None
                new_name = full_name.strip() if full_name is not None else existing["full_name"]
                new_color = avatar_color.strip() if avatar_color is not None else existing["avatar_color"]
                new_onb = (
                    int(bool(onboarding_completed))
                    if onboarding_completed is not None
                    else existing["onboarding_completed"]
                )
                conn.execute(
                    """
                    UPDATE users
                    SET full_name = ?, avatar_color = ?, onboarding_completed = ?, updated_at = ?
                    WHERE id = ?;
                    """,
                    (new_name, new_color, new_onb, now_iso, user_id),
                )
                row = conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,)).fetchone()
                return dict(row)

    def delete_user_account(self, user_id: int) -> bool:
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute("DELETE FROM users WHERE id = ?;", (user_id,))
                return cursor.rowcount > 0

    def revoke_token(self, jti: str, user_id: int, expires_at: str) -> None:
        now_iso = datetime.now().isoformat()
        with self._lock:
            with self._get_connection() as conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO revoked_tokens (jti, user_id, expires_at, revoked_at)
                    VALUES (?, ?, ?, ?);
                    """,
                    (jti, user_id, expires_at, now_iso),
                )

    def is_token_revoked(self, jti: str) -> bool:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE jti = ?;", (jti,)
            ).fetchone()
            return row is not None

    def get_user_preferences(self, user_id: int) -> Optional[dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM user_preferences WHERE user_id = ?;", (user_id,)
            ).fetchone()
            return dict(row) if row else None

    def upsert_user_preferences(
        self,
        user_id: int,
        productivity_goals_json: Optional[str] = None,
        daily_focus_target_minutes: Optional[int] = None,
        work_start_hour: Optional[str] = None,
        work_end_hour: Optional[str] = None,
        theme: Optional[str] = None,
        ai_consent: Optional[bool] = None,
        focus_interval_minutes: Optional[int] = None,
        short_break_minutes: Optional[int] = None,
        long_break_minutes: Optional[int] = None,
        language: Optional[str] = None,
    ) -> dict[str, Any]:
        now_iso = datetime.now().isoformat()
        with self._lock:
            with self._get_connection() as conn:
                existing = conn.execute(
                    "SELECT * FROM user_preferences WHERE user_id = ?;", (user_id,)
                ).fetchone()
                goals = productivity_goals_json if productivity_goals_json is not None else (existing["productivity_goals"] if existing else "[]")
                target = daily_focus_target_minutes if daily_focus_target_minutes is not None else (existing["daily_focus_target_minutes"] if existing else 240)
                w_start = work_start_hour if work_start_hour is not None else (existing["work_start_hour"] if existing else "09:00")
                w_end = work_end_hour if work_end_hour is not None else (existing["work_end_hour"] if existing else "18:00")
                th = theme if theme is not None else (existing["theme"] if existing else "dark")
                consent = int(bool(ai_consent)) if ai_consent is not None else (existing["ai_consent"] if existing else 0)
                f_int = focus_interval_minutes if focus_interval_minutes is not None else (existing["focus_interval_minutes"] if existing and "focus_interval_minutes" in existing.keys() else 25)
                s_brk = short_break_minutes if short_break_minutes is not None else (existing["short_break_minutes"] if existing and "short_break_minutes" in existing.keys() else 5)
                l_brk = long_break_minutes if long_break_minutes is not None else (existing["long_break_minutes"] if existing and "long_break_minutes" in existing.keys() else 15)
                lang = language if language is not None else (existing["language"] if existing and "language" in existing.keys() else "en")
                conn.execute(
                    """
                    INSERT INTO user_preferences
                        (user_id, productivity_goals, daily_focus_target_minutes,
                         work_start_hour, work_end_hour, theme, ai_consent,
                         focus_interval_minutes, short_break_minutes, long_break_minutes, language, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(user_id) DO UPDATE SET
                        productivity_goals = excluded.productivity_goals,
                        daily_focus_target_minutes = excluded.daily_focus_target_minutes,
                        work_start_hour = excluded.work_start_hour,
                        work_end_hour = excluded.work_end_hour,
                        theme = excluded.theme,
                        ai_consent = excluded.ai_consent,
                        focus_interval_minutes = excluded.focus_interval_minutes,
                        short_break_minutes = excluded.short_break_minutes,
                        long_break_minutes = excluded.long_break_minutes,
                        language = excluded.language,
                        updated_at = excluded.updated_at;
                    """,
                    (user_id, goals, target, w_start, w_end, th, consent, f_int, s_brk, l_brk, lang, now_iso),
                )
                row = conn.execute(
                    "SELECT * FROM user_preferences WHERE user_id = ?;", (user_id,)
                ).fetchone()
                return dict(row)

    def create_study_task(
        self,
        user_id: int,
        title: str,
        description: str = "",
        status: str = "todo",
        priority: str = "medium",
        due_date: Optional[str] = None,
        estimated_minutes: int = 25,
    ) -> dict[str, Any]:
        now_iso = datetime.now().isoformat()
        completed_at = now_iso if status == "completed" else None
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO study_tasks
                        (user_id, title, description, status, priority, due_date,
                         estimated_minutes, completed_at, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (user_id, title.strip(), description.strip(), status, priority, due_date, estimated_minutes, completed_at, now_iso, now_iso),
                )
                row = conn.execute(
                    "SELECT * FROM study_tasks WHERE id = ?;", (int(cursor.lastrowid),)
                ).fetchone()
                return dict(row)

    def list_study_tasks(
        self,
        user_id: int,
        status: Optional[str] = None,
        priority: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM study_tasks WHERE user_id = ?"
        params: list[Any] = [user_id]
        if status:
            query += " AND status = ?"
            params.append(status)
        if priority:
            query += " AND priority = ?"
            params.append(priority)
        query += " ORDER BY id DESC;"
        with self._get_connection() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
            return [dict(r) for r in rows]

    def get_study_task(self, task_id: int) -> Optional[dict[str, Any]]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM study_tasks WHERE id = ?;", (task_id,)).fetchone()
            return dict(row) if row else None

    def update_study_task(self, task_id: int, user_id: int, **fields: Any) -> Optional[dict[str, Any]]:
        now_iso = datetime.now().isoformat()
        with self._lock:
            with self._get_connection() as conn:
                existing = conn.execute(
                    "SELECT * FROM study_tasks WHERE id = ? AND user_id = ?;",
                    (task_id, user_id),
                ).fetchone()
                if not existing:
                    return None
                new_title = fields.get("title", existing["title"])
                new_desc = fields.get("description", existing["description"])
                new_status = fields.get("status", existing["status"])
                new_priority = fields.get("priority", existing["priority"])
                new_due = fields.get("due_date", existing["due_date"])
                new_est = fields.get("estimated_minutes", existing["estimated_minutes"])
                completed_at = existing["completed_at"]
                if new_status == "completed" and not completed_at:
                    completed_at = now_iso
                elif new_status != "completed":
                    completed_at = None
                conn.execute(
                    """
                    UPDATE study_tasks
                    SET title = ?, description = ?, status = ?, priority = ?,
                        due_date = ?, estimated_minutes = ?, completed_at = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?;
                    """,
                    (new_title, new_desc, new_status, new_priority, new_due, new_est, completed_at, now_iso, task_id, user_id),
                )
                row = conn.execute("SELECT * FROM study_tasks WHERE id = ?;", (task_id,)).fetchone()
                return dict(row)

    def delete_study_task(self, task_id: int, user_id: int) -> bool:
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    "DELETE FROM study_tasks WHERE id = ? AND user_id = ?;",
                    (task_id, user_id),
                )
                return cursor.rowcount > 0

    def create_focus_session(
        self,
        user_id: int,
        mode: str,
        planned_minutes: int,
        actual_seconds: float,
        start_time: str,
        end_time: str,
        session_date: str,
        task_id: Optional[int] = None,
        notes: str = "",
        client_session_id: Optional[str] = None,
    ) -> dict[str, Any]:
        now_iso = datetime.now().isoformat()
        clean_cid = client_session_id.strip() if client_session_id else None
        with self._lock:
            with self._get_connection() as conn:
                if clean_cid:
                    existing = conn.execute(
                        "SELECT * FROM focus_sessions WHERE user_id = ? AND client_session_id = ?;",
                        (user_id, clean_cid),
                    ).fetchone()
                    if existing:
                        return dict(existing)

                cursor = conn.execute(
                    """
                    INSERT INTO focus_sessions
                        (user_id, task_id, mode, planned_minutes, actual_seconds,
                         start_time, end_time, session_date, notes, client_session_id, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        user_id,
                        task_id,
                        mode,
                        planned_minutes,
                        max(0.0, actual_seconds),
                        start_time,
                        end_time,
                        session_date,
                        notes.strip(),
                        clean_cid,
                        now_iso,
                    ),
                )
                row = conn.execute(
                    "SELECT * FROM focus_sessions WHERE id = ?;", (int(cursor.lastrowid),)
                ).fetchone()
                return dict(row)

    def unlock_achievement(
        self,
        user_id: int,
        badge_key: str,
        title: str,
        description: str,
    ) -> tuple[bool, dict[str, Any]]:
        """Unlock a badge if not already unlocked. Returns (newly_unlocked, row)."""
        now_iso = datetime.now().isoformat()
        with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    """
                    INSERT OR IGNORE INTO user_achievements
                        (user_id, badge_key, title, description, unlocked_at)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (user_id, badge_key, title, description, now_iso),
                )
                newly_unlocked = cursor.rowcount > 0
                row = conn.execute(
                    "SELECT * FROM user_achievements WHERE user_id = ? AND badge_key = ?;",
                    (user_id, badge_key),
                ).fetchone()
                return newly_unlocked, dict(row)

    def list_user_achievements(self, user_id: int) -> list[dict[str, Any]]:
        """Return all unlocked achievements for a user ordered by unlock time."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM user_achievements WHERE user_id = ? ORDER BY id ASC;",
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_focus_sessions(
        self, user_id: int, session_date: Optional[str] = None
    ) -> list[dict[str, Any]]:
        with self._get_connection() as conn:
            if session_date:
                rows = conn.execute(
                    "SELECT * FROM focus_sessions WHERE user_id = ? AND session_date = ? ORDER BY id DESC;",
                    (user_id, session_date),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM focus_sessions WHERE user_id = ? ORDER BY id DESC;",
                    (user_id,),
                ).fetchall()
            return [dict(r) for r in rows]

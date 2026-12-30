from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .paths import DATABASE_FILE


SCHEMA_VERSION = 8


class Database:
    """SQLite-хранилище с безопасными миграциями между версиями приложения."""

    def __init__(self, path: Path = DATABASE_FILE) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    @staticmethod
    def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
        return {str(row["name"]) for row in connection.execute(f"PRAGMA table_info({table})")}

    @contextmanager
    def connection(self):
        connection = self.connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS ranker_state (
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    signature TEXT NOT NULL,
                    state_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    source_url TEXT NOT NULL,
                    source TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    clip_count INTEGER NOT NULL,
                    clip_duration INTEGER NOT NULL,
                    aspect_ratio TEXT NOT NULL,
                    quality TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    error TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_created_at
                    ON jobs(created_at DESC);

                CREATE TABLE IF NOT EXISTS streamer_profiles (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS feedback (
                    id TEXT PRIMARY KEY,
                    job_id TEXT,
                    rating INTEGER NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE SET NULL
                );
                """
            )

            # Additive migrations preserve existing user's queue and feedback.
            job_columns = self._columns(connection, "jobs")
            job_migrations = {
                "progress": "INTEGER NOT NULL DEFAULT 0",
                "stage": "TEXT NOT NULL DEFAULT ''",
                "source_path": "TEXT",
                "whisper_model": "TEXT NOT NULL DEFAULT 'base'",
                "keep_source": "INTEGER NOT NULL DEFAULT 0",
                "moment_type": "TEXT NOT NULL DEFAULT 'all'",
                "streamer_profile_id": "TEXT NOT NULL DEFAULT ''",
                "hint_times": "TEXT NOT NULL DEFAULT '[]'",
                "editor_prompt": "TEXT NOT NULL DEFAULT ''",
                "game_profile": "TEXT NOT NULL DEFAULT ''",
                "trim_pauses": "INTEGER NOT NULL DEFAULT 0",
                "profile_settings_json": "TEXT NOT NULL DEFAULT '{}'",
                "profile_name": "TEXT NOT NULL DEFAULT ''",
                "profile_notes": "TEXT NOT NULL DEFAULT ''",
            }
            for name, definition in job_migrations.items():
                if name not in job_columns:
                    connection.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")

            profiles_columns = self._columns(connection, "streamer_profiles")
            if "settings_json" not in profiles_columns:
                connection.execute("ALTER TABLE streamer_profiles ADD COLUMN settings_json TEXT NOT NULL DEFAULT '{}'")
            if "avatar_reference_json" not in profiles_columns:
                connection.execute("ALTER TABLE streamer_profiles ADD COLUMN avatar_reference_json TEXT NOT NULL DEFAULT '{}'")
            if "profile_name" not in job_columns:
                connection.execute("""UPDATE jobs SET profile_name=COALESCE(
                    (SELECT name FROM streamer_profiles WHERE id=jobs.streamer_profile_id),''),
                    profile_notes=COALESCE((SELECT notes FROM streamer_profiles WHERE id=jobs.streamer_profile_id),'')
                    WHERE streamer_profile_id!=''""")

            feedback_columns = self._columns(connection, "feedback")
            if "clip_id" not in feedback_columns:
                connection.execute("ALTER TABLE feedback ADD COLUMN clip_id TEXT")
            if "features_json" not in feedback_columns:
                connection.execute("ALTER TABLE feedback ADD COLUMN features_json TEXT NOT NULL DEFAULT '{}' ")

            if "source_group" not in feedback_columns:
                connection.execute("ALTER TABLE feedback ADD COLUMN source_group TEXT NOT NULL DEFAULT ''")
                connection.execute("""UPDATE feedback SET source_group=COALESCE(
                    (SELECT source_url FROM jobs WHERE jobs.id=feedback.job_id),job_id,'')
                    WHERE source_group=''""")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS clips (
                    id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    title TEXT NOT NULL,
                    start_sec REAL NOT NULL,
                    end_sec REAL NOT NULL,
                    duration REAL NOT NULL,
                    score REAL NOT NULL DEFAULT 0,
                    transcript TEXT NOT NULL DEFAULT '',
                    features_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_clips_created_at
                    ON clips(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_clips_job_id
                    ON clips(job_id);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_feedback_clip_unique
                    ON feedback(clip_id) WHERE clip_id IS NOT NULL;
                """
            )
            clip_columns = self._columns(connection, "clips")
            if "published" not in clip_columns:
                connection.execute("ALTER TABLE clips ADD COLUMN published INTEGER NOT NULL DEFAULT 0")
            if "publication_draft_json" not in clip_columns:
                connection.execute("ALTER TABLE clips ADD COLUMN publication_draft_json TEXT NOT NULL DEFAULT '{}'")
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def execute(self, query: str, parameters: tuple[Any, ...] = ()) -> int:
        with self.connection() as connection:
            cursor = connection.execute(query, parameters)
            return cursor.rowcount

    def fetch_all(
        self, query: str, parameters: tuple[Any, ...] = ()
    ) -> list[dict[str, Any]]:
        with self.connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
            return [dict(row) for row in rows]

    def fetch_one(
        self, query: str, parameters: tuple[Any, ...] = ()
    ) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(query, parameters).fetchone()
            return dict(row) if row else None

    def recover_interrupted_jobs(self) -> int:
        """Return jobs left in running state to the resumable queue after a crash."""
        from datetime import datetime

        now = datetime.now().astimezone().isoformat(timespec="seconds")
        return self.execute(
            """UPDATE jobs SET status='queued', progress=0,
               stage='Возобновление после перезапуска', updated_at=?
               WHERE status='running'""",
            (now,),
        )

    def integrity_check(self) -> str:
        with self.connection() as connection:
            result = connection.execute("PRAGMA integrity_check").fetchone()
            return str(result[0]) if result else "unknown"

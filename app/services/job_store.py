import sqlite3
import threading
from secrets import token_urlsafe
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from app.config import DB_PATH, MAX_TRANSCRIPTION_CONCURRENCY, SESSION_TTL_SECONDS


ACTIVE_STATUSES = {"uploading", "queued", "transcribing", "writing_markdown"}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(value: datetime | None = None) -> str:
    return (value or utc_now()).isoformat()


def from_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


def clamp_concurrency(value: int) -> int:
    return max(1, min(MAX_TRANSCRIPTION_CONCURRENCY, int(value)))


class JobStore:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self._lock = threading.RLock()
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    original_filename TEXT NOT NULL,
                    upload_path TEXT NOT NULL,
                    markdown_path TEXT,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT,
                    expires_at TEXT NOT NULL,
                    upload_deleted INTEGER NOT NULL DEFAULT 0,
                    deleted_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    csrf_token TEXT,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
                """
            )
            self._ensure_column(conn, "sessions", "csrf_token", "TEXT")
            self._ensure_session_tokens(conn)
            conn.execute(
                """
                INSERT OR IGNORE INTO settings (key, value)
                VALUES ('concurrency_limit', '1')
                """
            )

    def create_session(self, session_id: str) -> dict:
        now = utc_now()
        expires_at = now + timedelta(seconds=SESSION_TTL_SECONDS)
        csrf_token = token_urlsafe(32)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO sessions (
                    id, csrf_token, created_at, expires_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (session_id, csrf_token, to_iso(now), to_iso(expires_at)),
            )
        return {
            "id": session_id,
            "csrf_token": csrf_token,
            "created_at": to_iso(now),
            "expires_at": to_iso(expires_at),
        }

    def get_active_session(self, session_id: str | None) -> dict | None:
        if not session_id:
            return None
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
        if not row:
            return None
        session = dict(row)
        expires_at = from_iso(session["expires_at"])
        if expires_at and expires_at <= utc_now():
            return None
        if not session.get("csrf_token"):
            session["csrf_token"] = self.rotate_csrf_token(session["id"])
        return session

    def rotate_csrf_token(self, session_id: str) -> str:
        csrf_token = token_urlsafe(32)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET csrf_token = ?
                WHERE id = ?
                """,
                (csrf_token, session_id),
            )
        return csrf_token

    def create_job(
        self,
        *,
        job_id: str,
        session_id: str,
        original_filename: str,
        upload_path: Path,
    ) -> dict:
        now = utc_now()
        expires_at = now + timedelta(seconds=SESSION_TTL_SECONDS)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, session_id, original_filename, upload_path, status,
                    progress, created_at, updated_at, expires_at
                )
                VALUES (?, ?, ?, ?, 'uploading', 5, ?, ?, ?)
                """,
                (
                    job_id,
                    session_id,
                    original_filename,
                    str(upload_path),
                    to_iso(now),
                    to_iso(now),
                    to_iso(expires_at),
                ),
            )
        return self.get_job(job_id)

    def get_job(self, job_id: str, session_id: str | None = None) -> dict | None:
        query = "SELECT * FROM jobs WHERE id = ? AND deleted_at IS NULL"
        params: list[str] = [job_id]
        if session_id is not None:
            query += " AND session_id = ?"
            params.append(session_id)
        with self._lock, self._connect() as conn:
            row = conn.execute(query, params).fetchone()
        return self._row_to_job(row) if row else None

    def list_jobs(self, session_id: str) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM jobs
                WHERE session_id = ? AND deleted_at IS NULL
                ORDER BY created_at DESC
                """,
                (session_id,),
            ).fetchall()
        return [self._row_to_job(row) for row in rows]

    def list_active_jobs(self) -> list[dict]:
        placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM jobs
                WHERE deleted_at IS NULL AND status IN ({placeholders})
                ORDER BY created_at ASC
                """,
                tuple(ACTIVE_STATUSES),
            ).fetchall()
        return [self._row_to_job(row) for row in rows]

    def mark_stale_active_jobs_failed(self) -> None:
        now = to_iso()
        placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
        with self._lock, self._connect() as conn:
            conn.execute(
                f"""
                UPDATE jobs
                SET status = 'failed',
                    progress = 100,
                    error = 'Server restarted before this job finished.',
                    updated_at = ?,
                    completed_at = COALESCE(completed_at, ?)
                WHERE deleted_at IS NULL AND status IN ({placeholders})
                """,
                (now, now, *ACTIVE_STATUSES),
            )

    def update_job(self, job_id: str, **fields: object) -> dict | None:
        if not fields:
            return self.get_job(job_id)
        fields["updated_at"] = to_iso()
        assignments = ", ".join(f"{key} = ?" for key in fields)
        values = [self._serialize(value) for value in fields.values()]
        values.append(job_id)
        with self._lock, self._connect() as conn:
            conn.execute(
                f"UPDATE jobs SET {assignments} WHERE id = ? AND deleted_at IS NULL",
                values,
            )
        return self.get_job(job_id)

    def delete_job(self, job_id: str, session_id: str) -> dict | None:
        job = self.get_job(job_id, session_id)
        if not job:
            return None
        now = to_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE jobs
                SET deleted_at = ?, updated_at = ?
                WHERE id = ? AND session_id = ?
                """,
                (now, now, job_id, session_id),
            )
        return job

    def cleanup_expired_uploads(self) -> int:
        now = to_iso()
        jobs = self._jobs_with_expired_uploads(now)
        deleted = 0
        for job in jobs:
            upload_path = Path(job["upload_path"])
            if upload_path.exists():
                try:
                    upload_path.unlink()
                    deleted += 1
                except OSError:
                    continue
            self.update_job(job["id"], upload_deleted=1)
        return deleted

    def get_concurrency_limit(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = 'concurrency_limit'"
            ).fetchone()
        return clamp_concurrency(int(row["value"]) if row else 1)

    def set_concurrency_limit(self, value: int) -> int:
        limit = clamp_concurrency(value)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value)
                VALUES ('concurrency_limit', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (str(limit),),
            )
        return limit

    def existing_markdown_jobs(
        self, session_id: str, job_ids: Iterable[str] | None = None
    ) -> list[dict]:
        jobs = self.list_jobs(session_id)
        requested = set(job_ids or [])
        if requested:
            jobs = [job for job in jobs if job["id"] in requested]
        return [
            job
            for job in jobs
            if job["status"] == "completed"
            and job["markdown_path"]
            and Path(job["markdown_path"]).exists()
        ]

    def _jobs_with_expired_uploads(self, now: str) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM jobs
                WHERE upload_deleted = 0 AND expires_at <= ?
                """,
                (now,),
            ).fetchall()
        return [self._row_to_job(row) for row in rows]

    def _ensure_column(
        self, conn: sqlite3.Connection, table: str, column: str, definition: str
    ) -> None:
        columns = {
            row["name"]
            for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def _ensure_session_tokens(self, conn: sqlite3.Connection) -> None:
        rows = conn.execute(
            """
            SELECT id FROM sessions
            WHERE csrf_token IS NULL OR csrf_token = ''
            """
        ).fetchall()
        for row in rows:
            conn.execute(
                "UPDATE sessions SET csrf_token = ? WHERE id = ?",
                (token_urlsafe(32), row["id"]),
            )

    def _row_to_job(self, row: sqlite3.Row) -> dict:
        job = dict(row)
        job["progress"] = int(job["progress"])
        job["upload_deleted"] = bool(job["upload_deleted"])
        return job

    def _serialize(self, value: object) -> object:
        if isinstance(value, datetime):
            return to_iso(value)
        return value


job_store = JobStore()

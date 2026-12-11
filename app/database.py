from __future__ import annotations

import psycopg
from psycopg.rows import dict_row

from app.config import settings


def _connect():
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(
        settings.database_url,
        connect_timeout=10,
        row_factory=dict_row,
    )


def initialize_database() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telegram_sessions (
                session_id TEXT PRIMARY KEY,
                encrypted_session BYTEA NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )


def save_encrypted_session(session_id: str, encrypted_session: bytes) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO telegram_sessions (session_id, encrypted_session)
            VALUES (%s, %s)
            """,
            (session_id, encrypted_session),
        )


def load_encrypted_session(session_id: str) -> bytes | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT encrypted_session FROM telegram_sessions WHERE session_id = %s",
            (session_id,),
        ).fetchone()
    return bytes(row["encrypted_session"]) if row else None

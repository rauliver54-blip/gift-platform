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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telegram_bot_users (
                telegram_user_id BIGINT PRIMARY KEY,
                chat_id BIGINT NOT NULL,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS gift_request_links (
                token TEXT PRIMARY KEY,
                recipient_username TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                active BOOLEAN NOT NULL DEFAULT TRUE,
                visit_count BIGINT NOT NULL DEFAULT 0,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )


def register_bot_user(
    telegram_user_id: int,
    chat_id: int,
    username: str | None,
    first_name: str | None,
    last_name: str | None,
) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO telegram_bot_users
                (telegram_user_id, chat_id, username, first_name, last_name)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (telegram_user_id) DO UPDATE SET
                chat_id = EXCLUDED.chat_id,
                username = EXCLUDED.username,
                first_name = EXCLUDED.first_name,
                last_name = EXCLUDED.last_name,
                last_seen_at = NOW()
            """,
            (telegram_user_id, chat_id, username, first_name, last_name),
        )


def list_bot_users() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT telegram_user_id, chat_id, username, first_name, last_name,
                   first_seen_at, last_seen_at
            FROM telegram_bot_users
            ORDER BY last_seen_at DESC
            LIMIT 500
            """
        ).fetchall()
    return [dict(row) for row in rows]


def create_gift_link(
    token: str, recipient_username: str, title: str, description: str
) -> dict:
    with _connect() as conn:
        row = conn.execute(
            """
            INSERT INTO gift_request_links (token, recipient_username, title, description)
            VALUES (%s, %s, %s, %s)
            RETURNING token, recipient_username, title, description, active, visit_count, created_at
            """,
            (token, recipient_username, title, description),
        ).fetchone()
    return dict(row)


def get_gift_link(token: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT token, recipient_username, title, description, active, visit_count, created_at
            FROM gift_request_links WHERE token = %s
            """,
            (token,),
        ).fetchone()
    return dict(row) if row else None


def list_gift_links() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT token, recipient_username, title, description, active, visit_count, created_at
            FROM gift_request_links ORDER BY created_at DESC LIMIT 500
            """
        ).fetchall()
    return [dict(row) for row in rows]


def record_gift_link_visit(token: str) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE gift_request_links SET visit_count = visit_count + 1 WHERE token = %s",
            (token,),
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


def deactivate_gift_link(token: str) -> bool:
    """Disable a public gift-request link without deleting its audit record."""
    with _connect() as conn:
        row = conn.execute(
            "UPDATE gift_request_links SET active = FALSE WHERE token = %s RETURNING token",
            (token,),
        ).fetchone()
    return row is not None

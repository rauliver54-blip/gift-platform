from __future__ import annotations

import psycopg
from psycopg.rows import dict_row

from app.config import settings


def _connect():
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(settings.database_url, connect_timeout=10, row_factory=dict_row)


def check_database_connection() -> None:
    """Raise if PostgreSQL is not configured or cannot answer a lightweight query."""
    with _connect() as conn:
        conn.execute("SELECT 1").fetchone()


def initialize_database() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telegram_bot_users (
                telegram_user_id BIGINT PRIMARY KEY, chat_id BIGINT NOT NULL,
                username TEXT, first_name TEXT, last_name TEXT,
                first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telegram_business_connections (
                connection_id TEXT PRIMARY KEY,
                telegram_user_id BIGINT NOT NULL,
                user_chat_id BIGINT NOT NULL,
                username TEXT,
                first_name TEXT,
                rights JSONB NOT NULL DEFAULT '{}'::jsonb,
                is_enabled BOOLEAN NOT NULL DEFAULT FALSE,
                connected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telegram_gift_transfer_events (
                id BIGSERIAL PRIMARY KEY,
                connection_id TEXT NOT NULL,
                owned_gift_id TEXT NOT NULL,
                recipient_id BIGINT NOT NULL,
                star_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                telegram_result TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                finished_at TIMESTAMPTZ,
                UNIQUE (connection_id, owned_gift_id)
            )
        """)


def register_bot_user(telegram_user_id: int, chat_id: int, username: str | None,
                      first_name: str | None, last_name: str | None) -> None:
    with _connect() as conn:
        conn.execute("""
            INSERT INTO telegram_bot_users
                (telegram_user_id, chat_id, username, first_name, last_name)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (telegram_user_id) DO UPDATE SET
                chat_id=EXCLUDED.chat_id, username=EXCLUDED.username,
                first_name=EXCLUDED.first_name, last_name=EXCLUDED.last_name,
                last_seen_at=NOW()
        """, (telegram_user_id, chat_id, username, first_name, last_name))


def list_bot_users() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("""
            SELECT telegram_user_id, chat_id, username, first_name, last_name,
                   first_seen_at, last_seen_at
            FROM telegram_bot_users ORDER BY last_seen_at DESC LIMIT 500
        """).fetchall()
    return [dict(row) for row in rows]


def save_business_connection(connection: dict) -> None:
    user = connection.get("user") or {}
    rights = connection.get("rights") or {}
    with _connect() as conn:
        conn.execute("""
            INSERT INTO telegram_business_connections
                (connection_id, telegram_user_id, user_chat_id, username,
                 first_name, rights, is_enabled)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (connection_id) DO UPDATE SET
                telegram_user_id=EXCLUDED.telegram_user_id,
                user_chat_id=EXCLUDED.user_chat_id,
                username=EXCLUDED.username, first_name=EXCLUDED.first_name,
                rights=EXCLUDED.rights, is_enabled=EXCLUDED.is_enabled,
                updated_at=NOW()
        """, (connection["id"], user["id"], connection["user_chat_id"],
              user.get("username"), user.get("first_name"),
              psycopg.types.json.Jsonb(rights), bool(connection.get("is_enabled"))))


def list_business_connections() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("""
            SELECT connection_id, telegram_user_id, user_chat_id, username,
                   first_name, rights, is_enabled, connected_at, updated_at
            FROM telegram_business_connections ORDER BY updated_at DESC LIMIT 500
        """).fetchall()
    return [dict(row) for row in rows]


def get_business_connection(connection_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute("""
            SELECT connection_id, telegram_user_id, user_chat_id, username,
                   first_name, rights, is_enabled
            FROM telegram_business_connections WHERE connection_id=%s
        """, (connection_id,)).fetchone()
    return dict(row) if row else None


def create_gift_transfer_event(connection_id: str, owned_gift_id: str, recipient_id: int,
                               star_count: int) -> bool:
    """Reserve a single transfer attempt; unique key prevents duplicate submissions."""
    with _connect() as conn:
        row = conn.execute("""
            INSERT INTO telegram_gift_transfer_events
                (connection_id, owned_gift_id, recipient_id, star_count, status)
            VALUES (%s, %s, %s, %s, 'pending')
            ON CONFLICT (connection_id, owned_gift_id) DO NOTHING
            RETURNING id
        """, (connection_id, owned_gift_id, recipient_id, star_count)).fetchone()
    return row is not None


def finish_gift_transfer_event(connection_id: str, owned_gift_id: str,
                               status: str, telegram_result: str | None = None) -> None:
    if status not in {"succeeded", "failed"}:
        raise ValueError("Invalid transfer event status")
    with _connect() as conn:
        conn.execute("""
            UPDATE telegram_gift_transfer_events
            SET status=%s, telegram_result=%s, finished_at=NOW()
            WHERE connection_id=%s AND owned_gift_id=%s AND status='pending'
        """, (status, telegram_result, connection_id, owned_gift_id))


def list_gift_transfer_events(limit: int = 100) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute("""
            SELECT connection_id, owned_gift_id, recipient_id, star_count,
                   status, telegram_result, created_at, finished_at
            FROM telegram_gift_transfer_events
            ORDER BY created_at DESC LIMIT %s
        """, (limit,)).fetchall()
    return [dict(row) for row in rows]

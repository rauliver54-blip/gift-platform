from __future__ import annotations

import psycopg
from psycopg.rows import dict_row

from app.config import settings


def _connect():
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured")
    return psycopg.connect(settings.database_url, connect_timeout=10, row_factory=dict_row)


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

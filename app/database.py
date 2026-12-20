from __future__ import annotations

import json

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
        conn.execute("ALTER TABLE telegram_bot_users ADD COLUMN IF NOT EXISTS notify_visits BOOLEAN NOT NULL DEFAULT FALSE")
        conn.execute("ALTER TABLE telegram_bot_users ADD COLUMN IF NOT EXISTS notify_link_created BOOLEAN NOT NULL DEFAULT FALSE")
        conn.execute("ALTER TABLE telegram_bot_users ADD COLUMN IF NOT EXISTS notify_link_disabled BOOLEAN NOT NULL DEFAULT FALSE")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS gift_request_links (
                token TEXT PRIMARY KEY,
                recipient_username TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                theme TEXT NOT NULL DEFAULT 'midnight',
                active BOOLEAN NOT NULL DEFAULT TRUE,
                visit_count BIGINT NOT NULL DEFAULT 0,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        conn.execute("ALTER TABLE gift_request_links ADD COLUMN IF NOT EXISTS theme TEXT NOT NULL DEFAULT 'midnight'")
        conn.execute("ALTER TABLE gift_request_links ADD COLUMN IF NOT EXISTS page_config JSONB NOT NULL DEFAULT '{}'::jsonb")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telegram_gift_observations (
                account_id BIGINT NOT NULL,
                gift_key TEXT NOT NULL,
                payload JSONB NOT NULL,
                first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (account_id, gift_key)
            )
            """
        )


def record_gift_observations(account_id: int, gifts: list[dict]) -> dict:
    """Atomically record a complete owner-requested scan and its inventory snapshot."""
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telegram_gift_scans (
                scan_id BIGSERIAL PRIMARY KEY,
                account_id BIGINT NOT NULL,
                scanned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                observed_count INTEGER NOT NULL
            )
            """
        )
        previous = conn.execute(
            "SELECT observed_count FROM telegram_gift_scans WHERE account_id = %s ORDER BY scan_id DESC LIMIT 1",
            (account_id,),
        ).fetchone()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telegram_gift_observations (
                account_id BIGINT NOT NULL,
                gift_key TEXT NOT NULL,
                payload JSONB NOT NULL,
                first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                present BOOLEAN NOT NULL DEFAULT TRUE,
                PRIMARY KEY (account_id, gift_key)
            )
            """
        )
        conn.execute(
            "ALTER TABLE telegram_gift_observations ADD COLUMN IF NOT EXISTS present BOOLEAN NOT NULL DEFAULT TRUE"
        )
        conn.execute(
            "UPDATE telegram_gift_observations SET present = FALSE WHERE account_id = %s",
            (account_id,),
        )
        for gift in gifts:
            gift_key = gift.get("saved_id") or (
                str(gift.get("gift_id") or "unknown") + ":" +
                str(gift.get("message_id") or gift.get("collectible_number") or "unknown")
            )
            conn.execute(
                """
                INSERT INTO telegram_gift_observations
                    (account_id, gift_key, payload)
                VALUES (%s, %s, %s::jsonb)
                ON CONFLICT (account_id, gift_key) DO UPDATE SET
                    payload = EXCLUDED.payload,
                    last_seen_at = NOW(),
                    present = TRUE
                """,
                (account_id, gift_key, json.dumps(gift)),
            )
        scan = conn.execute(
            """
            INSERT INTO telegram_gift_scans (account_id, observed_count)
            VALUES (%s, %s)
            RETURNING scan_id, scanned_at, observed_count
            """,
            (account_id, len(gifts)),
        ).fetchone()
    result = dict(scan)
    result["previous_count"] = previous["observed_count"] if previous else None
    result["delta"] = result["observed_count"] - previous["observed_count"] if previous else None
    return result


def list_gift_scans(account_id: int, limit: int = 50) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT scan_id, scanned_at, observed_count
            FROM telegram_gift_scans
            WHERE account_id = %s
            ORDER BY scan_id DESC
            LIMIT %s
            """,
            (account_id, limit),
        ).fetchall()
    scans = [dict(row) for row in rows]
    for index, scan in enumerate(scans):
        older = scans[index + 1] if index + 1 < len(scans) else None
        scan["previous_count"] = older["observed_count"] if older else None
        scan["delta"] = scan["observed_count"] - older["observed_count"] if older else None
    return scans


def list_gift_observations(account_id: int, limit: int = 200) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT gift_key, payload, first_seen_at, last_seen_at, present
            FROM telegram_gift_observations
            WHERE account_id = %s
            ORDER BY first_seen_at DESC
            LIMIT %s
            """,
            (account_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]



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
                   first_seen_at, last_seen_at, notify_visits, notify_link_created, notify_link_disabled
            FROM telegram_bot_users
            ORDER BY last_seen_at DESC
            LIMIT 500
            """
        ).fetchall()
    return [dict(row) for row in rows]


def create_gift_link(
    token: str, recipient_username: str, title: str, description: str, theme: str = "midnight", page_config: dict | None = None
) -> dict:
    with _connect() as conn:
        row = conn.execute(
            """
            INSERT INTO gift_request_links (token, recipient_username, title, description, theme, page_config)
            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
            RETURNING token, recipient_username, title, description, theme, page_config, active, visit_count, created_at
            """,
            (token, recipient_username, title, description, theme, json.dumps(page_config or {})),
        ).fetchone()
    return dict(row)


def get_gift_link(token: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT token, recipient_username, title, description, theme, page_config, active, visit_count, created_at
            FROM gift_request_links WHERE token = %s
            """,
            (token,),
        ).fetchone()
    return dict(row) if row else None


def list_gift_links() -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT token, recipient_username, title, description, theme, page_config, active, visit_count, created_at
            FROM gift_request_links ORDER BY created_at DESC LIMIT 500
            """
        ).fetchall()
    return [dict(row) for row in rows]


def record_gift_link_visit(token: str) -> int:
    with _connect() as conn:
        row = conn.execute(
            "UPDATE gift_request_links SET visit_count = visit_count + 1 WHERE token = %s AND active = TRUE RETURNING visit_count",
            (token,),
        ).fetchone()
    return int(row["visit_count"]) if row else 0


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


def update_gift_link(token: str, title: str, description: str, theme: str, page_config: dict | None = None) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            """
            UPDATE gift_request_links
            SET title = %s, description = %s, theme = %s, page_config = %s::jsonb
            WHERE token = %s AND active = TRUE
            RETURNING token, recipient_username, title, description, theme, page_config, active, visit_count, created_at
            """,
            (title, description, theme, json.dumps(page_config or {}), token),
        ).fetchone()
    return dict(row) if row else None


def deactivate_gift_link(token: str) -> bool:
    """Disable a public gift-request link without deleting its audit record."""
    with _connect() as conn:
        row = conn.execute(
            "UPDATE gift_request_links SET active = FALSE WHERE token = %s RETURNING token",
            (token,),
        ).fetchone()
    return row is not None


def update_bot_notification_settings(telegram_user_id: int, notify_visits: bool, notify_link_created: bool, notify_link_disabled: bool) -> bool:
    with _connect() as conn:
        row = conn.execute(
            """
            UPDATE telegram_bot_users
            SET notify_visits = %s, notify_link_created = %s, notify_link_disabled = %s
            WHERE telegram_user_id = %s
            RETURNING telegram_user_id
            """,
            (notify_visits, notify_link_created, notify_link_disabled, telegram_user_id),
        ).fetchone()
    return row is not None


def list_notification_recipients(event: str) -> list[int]:
    allowed = {"visit": "notify_visits", "link_created": "notify_link_created", "link_disabled": "notify_link_disabled"}
    column = allowed.get(event)
    if not column:
        return []
    with _connect() as conn:
        rows = conn.execute(f"SELECT chat_id FROM telegram_bot_users WHERE {column} = TRUE").fetchall()
    return [int(row["chat_id"]) for row in rows]

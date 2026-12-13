import asyncio
import json
import unittest
from unittest.mock import patch

from starlette.requests import Request

from app.config import settings
from app.routers.telegram_bot import telegram_webhook


def make_request(payload: dict) -> Request:
    body = json.dumps(payload).encode("utf-8")

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/telegram/bot/webhook",
        "raw_path": b"/api/telegram/bot/webhook",
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 443),
    }
    return Request(scope, receive)


class BusinessConnectionWebhookTests(unittest.TestCase):
    def test_enabled_business_connection_is_persisted(self):
        update = {
            "business_connection": {
                "id": "business-connection-id",
                "user": {"id": 123456, "username": "test_user"},
                "user_chat_id": 123456,
                "is_enabled": True,
                "rights": {"can_view_gifts_and_stars": True},
            }
        }

        with (
            patch.object(settings, "bot_webhook_secret", "webhook-secret"),
            patch.object(settings, "database_url", "postgresql://test"),
            patch("app.routers.telegram_bot.save_business_connection") as save,
        ):
            result = asyncio.run(
                telegram_webhook(make_request(update), "webhook-secret")
            )

        self.assertEqual(result, {"ok": True})
        save.assert_called_once_with(update["business_connection"])

    def test_business_update_is_not_acknowledged_without_database(self):
        update = {
            "business_connection": {
                "id": "business-connection-id",
                "user": {"id": 123456},
                "user_chat_id": 123456,
                "is_enabled": True,
                "rights": {},
            }
        }

        with (
            patch.object(settings, "bot_webhook_secret", "webhook-secret"),
            patch.object(settings, "database_url", None),
            patch("app.routers.telegram_bot.save_business_connection") as save,
        ):
            with self.assertRaises(Exception) as raised:
                asyncio.run(telegram_webhook(make_request(update), "webhook-secret"))

        self.assertEqual(getattr(raised.exception, "status_code", None), 503)
        save.assert_not_called()

    def test_revoked_business_connection_is_also_persisted(self):
        update = {
            "business_connection": {
                "id": "business-connection-id",
                "user": {"id": 123456},
                "user_chat_id": 123456,
                "is_enabled": False,
                "rights": {},
            }
        }

        with (
            patch.object(settings, "bot_webhook_secret", "webhook-secret"),
            patch.object(settings, "database_url", "postgresql://test"),
            patch("app.routers.telegram_bot.save_business_connection") as save,
        ):
            result = asyncio.run(
                telegram_webhook(make_request(update), "webhook-secret")
            )

        self.assertEqual(result, {"ok": True})
        save.assert_called_once_with(update["business_connection"])
        self.assertFalse(save.call_args.args[0]["is_enabled"])


if __name__ == "__main__":
    unittest.main()

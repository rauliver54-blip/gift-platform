import asyncio
import json
import unittest
from unittest.mock import patch

from starlette.requests import Request

from app.config import settings
from app.routers.telegram_bot import telegram_webhook


def make_request(payload: dict | None = None) -> Request:
    body = json.dumps(payload or {}).encode("utf-8")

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


class TelegramWebhookSecurityTests(unittest.TestCase):
    def test_webhook_rejects_request_when_secret_is_not_configured(self):
        with patch.object(settings, "bot_webhook_secret", None):
            with self.assertRaises(Exception) as raised:
                asyncio.run(telegram_webhook(make_request(), None))

        self.assertEqual(getattr(raised.exception, "status_code", None), 403)

    def test_webhook_rejects_missing_secret_header(self):
        with patch.object(settings, "bot_webhook_secret", "expected-secret"):
            with self.assertRaises(Exception) as raised:
                asyncio.run(telegram_webhook(make_request(), None))

        self.assertEqual(getattr(raised.exception, "status_code", None), 403)

    def test_webhook_rejects_incorrect_secret_header(self):
        with patch.object(settings, "bot_webhook_secret", "expected-secret"):
            with self.assertRaises(Exception) as raised:
                asyncio.run(telegram_webhook(make_request(), "wrong-secret"))

        self.assertEqual(getattr(raised.exception, "status_code", None), 403)

    def test_webhook_accepts_correct_secret_header(self):
        with patch.object(settings, "bot_webhook_secret", "expected-secret"):
            result = asyncio.run(
                telegram_webhook(make_request(), "expected-secret")
            )

        self.assertEqual(result, {"ok": True})


if __name__ == "__main__":
    unittest.main()

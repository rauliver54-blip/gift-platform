import asyncio
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from starlette.requests import Request

from app.config import settings
from app.routers.telegram_bot import MAX_WEBHOOK_BODY_BYTES, telegram_webhook


def make_request(body: bytes, content_length: str | None = None) -> Request:
    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    headers = []
    if content_length is not None:
        headers.append((b"content-length", content_length.encode("ascii")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": "/api/telegram/bot/webhook",
        "raw_path": b"/api/telegram/bot/webhook",
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 443),
    }
    return Request(scope, receive)


class WebhookPayloadValidationTests(unittest.TestCase):
    def call_webhook(self, body: bytes, content_length: str | None = None):
        with patch.object(settings, "bot_webhook_secret", "test-secret"):
            return asyncio.run(
                telegram_webhook(make_request(body, content_length), "test-secret")
            )

    def test_rejects_invalid_json(self):
        with self.assertRaises(HTTPException) as raised:
            self.call_webhook(b"{not-json")
        self.assertEqual(raised.exception.status_code, 400)

    def test_rejects_non_object_json(self):
        with self.assertRaises(HTTPException) as raised:
            self.call_webhook(b"[]")
        self.assertEqual(raised.exception.status_code, 400)

    def test_rejects_payload_over_limit_from_content_length(self):
        with self.assertRaises(HTTPException) as raised:
            self.call_webhook(b"{}", str(MAX_WEBHOOK_BODY_BYTES + 1))
        self.assertEqual(raised.exception.status_code, 413)

    def test_rejects_payload_over_limit_after_read(self):
        body = b" " * (MAX_WEBHOOK_BODY_BYTES + 1)
        with self.assertRaises(HTTPException) as raised:
            self.call_webhook(body)
        self.assertEqual(raised.exception.status_code, 413)

    def test_rejects_malformed_content_length(self):
        with self.assertRaises(HTTPException) as raised:
            self.call_webhook(b"{}", "not-a-number")
        self.assertEqual(raised.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()

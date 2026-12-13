import json
import unittest
from unittest.mock import MagicMock, patch

from app.config import settings
from app.routers.telegram_bot import telegram_request
from app.database import finish_gift_transfer_event


class TelegramRequestTests(unittest.TestCase):
    def test_rejects_missing_bot_token_without_network_call(self):
        with patch.object(settings, "bot_token", None), patch(
            "app.routers.telegram_bot.urllib.request.urlopen"
        ) as urlopen:
            with self.assertRaisesRegex(RuntimeError, "BOT_TOKEN is not configured"):
                telegram_request("getMe", {})

        urlopen.assert_not_called()

    def test_returns_result_for_successful_telegram_response(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps(
            {"ok": True, "result": {"id": 123, "is_bot": True}}
        ).encode("utf-8")

        with patch.object(settings, "bot_token", "test-token"), patch(
            "app.routers.telegram_bot.urllib.request.urlopen", return_value=response
        ) as urlopen:
            result = telegram_request("getMe", {})

        self.assertEqual(result, {"id": 123, "is_bot": True})
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 20)

    def test_raises_sanitized_error_when_telegram_rejects_request(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps(
            {"ok": False, "description": "private Telegram diagnostic"}
        ).encode("utf-8")

        with patch.object(settings, "bot_token", "test-token"), patch(
            "app.routers.telegram_bot.urllib.request.urlopen", return_value=response
        ):
            with self.assertRaisesRegex(RuntimeError, "Telegram API rejected getMe") as raised:
                telegram_request("getMe", {})

        self.assertNotIn("private Telegram diagnostic", str(raised.exception))


class TransferEventJournalTests(unittest.TestCase):
    def test_rejects_unknown_terminal_status_before_database_write(self):
        with patch("app.database._connect") as connect:
            with self.assertRaisesRegex(ValueError, "Invalid transfer event status"):
                finish_gift_transfer_event("connection", "gift", "unknown")

        connect.assert_not_called()

    def test_updates_only_pending_transfer_event(self):
        connection = MagicMock()
        context = MagicMock()
        context.__enter__.return_value = connection

        with patch("app.database._connect", return_value=context):
            finish_gift_transfer_event("connection", "gift", "failed", "Telegram rejected request")

        connection.execute.assert_called_once()
        args = connection.execute.call_args.args
        self.assertIn("status='pending'", args[0])
        self.assertEqual(
            args[1],
            ("failed", "Telegram rejected request", "connection", "gift"),
        )


if __name__ == "__main__":
    unittest.main()

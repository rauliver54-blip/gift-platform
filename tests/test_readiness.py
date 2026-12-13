import asyncio
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.main import readiness
from app.config import settings


class ReadinessEndpointTests(unittest.TestCase):
    def test_ready_when_database_is_available(self):
        with patch.object(settings, "database_url", "postgresql://test"), patch(
            "app.main.check_database_connection"
        ) as check:
            result = asyncio.run(readiness())

        check.assert_called_once_with()
        self.assertEqual(result, {"status": "ready", "checks": {"database": "ok"}})

    def test_not_ready_when_database_is_not_configured(self):
        with patch.object(settings, "database_url", None):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(readiness())

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(
            raised.exception.detail,
            {"status": "not_ready", "checks": {"database": "not_configured"}},
        )

    def test_not_ready_when_database_is_unavailable(self):
        with patch.object(settings, "database_url", "postgresql://test"), patch(
            "app.main.check_database_connection", side_effect=RuntimeError("private detail")
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(readiness())

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(
            raised.exception.detail,
            {"status": "not_ready", "checks": {"database": "unavailable"}},
        )
        self.assertNotIn("private detail", str(raised.exception.detail))


if __name__ == "__main__":
    unittest.main()

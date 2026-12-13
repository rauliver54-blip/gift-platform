import asyncio
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.config import settings
from app.security import require_admin
from app.routers.telegram_bot import router as telegram_bot_router
from app.routers.telegram_business import router as telegram_business_router


class AdminAuthenticationTests(unittest.TestCase):
    def test_admin_api_is_unavailable_when_token_is_not_configured(self):
        credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="any")

        with patch.object(settings, "admin_api_token", None):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(require_admin(credentials))

        self.assertEqual(raised.exception.status_code, 503)

    def test_missing_credentials_are_rejected(self):
        with patch.object(settings, "admin_api_token", "expected-secret"):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(require_admin(None))

        self.assertEqual(raised.exception.status_code, 401)
        self.assertEqual(raised.exception.headers["WWW-Authenticate"], "Bearer")

    def test_invalid_credentials_are_rejected(self):
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer", credentials="wrong-secret"
        )

        with patch.object(settings, "admin_api_token", "expected-secret"):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(require_admin(credentials))

        self.assertEqual(raised.exception.status_code, 401)

    def test_valid_credentials_are_accepted(self):
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer", credentials="expected-secret"
        )

        with patch.object(settings, "admin_api_token", "expected-secret"):
            result = asyncio.run(require_admin(credentials))

        self.assertIsNone(result)

    def test_business_routes_have_admin_dependency(self):
        self.assertTrue(telegram_business_router.dependencies)
        self.assertTrue(
            any(dependency.dependency is require_admin
                for dependency in telegram_business_router.dependencies)
        )

    def test_bot_user_listing_has_admin_dependency(self):
        users_route = next(
            route for route in telegram_bot_router.routes
            if getattr(route, "path", None) == "/api/telegram/bot/users"
        )
        self.assertTrue(
            any(dependency.call is require_admin
                for dependency in users_route.dependant.dependencies)
        )


if __name__ == "__main__":
    unittest.main()

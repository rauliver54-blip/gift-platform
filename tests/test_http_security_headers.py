import unittest

from fastapi.testclient import TestClient

from app.main import app


class HttpSecurityHeadersTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_browser_security_headers_are_present(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        self.assertEqual(
            response.headers["Permissions-Policy"],
            "camera=(), microphone=(), geolocation=()",
        )
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])

    def test_api_responses_are_not_cached(self):
        response = self.client.get("/api/system/status")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")


if __name__ == "__main__":
    unittest.main()

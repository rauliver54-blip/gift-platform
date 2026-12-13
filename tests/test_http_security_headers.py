import asyncio
import unittest

from app.main import app


async def asgi_get(path: str):
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    await app(scope, receive, send)
    start = next(message for message in messages if message["type"] == "http.response.start")
    return start["status"], {
        key.decode("latin-1"): value.decode("latin-1")
        for key, value in start.get("headers", [])
    }


class HttpSecurityHeadersTests(unittest.TestCase):
    def test_browser_security_headers_are_present(self):
        status, headers = asyncio.run(asgi_get("/health"))
        self.assertEqual(status, 200)
        self.assertEqual(headers["x-content-type-options"], "nosniff")
        self.assertEqual(headers["x-frame-options"], "DENY")
        self.assertEqual(headers["referrer-policy"], "no-referrer")
        self.assertEqual(
            headers["permissions-policy"],
            "camera=(), microphone=(), geolocation=()",
        )
        self.assertIn("frame-ancestors 'none'", headers["content-security-policy"])

    def test_api_responses_are_not_cached(self):
        status, headers = asyncio.run(asgi_get("/api/system/status"))
        self.assertEqual(status, 200)
        self.assertEqual(headers["cache-control"], "no-store")


if __name__ == "__main__":
    unittest.main()

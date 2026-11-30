import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from nightnotes import api
from nightnotes.app import SECURITY_HEADERS, make_server
from nightnotes.db import Database
from nightnotes.ratelimit import LoginRateLimiter


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class RateLimiterTests(unittest.TestCase):
    def test_allows_failures_below_the_limit(self):
        limiter = LoginRateLimiter(clock=FakeClock())
        for _ in range(4):
            limiter.record_failure("lavish")
        self.assertFalse(limiter.is_locked("lavish"))
        self.assertEqual(limiter.retry_after_seconds("lavish"), 0)

    def test_locks_after_five_failures_and_expires(self):
        clock = FakeClock()
        limiter = LoginRateLimiter(clock=clock)
        for _ in range(5):
            limiter.record_failure("lavish")
        self.assertTrue(limiter.is_locked("lavish"))
        self.assertGreater(limiter.retry_after_seconds("lavish"), 0)
        clock.advance(601)
        self.assertFalse(limiter.is_locked("lavish"))

    def test_success_clears_failures(self):
        limiter = LoginRateLimiter(clock=FakeClock())
        for _ in range(4):
            limiter.record_failure("lavish")
        limiter.record_success("lavish")
        for _ in range(4):
            limiter.record_failure("lavish")
        self.assertFalse(limiter.is_locked("lavish"))

    def test_keys_are_independent(self):
        limiter = LoginRateLimiter(clock=FakeClock())
        for _ in range(5):
            limiter.record_failure("alice")
        self.assertTrue(limiter.is_locked("alice"))
        self.assertFalse(limiter.is_locked("bob"))


class LoginRateLimitApiTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.clock = FakeClock()
        self.limiter = LoginRateLimiter(clock=self.clock)
        status, _ = api.register(
            self.db, {"username": "lavish", "password": "night-pass-1"}
        )
        self.assertEqual(status, 201)

    def tearDown(self):
        self.db.close()

    def test_five_bad_logins_then_429(self):
        for attempt in range(5):
            status, _ = api.login(
                self.db,
                {"username": "lavish", "password": "wrong-password"},
                self.limiter,
            )
            self.assertEqual(status, 401, f"attempt {attempt + 1} should be 401")
        status, payload = api.login(
            self.db, {"username": "lavish", "password": "wrong-password"}, self.limiter
        )
        self.assertEqual(status, 429)
        self.assertIn("Too many failed login attempts", payload["error"])

    def test_correct_password_is_refused_while_locked(self):
        for _ in range(5):
            api.login(
                self.db,
                {"username": "lavish", "password": "wrong-password"},
                self.limiter,
            )
        status, _ = api.login(
            self.db, {"username": "lavish", "password": "night-pass-1"}, self.limiter
        )
        self.assertEqual(status, 429)

    def test_lockout_expires_and_login_works_again(self):
        for _ in range(5):
            api.login(
                self.db,
                {"username": "lavish", "password": "wrong-password"},
                self.limiter,
            )
        self.clock.advance(601)
        status, payload = api.login(
            self.db, {"username": "lavish", "password": "night-pass-1"}, self.limiter
        )
        self.assertEqual(status, 200)
        self.assertIn("token", payload)

    def test_successful_login_resets_the_counter(self):
        for _ in range(4):
            api.login(
                self.db,
                {"username": "lavish", "password": "wrong-password"},
                self.limiter,
            )
        status, _ = api.login(
            self.db, {"username": "lavish", "password": "night-pass-1"}, self.limiter
        )
        self.assertEqual(status, 200)
        # Four more failures after the reset must not lock the account.
        for _ in range(4):
            api.login(
                self.db,
                {"username": "lavish", "password": "wrong-password"},
                self.limiter,
            )
        self.assertFalse(self.limiter.is_locked("lavish"))

    def test_no_limiter_means_no_rate_limit(self):
        for _ in range(7):
            status, _ = api.login(
                self.db, {"username": "lavish", "password": "wrong-password"}
            )
            self.assertEqual(status, 401)


class SecurityHeadersHttpTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.server = make_server(
            "127.0.0.1", 0, str(Path(self.tempdir.name) / "http.db")
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tempdir.cleanup()

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method=method
        )
        request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def test_every_response_carries_security_headers(self):
        for path in ("/", "/api/me"):
            _, headers, _ = self._request("GET", path)
            for name in SECURITY_HEADERS:
                self.assertIn(name, headers, f"{name} missing on {path}")
            self.assertEqual(headers["X-Frame-Options"], "DENY")
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

    def test_http_login_locks_out_after_five_bad_attempts(self):
        username = "http-lockout-user"
        status, _, _ = self._request(
            "POST", "/api/register", {"username": username, "password": "night-pass-1"}
        )
        self.assertEqual(status, 201)
        for _ in range(5):
            status, _, _ = self._request(
                "POST", "/api/login", {"username": username, "password": "wrong-password"}
            )
            self.assertEqual(status, 401)
        status, _, body = self._request(
            "POST", "/api/login", {"username": username, "password": "wrong-password"}
        )
        self.assertEqual(status, 429)
        self.assertIn(b"Too many failed login attempts", body)


if __name__ == "__main__":
    unittest.main()

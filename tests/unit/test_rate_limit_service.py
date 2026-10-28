# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for login rate limiting (PRD Section 15.2)."""
import unittest

from backend.app.services import rate_limit_service as svc


class TestRateLimitService(unittest.TestCase):
    def setUp(self):
        # Unique username per test avoids needing to reset module-global
        # state between tests.
        self.username = f"_test_ratelimit_{self._testMethodName}"

    def test_allows_attempts_under_the_limit(self):
        for _ in range(svc.MAX_LOGIN_ATTEMPTS - 1):
            self.assertIsNone(svc.check_rate_limit(self.username))
            svc.record_failed_attempt(self.username)

    def test_blocks_once_the_limit_is_reached(self):
        for _ in range(svc.MAX_LOGIN_ATTEMPTS):
            svc.record_failed_attempt(self.username)

        retry_after = svc.check_rate_limit(self.username)
        self.assertIsNotNone(retry_after)
        self.assertGreater(retry_after, 0)

    def test_old_attempts_outside_the_window_do_not_count(self):
        now = 1_000_000.0
        for i in range(svc.MAX_LOGIN_ATTEMPTS):
            svc.record_failed_attempt(self.username, now=now - svc.LOGIN_ATTEMPT_WINDOW_SECONDS - 1 - i)

        self.assertIsNone(svc.check_rate_limit(self.username, now=now))

    def test_reset_attempts_clears_the_block(self):
        for _ in range(svc.MAX_LOGIN_ATTEMPTS):
            svc.record_failed_attempt(self.username)
        self.assertIsNotNone(svc.check_rate_limit(self.username))

        svc.reset_attempts(self.username)

        self.assertIsNone(svc.check_rate_limit(self.username))

    def test_a_different_username_is_not_affected(self):
        for _ in range(svc.MAX_LOGIN_ATTEMPTS):
            svc.record_failed_attempt(self.username)

        self.assertIsNone(svc.check_rate_limit(self.username + "_other"))


if __name__ == "__main__":
    unittest.main()

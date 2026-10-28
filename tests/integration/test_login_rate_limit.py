# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Login rate limiting through the real HTTP endpoint (PRD Section 15.2)."""
import unittest

from fastapi.testclient import TestClient

from backend.app.db.database import SessionLocal
from backend.app.db.models import User, UserSession
from backend.app.main import app
from backend.app.services import rate_limit_service
from backend.app.services.auth_service import hash_password

USERNAME = "_test_login_rate_limit_user"
PASSWORD = "correct horse battery staple"


class TestLoginRateLimit(unittest.TestCase):
    def setUp(self):
        rate_limit_service.reset_attempts(USERNAME)
        self.db = SessionLocal()
        self.user = User(username=USERNAME, password_hash=hash_password(PASSWORD))
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

    def tearDown(self):
        self.db.query(UserSession).filter(UserSession.user_id == self.user.id).delete()
        self.db.query(User).filter(User.id == self.user.id).delete()
        self.db.commit()
        self.db.close()
        rate_limit_service.reset_attempts(USERNAME)

    def test_locks_out_after_max_attempts_then_a_correct_password_still_fails(self):
        with TestClient(app) as client:
            for _ in range(rate_limit_service.MAX_LOGIN_ATTEMPTS):
                resp = client.post("/api/auth/login", json={"username": USERNAME, "password": "wrong"})
                self.assertEqual(resp.status_code, 401)

            # Locked out now -- even the *correct* password must be
            # rejected without even being checked.
            locked_resp = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
            self.assertEqual(locked_resp.status_code, 429)
            self.assertIn("Retry-After", locked_resp.headers)

    def test_a_successful_login_resets_the_counter(self):
        with TestClient(app) as client:
            for _ in range(rate_limit_service.MAX_LOGIN_ATTEMPTS - 1):
                client.post("/api/auth/login", json={"username": USERNAME, "password": "wrong"})

            good_resp = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
            self.assertEqual(good_resp.status_code, 200, good_resp.text)

            # One more wrong attempt right after a successful login should
            # not immediately be blocked -- the counter was cleared.
            client.post("/api/auth/logout")
            next_resp = client.post("/api/auth/login", json={"username": USERNAME, "password": "wrong"})
            self.assertEqual(next_resp.status_code, 401)


if __name__ == "__main__":
    unittest.main()

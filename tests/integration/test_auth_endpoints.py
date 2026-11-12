# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FR-25 login flow, exercised through the real HTTP endpoints."""
import unittest

from fastapi.testclient import TestClient

from backend.app.db.database import SessionLocal
from backend.app.db.models import User, UserSession
from backend.app.main import app
from backend.app.services.auth_service import hash_password

USERNAME = "test_auth_endpoints_user"
PASSWORD = "correct horse battery staple"


class TestAuthEndpoints(unittest.TestCase):
    def setUp(self):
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

    def test_me_without_a_session_is_401(self):
        with TestClient(app) as client:
            resp = client.get("/api/auth/me")
        self.assertEqual(resp.status_code, 401)

    def test_login_with_wrong_password_is_401_and_sets_no_cookie(self):
        with TestClient(app) as client:
            resp = client.post("/api/auth/login", json={"username": USERNAME, "password": "wrong"})
        self.assertEqual(resp.status_code, 401)
        self.assertNotIn("session_token", resp.cookies)

    def test_login_then_me_then_logout(self):
        with TestClient(app) as client:
            login_resp = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
            self.assertEqual(login_resp.status_code, 200, login_resp.text)
            self.assertEqual(login_resp.json()["username"], USERNAME)
            self.assertIn("session_token", login_resp.cookies)

            me_resp = client.get("/api/auth/me")
            self.assertEqual(me_resp.status_code, 200)
            self.assertEqual(me_resp.json()["username"], USERNAME)

            logout_resp = client.post("/api/auth/logout")
            self.assertEqual(logout_resp.status_code, 200)

            me_after_logout = client.get("/api/auth/me")
            self.assertEqual(me_after_logout.status_code, 401)


if __name__ == "__main__":
    unittest.main()

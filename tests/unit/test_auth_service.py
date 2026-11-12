# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Unit tests for password hashing and session handling (FR-25)."""
import datetime
import unittest

from backend.app.db.database import SessionLocal
from backend.app.db.models import User, UserSession
from backend.app.services import auth_service


class TestPasswordHashing(unittest.TestCase):
    def test_hash_is_not_the_plaintext_password(self):
        password_hash = auth_service.hash_password("correct horse battery staple")
        self.assertNotEqual(password_hash, "correct horse battery staple")

    def test_verify_password_accepts_the_right_password(self):
        password_hash = auth_service.hash_password("correct horse battery staple")
        self.assertTrue(auth_service.verify_password("correct horse battery staple", password_hash))

    def test_verify_password_rejects_the_wrong_password(self):
        password_hash = auth_service.hash_password("correct horse battery staple")
        self.assertFalse(auth_service.verify_password("wrong password", password_hash))


class TestSessions(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.user = User(username="test_auth_service_user", password_hash=auth_service.hash_password("s3cret!!"))
        self.db.add(self.user)
        self.db.commit()
        self.db.refresh(self.user)

    def tearDown(self):
        self.db.query(UserSession).filter(UserSession.user_id == self.user.id).delete()
        self.db.query(User).filter(User.id == self.user.id).delete()
        self.db.commit()
        self.db.close()

    def test_authenticate_user_with_correct_credentials(self):
        result = auth_service.authenticate_user(self.db, "test_auth_service_user", "s3cret!!")
        self.assertIsNotNone(result)
        self.assertEqual(result.id, self.user.id)

    def test_authenticate_user_with_wrong_password(self):
        self.assertIsNone(auth_service.authenticate_user(self.db, "test_auth_service_user", "wrong"))

    def test_authenticate_user_with_unknown_username(self):
        self.assertIsNone(auth_service.authenticate_user(self.db, "does-not-exist", "anything"))

    def test_create_session_and_resolve_it_back_to_the_user(self):
        session = auth_service.create_session(self.db, self.user)
        resolved = auth_service.get_user_for_token(self.db, session.token)
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved.id, self.user.id)

    def test_expired_session_resolves_to_no_user_and_is_deleted(self):
        session = auth_service.create_session(self.db, self.user)
        session.expires_at = datetime.datetime.utcnow() - datetime.timedelta(hours=1)
        self.db.commit()

        resolved = auth_service.get_user_for_token(self.db, session.token)
        self.assertIsNone(resolved)

        still_there = self.db.query(UserSession).filter(UserSession.token == session.token).first()
        self.assertIsNone(still_there, "an expired session should be deleted once it's checked")

    def test_delete_session_invalidates_it(self):
        session = auth_service.create_session(self.db, self.user)
        auth_service.delete_session(self.db, session.token)
        self.assertIsNone(auth_service.get_user_for_token(self.db, session.token))

    def test_unknown_token_resolves_to_no_user(self):
        self.assertIsNone(auth_service.get_user_for_token(self.db, "not-a-real-token"))


if __name__ == "__main__":
    unittest.main()

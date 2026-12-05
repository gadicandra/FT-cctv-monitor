# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Shared helper for integration tests against protected endpoints.

Every endpoint except /api/auth/* and /api/health now requires a logged-in
session (M1.6 pilot-scope auth addendum) -- tests that exercise those
endpoints need a real account and a real login, not just a bare
TestClient.
"""
from fastapi.testclient import TestClient

from backend.app.db.database import SessionLocal
from backend.app.db.models import User, UserSession
from backend.app.services.auth_service import hash_password

TEST_USERNAME = "_test_integration_user"
TEST_PASSWORD = "test-password-not-real-123"


def create_test_user() -> int:
    """Creates the shared test account if it doesn't already exist.
    Returns its id."""
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == TEST_USERNAME).first()
        if existing:
            return existing.id
        user = User(username=TEST_USERNAME, password_hash=hash_password(TEST_PASSWORD), role="developer")
        db.add(user)
        db.commit()
        db.refresh(user)
        return user.id
    finally:
        db.close()


def delete_test_user(user_id: int) -> None:
    db = SessionLocal()
    try:
        db.query(UserSession).filter(UserSession.user_id == user_id).delete()
        db.query(User).filter(User.id == user_id).delete()
        db.commit()
    finally:
        db.close()


def login(client: TestClient) -> None:
    """Logs the given TestClient in as the shared test user -- the
    session cookie sticks to this client for subsequent requests."""
    resp = client.post("/api/auth/login", json={"username": TEST_USERNAME, "password": TEST_PASSWORD})
    resp.raise_for_status()

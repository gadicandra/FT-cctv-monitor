# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Password hashing and session management (FR-25).

Thin service, not vision-adjacent -- doesn't need the FR-23 boundary
treatment calibration_service.py/frame_capture_service.py need, but lives
under services/ anyway so backend/app/api/ stays a thin router layer.
"""
import datetime
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.orm import Session as DBSession

from backend.app.db.models import User, UserSession

SESSION_COOKIE_NAME = "session_token"
SESSION_DURATION_HOURS = 24

_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    return _hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False


def authenticate_user(db: DBSession, username: str, plain_password: str) -> User | None:
    user = db.query(User).filter(User.username == username).first()
    if user is None or not verify_password(plain_password, user.password_hash):
        return None
    return user


def create_session(db: DBSession, user: User) -> UserSession:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.datetime.utcnow() + datetime.timedelta(hours=SESSION_DURATION_HOURS)
    session = UserSession(token=token, user_id=user.id, expires_at=expires_at)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_user_for_token(db: DBSession, token: str) -> User | None:
    session = db.query(UserSession).filter(UserSession.token == token).first()
    if session is None:
        return None
    if session.expires_at < datetime.datetime.utcnow():
        db.delete(session)
        db.commit()
        return None
    return db.query(User).filter(User.id == session.user_id).first()


def delete_session(db: DBSession, token: str) -> None:
    db.query(UserSession).filter(UserSession.token == token).delete()
    db.commit()

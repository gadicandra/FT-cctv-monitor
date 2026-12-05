# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Shared FastAPI dependencies for backend/app/api/ routers."""
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.app.db.database import get_db
from backend.app.db.models import User
from backend.app.services import auth_service
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # the upload-only server must import auth without cv2/torch
    from backend.app.services.worker_manager import WorkerManager


def get_worker_manager(request: Request) -> "WorkerManager":
    return request.app.state.worker_manager


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """FR-25/FR-16: require a valid, unexpired session cookie.

    Not yet applied to every endpoint -- server-side authorization on every
    endpoint is FR-26 (M2). M1.5 only requires the snapshot endpoint to
    reject unauthenticated requests.
    """
    token = request.cookies.get(auth_service.SESSION_COOKIE_NAME)
    user = auth_service.get_user_for_token(db, token) if token else None
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user

def require_developer(user: User = Depends(get_current_user)) -> User:
    """Everything that changes the system: cameras, calibration, start/stop,
    DISKA, settings, deleting records. Viewers only read and download."""
    if user.role != "developer":
        raise HTTPException(status_code=403, detail="Developer role required")
    return user

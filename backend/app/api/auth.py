# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Admin login (FR-25). No signup endpoint -- accounts are created only by
scripts/create_admin.py, never over HTTP.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_current_user
from backend.app.db.database import get_db
from backend.app.db.models import User
from backend.app.schemas.auth import LoginRequest, UserResponse
from backend.app.services import auth_service, rate_limit_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=UserResponse)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    retry_after = rate_limit_service.check_rate_limit(body.username)
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed login attempts. Try again in {int(retry_after)}s.",
            headers={"Retry-After": str(int(retry_after))},
        )

    user = auth_service.authenticate_user(db, body.username, body.password)
    if user is None:
        rate_limit_service.record_failed_attempt(body.username)
        raise HTTPException(status_code=401, detail="Invalid username or password")

    rate_limit_service.reset_attempts(body.username)
    session = auth_service.create_session(db, user)
    response.set_cookie(
        key=auth_service.SESSION_COOKIE_NAME,
        value=session.token,
        httponly=True,
        samesite="lax",
        max_age=auth_service.SESSION_DURATION_HOURS * 3600,
    )
    return UserResponse(id=user.id, username=user.username, role=user.role)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(auth_service.SESSION_COOKIE_NAME)
    if token:
        auth_service.delete_session(db, token)
    response.delete_cookie(auth_service.SESSION_COOKIE_NAME)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return UserResponse(id=user.id, username=user.username, role=user.role)

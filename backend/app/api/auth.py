"""Admin login (FR-25). No signup endpoint -- accounts are created only by
scripts/create_admin.py, never over HTTP.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from backend.app.api.dependencies import get_current_user
from backend.app.db.database import get_db
from backend.app.db.models import User
from backend.app.schemas.auth import LoginRequest, UserResponse
from backend.app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=UserResponse)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = auth_service.authenticate_user(db, body.username, body.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    session = auth_service.create_session(db, user)
    response.set_cookie(
        key=auth_service.SESSION_COOKIE_NAME,
        value=session.token,
        httponly=True,
        samesite="lax",
        max_age=auth_service.SESSION_DURATION_HOURS * 3600,
    )
    return UserResponse(id=user.id, username=user.username)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(auth_service.SESSION_COOKIE_NAME)
    if token:
        auth_service.delete_session(db, token)
    response.delete_cookie(auth_service.SESSION_COOKIE_NAME)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return UserResponse(id=user.id, username=user.username)

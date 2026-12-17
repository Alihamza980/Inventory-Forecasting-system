from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user, get_optional_user
from app.core.exceptions import AppError
from app.core.security import create_access_token
from app.db.database import get_db
from app.models.user import User
from app.schemas.common import Message
from app.schemas.user import ChangePasswordRequest, LoginRequest, LoginResponse, UserOut
from app.services import audit_service as audit
from app.services import auth_service

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/login", response_model=LoginResponse)
def login(data: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else None
    try:
        user = auth_service.authenticate(db, data.email, data.password)
    except AppError as exc:
        audit.record(db, None, "login_failed", "auth", None, {"email": data.email, "reason": exc.detail},
                     ip=ip, actor_name=data.email)
        raise
    audit.record(db, user, "login", "auth", user.user_id, ip=ip)
    token = create_access_token(user.user_id, user.role)
    response.set_cookie(settings.COOKIE_NAME, token, httponly=True, samesite="lax",
                        secure=settings.COOKIE_SECURE,
                        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, path="/")
    return LoginResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/logout", response_model=Message)
def logout(response: Response, db: Session = Depends(get_db),
           user: User | None = Depends(get_optional_user)):
    if user:
        audit.record(db, user, "logout", "auth", user.user_id)
    response.delete_cookie(settings.COOKIE_NAME, path="/")
    return Message(message="Logged out")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", response_model=Message)
def change_password(data: ChangePasswordRequest, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    auth_service.change_password(db, user, data.current_password, data.new_password)
    audit.record(db, user, "password_change", "user", user.user_id)
    return Message(message="Password updated")

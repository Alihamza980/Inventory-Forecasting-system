"""FastAPI dependencies: current user and role-based access control."""
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.database import get_db
from app.models.user import User

_bearer = HTTPBearer(auto_error=False)


def _extract_user(request: Request, creds: HTTPAuthorizationCredentials | None,
                  db: Session) -> User | None:
    token = creds.credentials if creds else request.cookies.get(settings.COOKIE_NAME)
    if not token:
        return None
    try:
        payload = decode_access_token(token)
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    return user if user and user.is_active else None


def get_current_user(request: Request, db: Session = Depends(get_db),
                     creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> User:
    user = _extract_user(request, creds, db)
    if not user:
        raise UnauthorizedError("Not authenticated")
    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """Used by HTML page routes (redirect to /login instead of raising)."""
    return _extract_user(request, None, db)


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise ForbiddenError("You do not have permission to perform this action")
        return user
    return checker

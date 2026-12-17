"""Authentication with brute-force protection."""
from datetime import datetime, timedelta
from threading import Lock

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AppError, UnauthorizedError
from app.core.security import hash_password, verify_password
from app.models.user import User

_failed: dict[str, list[datetime]] = {}
_lock = Lock()
_DUMMY_HASH = hash_password("dummy-password-for-timing")


def reset_lockouts() -> None:
    with _lock:
        _failed.clear()


def authenticate(db: Session, email: str, password: str) -> User:
    key = email.lower()
    now = datetime.now()
    window = timedelta(minutes=settings.LOCKOUT_MINUTES)
    with _lock:
        attempts = [t for t in _failed.get(key, []) if now - t < window]
        _failed[key] = attempts
        if len(attempts) >= settings.MAX_LOGIN_ATTEMPTS:
            raise AppError(
                f"Too many failed attempts. Try again in {settings.LOCKOUT_MINUTES} minutes.", 429)

    user = db.scalar(select(User).where(User.email == key))
    # Always verify a hash so response time does not reveal whether the email exists
    ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active:
        with _lock:
            _failed.setdefault(key, []).append(now)
        raise UnauthorizedError("Invalid email or password")
    with _lock:
        _failed.pop(key, None)
    return user


def change_password(db: Session, user: User, current: str, new: str) -> None:
    if not verify_password(current, user.password_hash):
        raise UnauthorizedError("Current password is incorrect")
    if current == new:
        raise AppError("New password must be different from the current password")
    user.password_hash = hash_password(new)
    db.commit()

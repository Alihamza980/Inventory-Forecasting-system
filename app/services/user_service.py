from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import ROLE_ADMIN
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.core.security import hash_password
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate
from app.services import audit_service as audit


def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.user_id)))


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if not user:
        raise NotFoundError("User not found")
    return user


def _active_admin_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)
                     .where(User.role == ROLE_ADMIN, User.is_active.is_(True))) or 0


def create_user(db: Session, data: UserCreate, actor: User | None = None) -> User:
    if db.scalar(select(User).where(User.email == data.email)):
        raise ConflictError("A user with this email already exists")
    user = User(full_name=data.full_name, email=data.email,
                password_hash=hash_password(data.password), role=data.role, is_active=True)
    db.add(user)
    db.flush()
    audit.add(db, actor, "create", "user", user.user_id, {"email": user.email, "role": user.role})
    db.commit()
    db.refresh(user)
    return user


def update_user(db: Session, current: User, user_id: int, data: UserUpdate) -> User:
    user = get_user(db, user_id)
    old_email = user.email
    if data.email and data.email != user.email:
        if db.scalar(select(User).where(User.email == data.email)):
            raise ConflictError("A user with this email already exists")
        user.email = data.email

    demoting = data.role is not None and data.role != ROLE_ADMIN and user.role == ROLE_ADMIN
    deactivating = data.is_active is False and user.is_active
    if user.user_id == current.user_id and (deactivating or demoting):
        raise BadRequestError("You cannot deactivate or demote your own account")
    if user.role == ROLE_ADMIN and user.is_active and (demoting or deactivating):
        if _active_admin_count(db) <= 1:
            raise BadRequestError("At least one active administrator is required")

    changes = audit.diff(user, {k: v for k, v in {
        "full_name": data.full_name, "role": data.role, "is_active": data.is_active}.items()
        if v is not None})
    if data.email and data.email != old_email:
        changes["email"] = [old_email, data.email]
    if data.password:
        changes["password"] = "changed"
    if changes:
        audit.add(db, current, "update", "user", user.user_id, changes)
    if data.full_name is not None:
        user.full_name = data.full_name
    if data.role is not None:
        user.role = data.role
    if data.is_active is not None:
        user.is_active = data.is_active
    if data.password:
        user.password_hash = hash_password(data.password)
    db.commit()
    db.refresh(user)
    return user

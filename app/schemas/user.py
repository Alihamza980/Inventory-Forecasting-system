from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.schemas.common import ORMBase, StrictBase, validate_password_strength

RoleName = Literal["admin", "inventory_manager", "sales_employee"]


class LoginRequest(StrictBase):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class ChangePasswordRequest(StrictBase):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _strong(cls, v: str) -> str:
        return validate_password_strength(v)


class UserCreate(StrictBase):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str
    role: RoleName = "sales_employee"

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()

    @field_validator("password")
    @classmethod
    def _strong(cls, v: str) -> str:
        return validate_password_strength(v)


class UserUpdate(StrictBase):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    email: EmailStr | None = None
    password: str | None = None
    role: RoleName | None = None
    is_active: bool | None = None

    @field_validator("email")
    @classmethod
    def _lower(cls, v):
        return v.lower() if v else v

    @field_validator("password")
    @classmethod
    def _strong(cls, v):
        return validate_password_strength(v) if v else None


class UserOut(ORMBase):
    user_id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime | None = None


class LoginResponse(ORMBase):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

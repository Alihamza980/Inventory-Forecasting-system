from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import ORMBase, StrictBase


class CustomerIn(StrictBase):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=150)
    address: str | None = Field(default=None, max_length=255)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v in (None, ""):
            return None
        if not all(c.isdigit() or c in "+-() " for c in v) or sum(c.isdigit() for c in v) < 7:
            raise ValueError("Enter a valid phone number (at least 7 digits)")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        if v in (None, ""):
            return None
        if "@" not in v or "." not in v.split("@")[-1] or " " in v:
            raise ValueError("Invalid email address")
        return v.lower()

    @field_validator("address")
    @classmethod
    def _addr(cls, v):
        return v or None


class CustomerOut(ORMBase):
    customer_id: int
    full_name: str
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    created_at: datetime | None = None
    orders: int = 0
    total_spent: float = 0.0

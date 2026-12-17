from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import ORMBase, StrictBase


class CategoryIn(StrictBase):
    category_name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=255)


class CategoryOut(ORMBase):
    category_id: int
    category_name: str
    description: str | None = None
    product_count: int = 0


class SupplierIn(StrictBase):
    supplier_name: str = Field(min_length=2, max_length=150)
    email: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = Field(default=None, max_length=255)
    lead_time_days: int = Field(default=7, ge=0, le=365)

    @field_validator("email")
    @classmethod
    def _email_ok(cls, v):
        if v in (None, ""):
            return None
        if "@" not in v or "." not in v.split("@")[-1] or " " in v:
            raise ValueError("Invalid email address")
        return v.lower()

    @field_validator("phone")
    @classmethod
    def _phone_ok(cls, v):
        if v in (None, ""):
            return None
        if not all(c.isdigit() or c in "+-() " for c in v):
            raise ValueError("Phone may contain only digits, spaces, + - ( )")
        return v


class SupplierOut(ORMBase):
    supplier_id: int
    supplier_name: str
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    lead_time_days: int
    created_at: datetime | None = None


class ProductBase(StrictBase):
    product_name: str = Field(min_length=2, max_length=150)
    sku: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9._\-]+$")
    category_id: int | None = None
    supplier_id: int | None = None
    purchase_price: float = Field(ge=0, le=10_000_000)
    selling_price: float = Field(ge=0, le=10_000_000)
    minimum_stock: int = Field(default=10, ge=0, le=1_000_000)

    @field_validator("sku")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()


class ProductCreate(ProductBase):
    current_stock: int = Field(default=0, ge=0, le=10_000_000)  # opening stock


class ProductUpdate(ProductBase):
    """Stock cannot be edited here; use inventory adjustments."""


class ProductOut(ORMBase):
    product_id: int
    product_name: str
    sku: str
    category_id: int | None = None
    category_name: str | None = None
    supplier_id: int | None = None
    supplier_name: str | None = None
    purchase_price: float
    selling_price: float
    current_stock: int
    minimum_stock: int
    stock_status: str
    image_url: str | None = None
    is_active: bool
    created_at: datetime | None = None

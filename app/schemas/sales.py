from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import ORMBase, StrictBase


class SaleItemIn(StrictBase):
    product_id: int
    quantity: int = Field(gt=0, le=100_000)
    discount: float = Field(default=0, ge=0, le=100)  # percent


class SaleCreate(StrictBase):
    customer_id: int | None = None
    items: list[SaleItemIn] = Field(min_length=1, max_length=100)

    @field_validator("items")
    @classmethod
    def _unique(cls, v):
        ids = [i.product_id for i in v]
        if len(ids) != len(set(ids)):
            raise ValueError("Each product may appear only once per sale")
        return v


class SaleItemOut(ORMBase):
    sale_item_id: int
    product_id: int
    product_name: str
    sku: str
    quantity: int
    unit_price: float
    discount: float
    subtotal: float


class SaleOut(ORMBase):
    sale_id: int
    user_id: int
    employee_name: str
    customer_id: int | None = None
    customer_name: str | None = None
    sale_date: datetime
    total_amount: float
    item_count: int
    items: list[SaleItemOut] = []

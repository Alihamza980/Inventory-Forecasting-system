from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import ORMBase, StrictBase


class ReturnItemIn(StrictBase):
    sale_item_id: int
    quantity: int = Field(gt=0, le=100_000)
    restock: bool = True          # False = damaged / not resalable


class ReturnCreate(StrictBase):
    sale_id: int
    reason: str = Field(min_length=3, max_length=255)
    items: list[ReturnItemIn] = Field(min_length=1, max_length=100)

    @field_validator("items")
    @classmethod
    def _unique(cls, v):
        ids = [i.sale_item_id for i in v]
        if len(ids) != len(set(ids)):
            raise ValueError("Each sale line may appear only once")
        return v


class ReturnItemOut(ORMBase):
    sale_item_id: int
    product_id: int
    product_name: str
    sku: str
    quantity: int
    refund_amount: float
    restocked: bool


class ReturnOut(ORMBase):
    return_id: int
    sale_id: int
    return_date: datetime
    employee_name: str
    customer_name: str | None = None
    reason: str
    total_refund: float
    items: list[ReturnItemOut] = []

from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import ORMBase, StrictBase


class PurchaseItemIn(StrictBase):
    product_id: int
    quantity: int = Field(gt=0, le=1_000_000)
    unit_cost: float = Field(ge=0, le=10_000_000)


class PurchaseCreate(StrictBase):
    supplier_id: int
    items: list[PurchaseItemIn] = Field(min_length=1, max_length=100)
    receive_now: bool = False

    @field_validator("items")
    @classmethod
    def _unique(cls, v):
        ids = [i.product_id for i in v]
        if len(ids) != len(set(ids)):
            raise ValueError("Each product may appear only once per purchase")
        return v


class PurchaseItemOut(ORMBase):
    product_id: int
    product_name: str
    sku: str
    quantity: int
    unit_cost: float


class PurchaseOut(ORMBase):
    purchase_id: int
    supplier_id: int
    supplier_name: str
    purchase_date: datetime
    total_amount: float
    status: str
    items: list[PurchaseItemOut] = []

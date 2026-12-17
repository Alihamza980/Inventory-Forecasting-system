from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import ORMBase, StrictBase


class StockAdjustment(StrictBase):
    product_id: int
    quantity_change: int = Field(ge=-1_000_000, le=1_000_000)
    reason: str = Field(min_length=3, max_length=200)

    @field_validator("quantity_change")
    @classmethod
    def _nonzero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("Quantity change cannot be zero")
        return v


class InventoryTransactionOut(ORMBase):
    transaction_id: int
    product_id: int
    product_name: str
    sku: str
    transaction_type: str
    quantity: int
    transaction_date: datetime
    reference_id: int | None = None
    notes: str | None = None

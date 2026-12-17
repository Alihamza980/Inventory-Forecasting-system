"""Customer returns / refunds."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer,
                        Numeric, String)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base
from app.models.catalog import Product
from app.models.transactions import Sale, SaleItem
from app.models.user import User


class SaleReturn(Base):
    __tablename__ = "sale_returns"
    __table_args__ = (Index("idx_returns_date", "return_date"),)

    return_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.sale_id", ondelete="RESTRICT"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="RESTRICT"))
    return_date: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
    total_refund: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)

    sale: Mapped[Sale] = relationship()
    user: Mapped[User] = relationship()
    items: Mapped[list["SaleReturnItem"]] = relationship(
        back_populates="sale_return", cascade="all, delete-orphan")

    @property
    def employee_name(self) -> str:
        return self.user.full_name if self.user else ""

    @property
    def customer_name(self) -> str | None:
        return self.sale.customer_name if self.sale else None


class SaleReturnItem(Base):
    __tablename__ = "sale_return_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="chk_ri_qty"),)

    return_item_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    return_id: Mapped[int] = mapped_column(
        ForeignKey("sale_returns.return_id", ondelete="CASCADE"), index=True)
    sale_item_id: Mapped[int] = mapped_column(
        ForeignKey("sale_items.sale_item_id", ondelete="RESTRICT"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.product_id", ondelete="RESTRICT"))
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    refund_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    restocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    sale_return: Mapped[SaleReturn] = relationship(back_populates="items")
    sale_item: Mapped[SaleItem] = relationship()
    product: Mapped[Product] = relationship()

    @property
    def product_name(self) -> str:
        return self.product.product_name if self.product else ""

    @property
    def sku(self) -> str:
        return self.product.sku if self.product else ""

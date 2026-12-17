"""Sales, purchases and inventory transactions."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer,
                        Numeric, String)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import PURCHASE_STATUSES, TX_TYPES
from app.db.database import Base
from app.models.catalog import Product, Supplier
from app.models.customer import Customer
from app.models.user import User


class Sale(Base):
    __tablename__ = "sales"
    __table_args__ = (Index("idx_sales_date", "sale_date"),)

    sale_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="RESTRICT"))
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.customer_id", ondelete="SET NULL"), index=True)
    sale_date: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)

    user: Mapped[User] = relationship()
    customer: Mapped[Customer | None] = relationship()
    items: Mapped[list["SaleItem"]] = relationship(
        back_populates="sale", cascade="all, delete-orphan"
    )

    @property
    def employee_name(self) -> str:
        return self.user.full_name if self.user else ""

    @property
    def customer_name(self) -> str | None:
        return self.customer.full_name if self.customer else None

    @property
    def item_count(self) -> int:
        return len(self.items)


class SaleItem(Base):
    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="chk_si_qty"),
        CheckConstraint("discount >= 0 AND discount <= 100", name="chk_si_disc"),
        Index("idx_si_product", "product_id"),
    )

    sale_item_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.sale_id", ondelete="CASCADE"))
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.product_id", ondelete="RESTRICT")
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)  # cost at time of sale

    sale: Mapped[Sale] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()

    @property
    def product_name(self) -> str:
        return self.product.product_name if self.product else ""

    @property
    def sku(self) -> str:
        return self.product.sku if self.product else ""


class Purchase(Base):
    __tablename__ = "purchases"
    __table_args__ = (Index("idx_pur_date", "purchase_date"), Index("idx_pur_status", "status"))

    purchase_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.supplier_id", ondelete="RESTRICT")
    )
    purchase_date: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    status: Mapped[str] = mapped_column(
        Enum(*PURCHASE_STATUSES, name="purchase_status"), nullable=False, default="pending"
    )

    supplier: Mapped[Supplier] = relationship()
    items: Mapped[list["PurchaseItem"]] = relationship(
        back_populates="purchase", cascade="all, delete-orphan"
    )

    @property
    def supplier_name(self) -> str:
        return self.supplier.supplier_name if self.supplier else ""


class PurchaseItem(Base):
    __tablename__ = "purchase_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="chk_pi_qty"),
        CheckConstraint("unit_cost >= 0", name="chk_pi_cost"),
        Index("idx_pi_product", "product_id"),
    )

    purchase_item_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    purchase_id: Mapped[int] = mapped_column(
        ForeignKey("purchases.purchase_id", ondelete="CASCADE")
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.product_id", ondelete="RESTRICT")
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    purchase: Mapped[Purchase] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()

    @property
    def product_name(self) -> str:
        return self.product.product_name if self.product else ""

    @property
    def sku(self) -> str:
        return self.product.sku if self.product else ""


class InventoryTransaction(Base):
    """Signed stock movement: positive = stock in, negative = stock out."""

    __tablename__ = "inventory_transactions"
    __table_args__ = (Index("idx_it_product_date", "product_id", "transaction_date"),)

    transaction_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.product_id", ondelete="CASCADE")
    )
    transaction_type: Mapped[str] = mapped_column(
        Enum(*TX_TYPES, name="tx_type"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    transaction_date: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.now
    )
    reference_id: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(String(255))

    product: Mapped[Product] = relationship()

    @property
    def product_name(self) -> str:
        return self.product.product_name if self.product else ""

    @property
    def sku(self) -> str:
        return self.product.sku if self.product else ""

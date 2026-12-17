"""Forecast results and ML model evaluation history."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Forecast(Base):
    __tablename__ = "forecasts"
    __table_args__ = (Index("idx_fc_product_date", "product_id", "forecast_date"),)

    forecast_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.product_id", ondelete="CASCADE")
    )
    forecast_date: Mapped[date] = mapped_column(Date, nullable=False)
    predicted_quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    model_name: Mapped[str] = mapped_column(String(50), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )


class MLModelRun(Base):
    __tablename__ = "ml_model_runs"

    run_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_name: Mapped[str] = mapped_column(String(50), nullable=False)
    mae: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    rmse: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    mape: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    train_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    test_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    artifact_path: Mapped[str | None] = mapped_column(String(255))
    trained_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

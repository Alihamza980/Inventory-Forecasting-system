"""Stock movements, alerts and slow-moving detection."""
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.catalog import Product
from app.models.transactions import InventoryTransaction, Sale, SaleItem
from app.models.user import User
from app.services import audit_service as audit


def record_transaction(db: Session, product_id: int, tx_type: str, quantity: int,
                       reference_id: int | None = None, notes: str | None = None) -> None:
    db.add(InventoryTransaction(product_id=product_id, transaction_type=tx_type,
                                quantity=quantity, reference_id=reference_id, notes=notes,
                                transaction_date=datetime.now()))


def lock_products(db: Session, product_ids: list[int]) -> dict[int, Product]:
    """Load products in a stable order with row locks (prevents overselling races)."""
    rows = db.scalars(select(Product).where(Product.product_id.in_(product_ids))
                      .order_by(Product.product_id).with_for_update()).all()
    return {p.product_id: p for p in rows}


def change_stock(db: Session, product: Product, delta: int, tx_type: str,
                 reference_id: int | None = None, notes: str | None = None) -> None:
    new_stock = product.current_stock + delta
    if new_stock < 0:
        raise ConflictError(
            f"Insufficient stock for '{product.product_name}' "
            f"(available {product.current_stock}, requested {abs(delta)})")
    product.current_stock = new_stock
    record_transaction(db, product.product_id, tx_type, delta, reference_id, notes)


def adjust_stock(db: Session, product_id: int, quantity_change: int, reason: str,
                 actor: User | None = None) -> Product:
    products = lock_products(db, [product_id])
    product = products.get(product_id)
    if not product or not product.is_active:
        db.rollback()
        raise NotFoundError("Product not found")
    try:
        before = product.current_stock
        change_stock(db, product, quantity_change, "adjustment", None, reason)
        audit.add(db, actor, "adjust_stock", "product", product_id,
                  {"sku": product.sku, "stock": [before, product.current_stock], "reason": reason})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return product


def list_transactions(db: Session, product_id: int | None, tx_type: str | None,
                      page: int, page_size: int):
    conds = []
    if product_id:
        conds.append(InventoryTransaction.product_id == product_id)
    if tx_type:
        conds.append(InventoryTransaction.transaction_type == tx_type)
    total = db.scalar(select(func.count()).select_from(InventoryTransaction).where(*conds)) or 0
    items = db.scalars(
        select(InventoryTransaction).options(joinedload(InventoryTransaction.product))
        .where(*conds).order_by(InventoryTransaction.transaction_id.desc())
        .offset((page - 1) * page_size).limit(page_size)).all()
    return items, total


def stock_alerts(db: Session) -> dict:
    base = select(Product).options(joinedload(Product.category), joinedload(Product.supplier)) \
        .where(Product.is_active.is_(True))
    out = db.scalars(base.where(Product.current_stock <= 0).order_by(Product.product_name)).all()
    low = db.scalars(base.where(Product.current_stock > 0,
                                Product.current_stock <= Product.minimum_stock)
                     .order_by(Product.current_stock)).all()
    return {"out_of_stock": out, "low_stock": low}


def slow_moving(db: Session, days: int = 30, cover_days: int = 90) -> list[dict]:
    """Products that have stock but sell little.

    Slow-moving = stock > 0 AND (no sales in the period OR days-of-cover > cover_days).
    """
    since = datetime.now() - timedelta(days=days)
    sold = dict(db.execute(
        select(SaleItem.product_id, func.sum(SaleItem.quantity))
        .join(Sale, Sale.sale_id == SaleItem.sale_id)
        .where(Sale.sale_date >= since).group_by(SaleItem.product_id)).all())
    products = db.scalars(select(Product).options(joinedload(Product.category))
                          .where(Product.is_active.is_(True), Product.current_stock > 0)).all()
    result = []
    for p in products:
        units = int(sold.get(p.product_id, 0) or 0)
        daily = units / days
        cover = (p.current_stock / daily) if daily > 0 else None
        if units == 0 or (cover is not None and cover > cover_days):
            result.append({
                "product_id": p.product_id, "product_name": p.product_name, "sku": p.sku,
                "category_name": p.category_name, "current_stock": p.current_stock,
                "units_sold": units, "period_days": days,
                "days_of_cover": round(cover, 0) if cover is not None else None,
                "stock_value": float(p.current_stock * p.purchase_price),
            })
    result.sort(key=lambda r: (-(r["days_of_cover"] or 10**9), -r["stock_value"]))
    return result

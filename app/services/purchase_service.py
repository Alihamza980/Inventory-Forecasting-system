from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.catalog import Supplier
from app.models.transactions import Purchase, PurchaseItem
from app.models.user import User
from app.schemas.purchases import PurchaseCreate
from app.services import audit_service as audit
from app.services.inventory_service import change_stock, lock_products

TWO = Decimal("0.01")


def _query():
    return select(Purchase).options(selectinload(Purchase.items).joinedload(PurchaseItem.product),
                                    selectinload(Purchase.supplier))


def get_purchase(db: Session, purchase_id: int) -> Purchase:
    p = db.scalar(_query().where(Purchase.purchase_id == purchase_id))
    if not p:
        raise NotFoundError("Purchase not found")
    return p


def list_purchases(db: Session, status: str | None, page: int, page_size: int):
    conds = [Purchase.status == status] if status else []
    total = db.scalar(select(func.count()).select_from(Purchase).where(*conds)) or 0
    items = db.scalars(_query().where(*conds).order_by(Purchase.purchase_id.desc())
                       .offset((page - 1) * page_size).limit(page_size)).all()
    return items, total


def _apply_receipt(db: Session, purchase: Purchase) -> None:
    products = lock_products(db, [i.product_id for i in purchase.items])
    for item in purchase.items:
        product = products[item.product_id]
        change_stock(db, product, item.quantity, "purchase", purchase.purchase_id, "Purchase received")
        product.purchase_price = item.unit_cost       # keep latest cost price
    purchase.status = "received"


def create_purchase(db: Session, data: PurchaseCreate, actor: User | None = None) -> Purchase:
    if not db.get(Supplier, data.supplier_id):
        raise NotFoundError("Supplier not found")
    products = lock_products(db, [i.product_id for i in data.items])
    try:
        purchase = Purchase(supplier_id=data.supplier_id, purchase_date=datetime.now(),
                            status="pending", total_amount=Decimal("0"))
        total = Decimal("0")
        for line in data.items:
            prod = products.get(line.product_id)
            if not prod or not prod.is_active:
                raise NotFoundError(f"Product #{line.product_id} not found")
            cost = Decimal(str(line.unit_cost)).quantize(TWO)
            purchase.items.append(PurchaseItem(product_id=prod.product_id,
                                               quantity=line.quantity, unit_cost=cost))
            total += cost * line.quantity
        purchase.total_amount = total.quantize(TWO, rounding=ROUND_HALF_UP)
        db.add(purchase)
        db.flush()
        if data.receive_now:
            _apply_receipt(db, purchase)
        audit.add(db, actor, "purchase_create", "purchase", purchase.purchase_id,
                  {"supplier_id": data.supplier_id, "total": float(purchase.total_amount),
                   "lines": len(data.items), "received": data.receive_now})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_purchase(db, purchase.purchase_id)


def receive_purchase(db: Session, purchase_id: int, actor: User | None = None) -> Purchase:
    purchase = get_purchase(db, purchase_id)
    if purchase.status != "pending":
        raise ConflictError(f"Only pending purchases can be received (status: {purchase.status})")
    try:
        _apply_receipt(db, purchase)
        audit.add(db, actor, "purchase_receive", "purchase", purchase_id,
                  {"total": float(purchase.total_amount)})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_purchase(db, purchase_id)


def cancel_purchase(db: Session, purchase_id: int, actor: User | None = None) -> Purchase:
    purchase = get_purchase(db, purchase_id)
    if purchase.status != "pending":
        raise ConflictError(f"Only pending purchases can be cancelled (status: {purchase.status})")
    purchase.status = "cancelled"
    audit.add(db, actor, "purchase_cancel", "purchase", purchase_id)
    db.commit()
    return get_purchase(db, purchase_id)

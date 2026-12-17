"""Customers and their purchase history."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.catalog import Product
from app.models.customer import Customer
from app.models.transactions import Sale, SaleItem
from app.models.user import User
from app.schemas.customer import CustomerIn
from app.services import audit_service as audit


def _stats(db: Session, ids: list[int]) -> dict[int, tuple[int, float]]:
    if not ids:
        return {}
    rows = db.execute(select(Sale.customer_id, func.count(), func.sum(Sale.total_amount))
                      .where(Sale.customer_id.in_(ids)).group_by(Sale.customer_id)).all()
    return {cid: (n, float(total or 0)) for cid, n, total in rows}


def _to_dict(c: Customer, stats: dict) -> dict:
    orders, spent = stats.get(c.customer_id, (0, 0.0))
    return {"customer_id": c.customer_id, "full_name": c.full_name, "phone": c.phone,
            "email": c.email, "address": c.address, "created_at": c.created_at,
            "orders": orders, "total_spent": spent}


def list_customers(db: Session, q: str | None, page: int, page_size: int):
    conds = []
    if q:
        n = q.lower()
        conds.append(func.lower(Customer.full_name).contains(n, autoescape=True)
                     | func.lower(func.coalesce(Customer.phone, "")).contains(n, autoescape=True)
                     | func.lower(func.coalesce(Customer.email, "")).contains(n, autoescape=True))
    total = db.scalar(select(func.count()).select_from(Customer).where(*conds)) or 0
    rows = db.scalars(select(Customer).where(*conds).order_by(Customer.full_name)
                      .offset((page - 1) * page_size).limit(page_size)).all()
    stats = _stats(db, [c.customer_id for c in rows])
    return [_to_dict(c, stats) for c in rows], total


def get_customer(db: Session, customer_id: int) -> Customer:
    c = db.get(Customer, customer_id)
    if not c:
        raise NotFoundError("Customer not found")
    return c


def _check_phone(db: Session, phone: str | None, exclude_id: int | None = None) -> None:
    if not phone:
        return
    q = select(Customer).where(Customer.phone == phone)
    if exclude_id:
        q = q.where(Customer.customer_id != exclude_id)
    if db.scalar(q):
        raise ConflictError("A customer with this phone number already exists")


def create_customer(db: Session, data: CustomerIn, actor: User) -> dict:
    _check_phone(db, data.phone)
    c = Customer(**data.model_dump())
    db.add(c)
    db.flush()
    audit.add(db, actor, "create", "customer", c.customer_id, {"name": c.full_name})
    db.commit()
    return _to_dict(c, {})


def update_customer(db: Session, customer_id: int, data: CustomerIn, actor: User) -> dict:
    c = get_customer(db, customer_id)
    _check_phone(db, data.phone, customer_id)
    changes = audit.diff(c, data.model_dump())
    for k, v in data.model_dump().items():
        setattr(c, k, v)
    if changes:
        audit.add(db, actor, "update", "customer", customer_id, changes)
    db.commit()
    return _to_dict(c, _stats(db, [customer_id]))


def delete_customer(db: Session, customer_id: int, actor: User) -> None:
    c = get_customer(db, customer_id)
    audit.add(db, actor, "delete", "customer", customer_id, {"name": c.full_name})
    db.delete(c)          # past sales keep existing, their customer becomes "walk-in"
    db.commit()


def customer_detail(db: Session, customer_id: int) -> dict:
    c = get_customer(db, customer_id)
    base = _to_dict(c, _stats(db, [customer_id]))
    last = db.scalar(select(func.max(Sale.sale_date)).where(Sale.customer_id == customer_id))
    first = db.scalar(select(func.min(Sale.sale_date)).where(Sale.customer_id == customer_id))
    recent = db.scalars(select(Sale).where(Sale.customer_id == customer_id)
                        .order_by(Sale.sale_id.desc()).limit(10)).all()
    top = db.execute(
        select(Product.product_name, func.sum(SaleItem.quantity), func.sum(SaleItem.subtotal))
        .join(SaleItem, SaleItem.product_id == Product.product_id)
        .join(Sale, Sale.sale_id == SaleItem.sale_id)
        .where(Sale.customer_id == customer_id)
        .group_by(Product.product_id, Product.product_name)
        .order_by(func.sum(SaleItem.subtotal).desc()).limit(5)).all()
    base.update({
        "average_order": round(base["total_spent"] / base["orders"], 2) if base["orders"] else 0.0,
        "first_purchase": first.isoformat(timespec="seconds") if first else None,
        "last_purchase": last.isoformat(timespec="seconds") if last else None,
        "recent_sales": [{"sale_id": s.sale_id, "date": s.sale_date.isoformat(timespec="seconds"),
                          "total": float(s.total_amount)} for s in recent],
        "top_products": [{"name": n, "units": int(q), "spent": float(v)} for n, q, v in top]})
    return base

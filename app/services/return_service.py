"""Customer returns and refunds."""
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import settings
from app.core.constants import ROLE_SALES
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.returns import SaleReturn, SaleReturnItem
from app.models.transactions import Sale
from app.models.user import User
from app.schemas.returns import ReturnCreate
from app.services import audit_service as audit
from app.services.inventory_service import change_stock, lock_products
from app.services.sales_service import get_sale

TWO = Decimal("0.01")


def _returned_maps(db: Session, sale_item_ids: list[int]):
    rows = db.execute(select(SaleReturnItem.sale_item_id, func.sum(SaleReturnItem.quantity),
                             func.sum(SaleReturnItem.refund_amount))
                      .where(SaleReturnItem.sale_item_id.in_(sale_item_ids))
                      .group_by(SaleReturnItem.sale_item_id)).all()
    return ({i: int(q) for i, q, _ in rows}, {i: Decimal(str(a)) for i, _, a in rows})


def _window_info(user: User, sale: Sale) -> tuple[bool, int | None]:
    days_since = (datetime.now() - sale.sale_date).days
    left = settings.RETURN_WINDOW_DAYS - days_since
    if user.role == ROLE_SALES and left < 0:
        return False, left
    return True, left


def eligible_items(db: Session, user: User, sale_id: int) -> dict:
    sale = get_sale(db, user, sale_id)
    qty_map, _ = _returned_maps(db, [i.sale_item_id for i in sale.items])
    ok, left = _window_info(user, sale)
    items = [{"sale_item_id": i.sale_item_id, "product_id": i.product_id,
              "product_name": i.product_name, "sku": i.sku, "sold": i.quantity,
              "returned": qty_map.get(i.sale_item_id, 0),
              "returnable": i.quantity - qty_map.get(i.sale_item_id, 0),
              "unit_net": round(float(i.subtotal) / i.quantity, 2)} for i in sale.items]
    return {"sale_id": sale.sale_id, "sale_date": sale.sale_date, "customer_name": sale.customer_name,
            "total_amount": float(sale.total_amount), "employee_name": sale.employee_name,
            "window_ok": ok, "window_days": settings.RETURN_WINDOW_DAYS, "days_left": left,
            "items": items}


def create_return(db: Session, user: User, data: ReturnCreate) -> SaleReturn:
    sale = get_sale(db, user, data.sale_id)
    ok, _ = _window_info(user, sale)
    if not ok:
        raise BadRequestError(f"Return window of {settings.RETURN_WINDOW_DAYS} days has passed. "
                              "Ask a manager or admin to process this return.")
    by_id = {i.sale_item_id: i for i in sale.items}
    for line in data.items:
        if line.sale_item_id not in by_id:
            raise BadRequestError(f"Line #{line.sale_item_id} does not belong to sale #{sale.sale_id}")

    try:
        products = lock_products(db, [by_id[l.sale_item_id].product_id for l in data.items])
        qty_map, amt_map = _returned_maps(db, list(by_id))
        ret = SaleReturn(sale_id=sale.sale_id, user_id=user.user_id, return_date=datetime.now(),
                         reason=data.reason, total_refund=Decimal("0"))
        db.add(ret)
        db.flush()
        total = Decimal("0")
        for line in data.items:
            item = by_id[line.sale_item_id]
            already = qty_map.get(item.sale_item_id, 0)
            if line.quantity > item.quantity - already:
                raise BadRequestError(
                    f"Cannot return {line.quantity} x {item.product_name}: only "
                    f"{item.quantity - already} left to return")
            refunded_so_far = amt_map.get(item.sale_item_id, Decimal("0"))
            if line.quantity == item.quantity - already:       # last piece: avoid cent drift
                refund = Decimal(item.subtotal) - refunded_so_far
            else:
                refund = (Decimal(item.subtotal) * line.quantity / item.quantity).quantize(
                    TWO, rounding=ROUND_HALF_UP)
            ret.items.append(SaleReturnItem(sale_item_id=item.sale_item_id,
                                            product_id=item.product_id, quantity=line.quantity,
                                            refund_amount=refund, restocked=line.restock))
            if line.restock:
                change_stock(db, products[item.product_id], line.quantity, "return",
                             ret.return_id, f"Return of sale #{sale.sale_id}")
            total += refund
        ret.total_refund = total.quantize(TWO)
        audit.add(db, user, "return", "sale", sale.sale_id,
                  {"return_id": ret.return_id, "refund": float(ret.total_refund),
                   "reason": data.reason, "lines": len(data.items)})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_return(db, user, ret.return_id)


def _query():
    return select(SaleReturn).options(
        selectinload(SaleReturn.items).joinedload(SaleReturnItem.product),
        joinedload(SaleReturn.user), joinedload(SaleReturn.sale).joinedload(Sale.customer))


def get_return(db: Session, user: User, return_id: int) -> SaleReturn:
    r = db.scalar(_query().where(SaleReturn.return_id == return_id))
    if not r or (user.role == ROLE_SALES and r.sale.user_id != user.user_id):
        raise NotFoundError("Return not found")
    return r


def list_returns(db: Session, user: User, page: int, page_size: int):
    q = _query()
    count_q = select(func.count()).select_from(SaleReturn)
    if user.role == ROLE_SALES:
        q = q.join(Sale, Sale.sale_id == SaleReturn.sale_id).where(Sale.user_id == user.user_id)
        count_q = count_q.join(Sale, Sale.sale_id == SaleReturn.sale_id).where(Sale.user_id == user.user_id)
    total = db.scalar(count_q) or 0
    rows = db.scalars(q.order_by(SaleReturn.return_id.desc()).offset((page - 1) * page_size)
                      .limit(page_size)).unique().all()
    return rows, total

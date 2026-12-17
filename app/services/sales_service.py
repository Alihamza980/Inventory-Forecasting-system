"""Sales: creation (stock deduction), history, CSV import of historical data."""
import csv
import io
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.constants import ROLE_SALES
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.catalog import Product
from app.models.customer import Customer
from app.models.transactions import Sale, SaleItem
from app.models.user import User
from app.schemas.sales import SaleCreate
from app.services import audit_service as audit
from app.services.inventory_service import change_stock, lock_products

TWO = Decimal("0.01")
MAX_IMPORT_ROWS = 50_000


def _q(x: Decimal) -> Decimal:
    return x.quantize(TWO, rounding=ROUND_HALF_UP)


def create_sale(db: Session, user: User, data: SaleCreate) -> Sale:
    ids = [i.product_id for i in data.items]
    if data.customer_id is not None and not db.get(Customer, data.customer_id):
        raise NotFoundError("Customer not found")
    try:
        products = lock_products(db, ids)
        sale = Sale(user_id=user.user_id, customer_id=data.customer_id, sale_date=datetime.now(),
                    total_amount=Decimal("0"))
        db.add(sale)
        db.flush()
        total = Decimal("0")
        for line in data.items:
            product = products.get(line.product_id)
            if not product or not product.is_active:
                raise NotFoundError(f"Product #{line.product_id} not found")
            unit_price = product.selling_price            # price comes from the server
            discount = Decimal(str(line.discount))
            subtotal = _q(unit_price * line.quantity * (Decimal(100) - discount) / Decimal(100))
            db.add(SaleItem(sale_id=sale.sale_id, product_id=product.product_id,
                            quantity=line.quantity, unit_price=unit_price,
                            discount=discount, subtotal=subtotal,
                            unit_cost=product.purchase_price))      # cost snapshot for profit
            change_stock(db, product, -line.quantity, "sale", sale.sale_id, "Sale")
            total += subtotal
        sale.total_amount = _q(total)
        audit.add(db, user, "sale", "sale", sale.sale_id,
                  {"total": float(sale.total_amount), "lines": len(data.items),
                   "customer_id": data.customer_id})
        db.commit()
    except Exception:
        db.rollback()
        raise
    return get_sale(db, user, sale.sale_id)


def _sale_query():
    return select(Sale).options(selectinload(Sale.items).joinedload(SaleItem.product),
                                selectinload(Sale.user), selectinload(Sale.customer))


def get_sale(db: Session, user: User, sale_id: int) -> Sale:
    sale = db.scalar(_sale_query().where(Sale.sale_id == sale_id))
    if not sale or (user.role == ROLE_SALES and sale.user_id != user.user_id):
        raise NotFoundError("Sale not found")
    return sale


def list_sales(db: Session, user: User, start: date | None, end: date | None,
               page: int, page_size: int, customer_id: int | None = None):
    conds = []
    if customer_id:
        conds.append(Sale.customer_id == customer_id)
    if user.role == ROLE_SALES:
        conds.append(Sale.user_id == user.user_id)
    if start:
        conds.append(Sale.sale_date >= datetime.combine(start, time.min))
    if end:
        conds.append(Sale.sale_date <= datetime.combine(end, time.max))
    total = db.scalar(select(func.count()).select_from(Sale).where(*conds)) or 0
    items = db.scalars(_sale_query().where(*conds).order_by(Sale.sale_id.desc())
                       .offset((page - 1) * page_size).limit(page_size)).all()
    return items, total


def import_history_csv(db: Session, user: User, content: bytes) -> dict:
    """Import historical sales (dataset columns from Section 11.1).

    Required: Date, Quantity_Sold and Product_ID or SKU. Optional: Unit_Price, Discount.
    Imported rows are historical: they do NOT change current stock.
    """
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BadRequestError("File must be UTF-8 encoded CSV")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise BadRequestError("CSV file is empty")
    cols = {c.strip().lower(): c for c in reader.fieldnames}
    if "date" not in cols or "quantity_sold" not in cols or not ({"product_id", "sku"} & cols.keys()):
        raise BadRequestError("CSV needs columns: Date, Quantity_Sold and Product_ID (or SKU)")

    by_id = {p.product_id: p for p in db.scalars(select(Product))}
    by_sku = {p.sku.upper(): p for p in by_id.values()}
    imported, skipped, errors = 0, 0, []
    for n, row in enumerate(reader, start=2):
        if n - 1 > MAX_IMPORT_ROWS:
            errors.append(f"Row limit of {MAX_IMPORT_ROWS} reached; remaining rows ignored")
            break
        try:
            get = lambda k: (row.get(cols[k]) or "").strip() if k in cols else ""
            when = datetime.strptime(get("date")[:10], "%Y-%m-%d")
            qty = int(float(get("quantity_sold")))
            product = (by_id.get(int(get("product_id"))) if get("product_id")
                       else by_sku.get(get("sku").upper()))
            if product is None:
                raise ValueError("unknown product")
            if qty <= 0:
                raise ValueError("quantity must be positive")
            price = Decimal(get("unit_price") or product.selling_price)
            disc = Decimal(get("discount") or "0")
            if price < 0 or not (0 <= disc <= 100):
                raise ValueError("invalid price/discount")
            sub = _q(price * qty * (Decimal(100) - disc) / Decimal(100))
            sale = Sale(user_id=user.user_id, sale_date=when.replace(hour=12), total_amount=sub)
            sale.items.append(SaleItem(product_id=product.product_id, quantity=qty,
                                       unit_price=price, discount=disc, subtotal=sub,
                                       unit_cost=product.purchase_price))
            db.add(sale)
            imported += 1
        except Exception as exc:  # row-level problems are reported, not fatal
            skipped += 1
            if len(errors) < 10:
                errors.append(f"Row {n}: {exc}")
    audit.add(db, user, "import_sales", "sale", None, {"imported": imported, "skipped": skipped})
    db.commit()
    return {"imported": imported, "skipped": skipped, "errors": errors}

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import ConflictError, NotFoundError
from app.models.catalog import Category, Product, Supplier
from app.models.user import User
from app.schemas.catalog import ProductCreate, ProductUpdate
from app.services import audit_service as audit
from app.services.inventory_service import record_transaction

SORTS = {
    "name": Product.product_name.asc(),
    "sku": Product.sku.asc(),
    "stock_asc": Product.current_stock.asc(),
    "stock_desc": Product.current_stock.desc(),
    "price": Product.selling_price.desc(),
    "newest": Product.product_id.desc(),
}


def list_products(db: Session, *, q: str | None, category_id: int | None,
                  supplier_id: int | None, status: str | None, page: int, page_size: int,
                  sort: str = "name"):
    conds = [Product.is_active.is_(True)]
    if q:
        needle = q.lower()
        conds.append(func.lower(Product.product_name).contains(needle, autoescape=True)
                     | func.lower(Product.sku).contains(needle, autoescape=True))
    if category_id:
        conds.append(Product.category_id == category_id)
    if supplier_id:
        conds.append(Product.supplier_id == supplier_id)
    if status == "out_of_stock":
        conds.append(Product.current_stock <= 0)
    elif status == "low_stock":
        conds.append((Product.current_stock > 0) & (Product.current_stock <= Product.minimum_stock))
    elif status == "in_stock":
        conds.append(Product.current_stock > Product.minimum_stock)

    total = db.scalar(select(func.count()).select_from(Product).where(*conds)) or 0
    items = db.scalars(
        select(Product).options(joinedload(Product.category), joinedload(Product.supplier))
        .where(*conds).order_by(SORTS.get(sort, SORTS["name"]), Product.product_id)
        .offset((page - 1) * page_size).limit(page_size)).all()
    return items, total


def get_product(db: Session, product_id: int) -> Product:
    p = db.scalar(select(Product).options(joinedload(Product.category), joinedload(Product.supplier))
                  .where(Product.product_id == product_id, Product.is_active.is_(True)))
    if not p:
        raise NotFoundError("Product not found")
    return p


def _money(v) -> Decimal:
    return Decimal(str(v)).quantize(Decimal("0.01"))


def _validate_refs(db: Session, category_id, supplier_id) -> None:
    if category_id is not None and not db.get(Category, category_id):
        raise NotFoundError("Selected category does not exist")
    if supplier_id is not None and not db.get(Supplier, supplier_id):
        raise NotFoundError("Selected supplier does not exist")


def create_product(db: Session, data: ProductCreate, actor: User | None = None) -> Product:
    if db.scalar(select(Product).where(Product.sku == data.sku)):
        raise ConflictError(f"SKU '{data.sku}' already exists")
    _validate_refs(db, data.category_id, data.supplier_id)
    payload = data.model_dump()
    payload["purchase_price"] = _money(payload["purchase_price"])
    payload["selling_price"] = _money(payload["selling_price"])
    product = Product(**payload)
    db.add(product)
    db.flush()
    if product.current_stock > 0:
        record_transaction(db, product.product_id, "adjustment", product.current_stock,
                           None, "Opening stock")
    audit.add(db, actor, "create", "product", product.product_id,
              {"sku": product.sku, "name": product.product_name, "opening_stock": product.current_stock})
    db.commit()
    return get_product(db, product.product_id)


def update_product(db: Session, product_id: int, data: ProductUpdate,
                   actor: User | None = None) -> Product:
    product = get_product(db, product_id)
    if db.scalar(select(Product).where(Product.sku == data.sku, Product.product_id != product_id)):
        raise ConflictError(f"SKU '{data.sku}' already exists")
    _validate_refs(db, data.category_id, data.supplier_id)
    new = {k: (_money(v) if k in ("purchase_price", "selling_price") else v)
           for k, v in data.model_dump().items()}
    changes = audit.diff(product, new)
    for k, v in new.items():
        setattr(product, k, v)
    if changes:
        audit.add(db, actor, "update", "product", product_id, changes)
    db.commit()
    return get_product(db, product_id)


def delete_product(db: Session, product_id: int, actor: User | None = None) -> None:
    """Soft delete: keeps sales/purchase history intact (data integrity)."""
    product = get_product(db, product_id)
    product.is_active = False
    audit.add(db, actor, "delete", "product", product_id, {"sku": product.sku, "name": product.product_name})
    db.commit()

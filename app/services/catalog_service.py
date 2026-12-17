"""Categories and suppliers."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.catalog import Category, Product, Supplier
from app.models.transactions import Purchase
from app.models.user import User
from app.schemas.catalog import CategoryIn, SupplierIn
from app.services import audit_service as audit


# ---------------- categories ----------------
def list_categories(db: Session) -> list[dict]:
    counts = dict(db.execute(
        select(Product.category_id, func.count()).where(Product.is_active.is_(True))
        .group_by(Product.category_id)).all())
    cats = db.scalars(select(Category).order_by(Category.category_name)).all()
    return [{"category_id": c.category_id, "category_name": c.category_name,
             "description": c.description, "product_count": counts.get(c.category_id, 0)}
            for c in cats]


def _get_category(db: Session, category_id: int) -> Category:
    cat = db.get(Category, category_id)
    if not cat:
        raise NotFoundError("Category not found")
    return cat


def create_category(db: Session, data: CategoryIn, actor: User | None = None) -> Category:
    if db.scalar(select(Category).where(func.lower(Category.category_name) == data.category_name.lower())):
        raise ConflictError("Category name already exists")
    cat = Category(**data.model_dump())
    db.add(cat)
    db.flush()
    audit.add(db, actor, "create", "category", cat.category_id, {"name": cat.category_name})
    db.commit()
    db.refresh(cat)
    return cat


def update_category(db: Session, category_id: int, data: CategoryIn,
                    actor: User | None = None) -> Category:
    cat = _get_category(db, category_id)
    dup = db.scalar(select(Category).where(
        func.lower(Category.category_name) == data.category_name.lower(),
        Category.category_id != category_id))
    if dup:
        raise ConflictError("Category name already exists")
    changes = audit.diff(cat, data.model_dump())
    cat.category_name, cat.description = data.category_name, data.description
    if changes:
        audit.add(db, actor, "update", "category", category_id, changes)
    db.commit()
    db.refresh(cat)
    return cat


def delete_category(db: Session, category_id: int, actor: User | None = None) -> None:
    cat = _get_category(db, category_id)
    in_use = db.scalar(select(func.count()).select_from(Product)
                       .where(Product.category_id == category_id, Product.is_active.is_(True)))
    if in_use:
        raise ConflictError(f"Cannot delete: {in_use} active product(s) use this category")
    audit.add(db, actor, "delete", "category", category_id, {"name": cat.category_name})
    db.delete(cat)
    db.commit()


# ---------------- suppliers ----------------
def list_suppliers(db: Session) -> list[Supplier]:
    return list(db.scalars(select(Supplier).order_by(Supplier.supplier_name)))


def _get_supplier(db: Session, supplier_id: int) -> Supplier:
    sup = db.get(Supplier, supplier_id)
    if not sup:
        raise NotFoundError("Supplier not found")
    return sup


def create_supplier(db: Session, data: SupplierIn, actor: User | None = None) -> Supplier:
    sup = Supplier(**data.model_dump())
    db.add(sup)
    db.flush()
    audit.add(db, actor, "create", "supplier", sup.supplier_id, {"name": sup.supplier_name})
    db.commit()
    db.refresh(sup)
    return sup


def update_supplier(db: Session, supplier_id: int, data: SupplierIn,
                    actor: User | None = None) -> Supplier:
    sup = _get_supplier(db, supplier_id)
    changes = audit.diff(sup, data.model_dump())
    for k, v in data.model_dump().items():
        setattr(sup, k, v)
    if changes:
        audit.add(db, actor, "update", "supplier", supplier_id, changes)
    db.commit()
    db.refresh(sup)
    return sup


def delete_supplier(db: Session, supplier_id: int, actor: User | None = None) -> None:
    sup = _get_supplier(db, supplier_id)
    has_purchases = db.scalar(select(func.count()).select_from(Purchase)
                              .where(Purchase.supplier_id == supplier_id))
    if has_purchases:
        raise ConflictError("Cannot delete: this supplier has purchase records")
    audit.add(db, actor, "delete", "supplier", supplier_id, {"name": sup.supplier_name})
    db.delete(sup)  # products.supplier_id becomes NULL (ON DELETE SET NULL)
    db.commit()

"""Categories and suppliers endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.constants import ROLE_ADMIN, STAFF_ROLES
from app.core.deps import get_current_user, require_roles
from app.db.database import get_db
from app.models.user import User
from app.schemas.catalog import CategoryIn, CategoryOut, SupplierIn, SupplierOut
from app.schemas.common import Message
from app.services import catalog_service as svc

staff = require_roles(*STAFF_ROLES)
admin_only = require_roles(ROLE_ADMIN)

categories = APIRouter(prefix="/api/categories", tags=["Categories"])
suppliers = APIRouter(prefix="/api/suppliers", tags=["Suppliers"])


@categories.get("", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return svc.list_categories(db)


@categories.post("", response_model=CategoryOut, status_code=201)
def create_category(data: CategoryIn, db: Session = Depends(get_db), user: User = Depends(staff)):
    return svc.create_category(db, data, user)


@categories.put("/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, data: CategoryIn, db: Session = Depends(get_db),
                    user: User = Depends(staff)):
    return svc.update_category(db, category_id, data, user)


@categories.delete("/{category_id}", response_model=Message)
def delete_category(category_id: int, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    svc.delete_category(db, category_id, user)
    return Message(message="Category deleted")


@suppliers.get("", response_model=list[SupplierOut])
def list_suppliers(db: Session = Depends(get_db), _: User = Depends(staff)):
    return svc.list_suppliers(db)


@suppliers.post("", response_model=SupplierOut, status_code=201)
def create_supplier(data: SupplierIn, db: Session = Depends(get_db), user: User = Depends(staff)):
    return svc.create_supplier(db, data, user)


@suppliers.put("/{supplier_id}", response_model=SupplierOut)
def update_supplier(supplier_id: int, data: SupplierIn, db: Session = Depends(get_db),
                    user: User = Depends(staff)):
    return svc.update_supplier(db, supplier_id, data, user)


@suppliers.delete("/{supplier_id}", response_model=Message)
def delete_supplier(supplier_id: int, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    svc.delete_supplier(db, supplier_id, user)
    return Message(message="Supplier deleted")

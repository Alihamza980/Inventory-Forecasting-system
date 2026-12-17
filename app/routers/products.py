from typing import Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.constants import ROLE_ADMIN, STAFF_ROLES
from app.core.config import settings
from app.core.deps import get_current_user, require_roles
from app.db.database import get_db
from app.models.user import User
from app.schemas.catalog import ProductCreate, ProductOut, ProductUpdate
from app.schemas.common import Message, Page
from app.services import image_service
from app.services import product_service as svc

router = APIRouter(prefix="/api/products", tags=["Products"])


@router.get("", response_model=Page[ProductOut])
def list_products(
    q: str | None = Query(None, max_length=100),
    category_id: int | None = None,
    supplier_id: int | None = None,
    status: Literal["in_stock", "low_stock", "out_of_stock"] | None = None,
    sort: Literal["name", "sku", "stock_asc", "stock_desc", "price", "newest"] = "name",
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db), _: User = Depends(get_current_user),
):
    items, total = svc.list_products(db, q=q, category_id=category_id, supplier_id=supplier_id,
                                     status=status, page=page, page_size=page_size, sort=sort)
    return Page.build([ProductOut.model_validate(i) for i in items], total, page, page_size)


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return svc.get_product(db, product_id)


@router.post("", response_model=ProductOut, status_code=201)
def create_product(data: ProductCreate, db: Session = Depends(get_db),
                   user: User = Depends(require_roles(*STAFF_ROLES))):
    return svc.create_product(db, data, user)


@router.put("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, data: ProductUpdate, db: Session = Depends(get_db),
                   user: User = Depends(require_roles(*STAFF_ROLES))):
    return svc.update_product(db, product_id, data, user)


@router.delete("/{product_id}", response_model=Message)
def delete_product(product_id: int, db: Session = Depends(get_db),
                   user: User = Depends(require_roles(ROLE_ADMIN))):
    svc.delete_product(db, product_id, user)
    return Message(message="Product deleted")


@router.post("/{product_id}/image", response_model=ProductOut)
async def upload_image(product_id: int, file: UploadFile = File(...), db: Session = Depends(get_db),
                       user: User = Depends(require_roles(*STAFF_ROLES))):
    product = svc.get_product(db, product_id)
    content = await file.read(settings.MAX_IMAGE_MB * 1024 * 1024 + 1)
    image_service.save_product_image(db, product, content, user)
    return svc.get_product(db, product_id)


@router.delete("/{product_id}/image", response_model=ProductOut)
def delete_image(product_id: int, db: Session = Depends(get_db),
                 user: User = Depends(require_roles(*STAFF_ROLES))):
    image_service.remove_product_image(db, svc.get_product(db, product_id), user)
    return svc.get_product(db, product_id)

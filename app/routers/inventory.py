from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import STAFF_ROLES
from app.core.deps import require_roles
from app.db.database import get_db
from app.models.user import User
from app.schemas.catalog import ProductOut
from app.schemas.common import Page
from app.schemas.inventory import InventoryTransactionOut, StockAdjustment
from app.services import inventory_service as svc

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])
staff = require_roles(*STAFF_ROLES)


@router.get("/alerts")
def alerts(db: Session = Depends(get_db), _: User = Depends(staff)):
    data = svc.stock_alerts(db)
    return {
        "out_of_stock": [ProductOut.model_validate(p) for p in data["out_of_stock"]],
        "low_stock": [ProductOut.model_validate(p) for p in data["low_stock"]],
    }


@router.get("/slow-moving")
def slow_moving(days: int = Query(30, ge=7, le=180), cover_days: int = Query(90, ge=14, le=365),
                db: Session = Depends(get_db), _: User = Depends(staff)):
    return svc.slow_moving(db, days, cover_days)


@router.get("/transactions", response_model=Page[InventoryTransactionOut])
def transactions(product_id: int | None = None,
                 type: Literal["purchase", "sale", "adjustment", "return"] | None = None,
                 page: int = Query(1, ge=1), page_size: int = Query(15, ge=1, le=100),
                 db: Session = Depends(get_db), _: User = Depends(staff)):
    items, total = svc.list_transactions(db, product_id, type, page, page_size)
    return Page.build([InventoryTransactionOut.model_validate(i) for i in items],
                      total, page, page_size)


@router.post("/adjust", response_model=ProductOut)
def adjust(data: StockAdjustment, db: Session = Depends(get_db), user: User = Depends(staff)):
    svc.adjust_stock(db, data.product_id, data.quantity_change, data.reason, user)
    from app.services.product_service import get_product
    return get_product(db, data.product_id)

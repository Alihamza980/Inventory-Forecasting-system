from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import STAFF_ROLES
from app.core.deps import require_roles
from app.db.database import get_db
from app.models.user import User
from app.schemas.common import Page
from app.schemas.purchases import PurchaseCreate, PurchaseOut
from app.services import purchase_service as svc

router = APIRouter(prefix="/api/purchases", tags=["Purchases"])
staff = require_roles(*STAFF_ROLES)


@router.get("", response_model=Page[PurchaseOut])
def list_purchases(status: Literal["pending", "received", "cancelled"] | None = None,
                   page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
                   db: Session = Depends(get_db), _: User = Depends(staff)):
    items, total = svc.list_purchases(db, status, page, page_size)
    return Page.build([PurchaseOut.model_validate(i) for i in items], total, page, page_size)


@router.post("", response_model=PurchaseOut, status_code=201)
def create_purchase(data: PurchaseCreate, db: Session = Depends(get_db), user: User = Depends(staff)):
    return svc.create_purchase(db, data, user)


@router.get("/{purchase_id}", response_model=PurchaseOut)
def get_purchase(purchase_id: int, db: Session = Depends(get_db), _: User = Depends(staff)):
    return svc.get_purchase(db, purchase_id)


@router.post("/{purchase_id}/receive", response_model=PurchaseOut)
def receive(purchase_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    return svc.receive_purchase(db, purchase_id, user)


@router.post("/{purchase_id}/cancel", response_model=PurchaseOut)
def cancel(purchase_id: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    return svc.cancel_purchase(db, purchase_id, user)

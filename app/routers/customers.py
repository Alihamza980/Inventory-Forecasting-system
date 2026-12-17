from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import ROLE_ADMIN
from app.core.deps import get_current_user, require_roles
from app.db.database import get_db
from app.models.user import User
from app.schemas.common import Message, Page
from app.schemas.customer import CustomerIn, CustomerOut
from app.services import customer_service as svc

router = APIRouter(prefix="/api/customers", tags=["Customers"])


@router.get("", response_model=Page[CustomerOut])
def list_customers(q: str | None = Query(None, max_length=100), page: int = Query(1, ge=1),
                   page_size: int = Query(10, ge=1, le=100), db: Session = Depends(get_db),
                   _: User = Depends(get_current_user)):
    items, total = svc.list_customers(db, q, page, page_size)
    return Page.build(items, total, page, page_size)


@router.post("", response_model=CustomerOut, status_code=201)
def create_customer(data: CustomerIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    return svc.create_customer(db, data, user)


@router.get("/{customer_id}")
def customer_detail(customer_id: int, db: Session = Depends(get_db),
                    _: User = Depends(get_current_user)):
    return svc.customer_detail(db, customer_id)


@router.put("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: int, data: CustomerIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    return svc.update_customer(db, customer_id, data, user)


@router.delete("/{customer_id}", response_model=Message)
def delete_customer(customer_id: int, db: Session = Depends(get_db),
                    user: User = Depends(require_roles(ROLE_ADMIN))):
    svc.delete_customer(db, customer_id, user)
    return Message(message="Customer deleted")

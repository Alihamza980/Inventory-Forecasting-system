from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.common import Page
from app.schemas.returns import ReturnCreate, ReturnOut
from app.services import return_service as svc

router = APIRouter(prefix="/api/returns", tags=["Returns"])


@router.get("", response_model=Page[ReturnOut])
def list_returns(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    items, total = svc.list_returns(db, user, page, page_size)
    return Page.build([ReturnOut.model_validate(i) for i in items], total, page, page_size)


@router.get("/eligible/{sale_id}")
def eligible(sale_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return svc.eligible_items(db, user, sale_id)


@router.post("", response_model=ReturnOut, status_code=201)
def create_return(data: ReturnCreate, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    return svc.create_return(db, user, data)


@router.get("/{return_id}", response_model=ReturnOut)
def get_return(return_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return svc.get_return(db, user, return_id)

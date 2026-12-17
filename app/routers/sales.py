from datetime import date

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.constants import ROLE_ADMIN
from app.core.deps import get_current_user, require_roles
from app.core.exceptions import BadRequestError
from app.db.database import get_db
from app.models.user import User
from app.schemas.common import Page
from app.schemas.sales import SaleCreate, SaleOut
from app.services import invoice_service
from app.services import sales_service as svc

router = APIRouter(prefix="/api/sales", tags=["Sales"])
MAX_UPLOAD = 5 * 1024 * 1024


@router.get("", response_model=Page[SaleOut])
def list_sales(start: date | None = None, end: date | None = None, customer_id: int | None = None,
               page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
               db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    items, total = svc.list_sales(db, user, start, end, page, page_size, customer_id)
    return Page.build([SaleOut.model_validate(i) for i in items], total, page, page_size)


@router.post("", response_model=SaleOut, status_code=201)
def create_sale(data: SaleCreate, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    return svc.create_sale(db, user, data)


@router.post("/import")
async def import_sales(file: UploadFile = File(...), db: Session = Depends(get_db),
                       user: User = Depends(require_roles(ROLE_ADMIN))):
    if not (file.filename or "").lower().endswith(".csv"):
        raise BadRequestError("Only .csv files are accepted")
    content = await file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise BadRequestError("File too large (max 5 MB)")
    return svc.import_history_csv(db, user, content)


@router.get("/{sale_id}/invoice")
def invoice(sale_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = svc.get_sale(db, user, sale_id)
    return Response(invoice_service.build_invoice_pdf(sale), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="invoice_{sale_id:06d}.pdf"'})


@router.get("/{sale_id}", response_model=SaleOut)
def get_sale(sale_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return svc.get_sale(db, user, sale_id)

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import ROLE_ADMIN
from app.core.deps import require_roles
from app.db.database import get_db
from app.models.user import User
from app.schemas.audit import AuditOut
from app.schemas.common import Page
from app.services import audit_service as svc

router = APIRouter(prefix="/api/audit", tags=["Audit log"])
admin_only = require_roles(ROLE_ADMIN)


@router.get("", response_model=Page[AuditOut])
def list_logs(entity: str | None = Query(None, max_length=40), action: str | None = Query(None, max_length=40),
              user_id: int | None = None, start: date | None = None, end: date | None = None,
              q: str | None = Query(None, max_length=100),
              page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
              db: Session = Depends(get_db), _: User = Depends(admin_only)):
    items, total = svc.list_logs(db, entity=entity, action=action, user_id=user_id, start=start,
                                 end=end, q=q, page=page, page_size=page_size)
    return Page.build([AuditOut.model_validate(i) for i in items], total, page, page_size)


@router.get("/options")
def options(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return svc.filter_options(db)

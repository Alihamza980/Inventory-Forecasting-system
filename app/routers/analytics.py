from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import STAFF_ROLES
from app.core.deps import require_roles
from app.db.database import get_db
from app.models.user import User
from app.services import analytics_service

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/profit")
def profit(days: int = Query(30, ge=7, le=365), db: Session = Depends(get_db),
           _: User = Depends(require_roles(*STAFF_ROLES))):
    return analytics_service.profit_overview(db, days)

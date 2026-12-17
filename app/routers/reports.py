from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.constants import STAFF_ROLES
from app.core.deps import require_roles
from app.db.database import get_db
from app.models.user import User
from app.services import report_service as svc

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("/{kind}")
def report(kind: Literal["sales", "inventory", "forecast", "profit", "returns"],
           format: Literal["json", "csv", "pdf", "xlsx"] = "json",
           start: date | None = None, end: date | None = None,
           db: Session = Depends(get_db), _: User = Depends(require_roles(*STAFF_ROLES))):
    if kind in ("sales", "profit", "returns") and start is None:
        start = date.today() - timedelta(days=29)      # default window: last 30 days
    data = svc.build_report(db, kind, start, end)
    if format == "json":                                # preview: cap rows sent to the browser
        total = len(data["rows"])
        return {**data, "rows": data["rows"][:200], "total_rows": total}
    stamp = date.today().isoformat()
    if format == "csv":
        return Response(svc.to_csv(data), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{kind}_report_{stamp}.csv"'})
    if format == "xlsx":
        return Response(svc.to_xlsx(data),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{kind}_report_{stamp}.xlsx"'})
    return Response(svc.to_pdf(data), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{kind}_report_{stamp}.pdf"'})

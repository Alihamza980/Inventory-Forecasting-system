from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import STAFF_ROLES
from app.core.deps import require_roles
from app.db.database import get_db
from app.models.user import User
from app.services import audit_service
from app.services import forecast_service as svc

router = APIRouter(prefix="/api/forecast", tags=["Forecasting"])
staff = require_roles(*STAFF_ROLES)


@router.get("/model")
def model_info(db: Session = Depends(get_db), _: User = Depends(staff)):
    return svc.model_info(db)


@router.post("/train")
def train(db: Session = Depends(get_db), user: User = Depends(staff)):
    result = svc.train_models(db)
    audit_service.record(db, user, "train_model", "forecast", None,
                         {"best_model": result["best_model"]})
    return result


@router.post("/generate")
def generate(db: Session = Depends(get_db), user: User = Depends(staff)):
    result = svc.generate_forecasts(db)
    audit_service.record(db, user, "generate_forecast", "forecast", None,
                         {"products": result["products_forecasted"], "model": result["model_name"]})
    return result


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(staff)):
    return svc.forecast_summary(db)


@router.get("/overview")
def overview(horizon: int = Query(30, ge=1, le=90), db: Session = Depends(get_db),
             _: User = Depends(staff)):
    return svc.forecast_overview(db, horizon)


@router.get("/product/{product_id}")
def product(product_id: int, horizon: int = Query(30, ge=1, le=90),
            db: Session = Depends(get_db), _: User = Depends(staff)):
    return svc.product_forecast(db, product_id, horizon)


@router.get("/recommendations")
def recommendations(planning_days: int = Query(30, ge=7, le=90),
                    db: Session = Depends(get_db), _: User = Depends(staff)):
    return svc.recommendations(db, planning_days)


@router.get("/segments")
def segments(db: Session = Depends(get_db), _: User = Depends(staff)):
    return svc.segments(db)

"""Bridge between the database and the ML package (training, forecasting, recommendations)."""
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.ml import predict as ml_predict
from app.ml.clustering import segment_products
from app.ml.config import MAX_HORIZON
from app.ml.data_prep import build_daily_grid
from app.ml.recommend import compute_recommendation
from app.ml.train import save_artifact, train_and_select
from app.models.catalog import Product
from app.models.forecast import Forecast, MLModelRun
from app.models.transactions import Purchase, PurchaseItem, Sale, SaleItem


# ------------------------------------------------------------------ data access
def _history_end() -> pd.Timestamp:
    """Last COMPLETE day (today is excluded because it is still in progress)."""
    return pd.Timestamp(date.today() - timedelta(days=1))


def load_grid(db: Session) -> pd.DataFrame:
    """Daily sales grid built from the sales tables."""
    today_start = datetime.combine(date.today(), time.min)
    day = func.date(Sale.sale_date)
    rows = db.execute(
        select(day.label("date"), SaleItem.product_id,
               func.sum(SaleItem.quantity).label("quantity"),
               func.avg(SaleItem.discount).label("discount"),
               func.avg(SaleItem.unit_price).label("price"))
        .join(Sale, Sale.sale_id == SaleItem.sale_id)
        .where(Sale.sale_date < today_start)
        .group_by(day, SaleItem.product_id)).all()
    raw = pd.DataFrame([tuple(r) for r in rows],
                       columns=["date", "product_id", "quantity", "discount", "price"])
    if raw.empty:
        return build_daily_grid(raw, _history_end())
    for c in ("quantity", "discount", "price"):
        raw[c] = raw[c].astype(float)
    return build_daily_grid(raw, _history_end())


# ------------------------------------------------------------------ training
def train_models(db: Session) -> dict:
    grid = load_grid(db)
    try:
        result = train_and_select(grid)
    except ValueError as exc:
        raise BadRequestError(str(exc))
    path = save_artifact(result.artifact)
    ml_predict.clear_cache()

    db.execute(update(MLModelRun).values(is_selected=False))
    for r in result.results:
        db.add(MLModelRun(model_name=r["model_name"], mae=round(r["mae"], 4),
                          rmse=round(r["rmse"], 4),
                          mape=round(r["mape"], 4) if r["mape"] is not None else None,
                          train_rows=r["train_rows"], test_rows=r["test_rows"],
                          is_selected=(r["model_name"] == result.best_name),
                          artifact_path=path if r["model_name"] == result.best_name else None,
                          trained_at=datetime.now()))
    db.commit()
    # old forecasts were made by the previous model
    db.execute(delete(Forecast))
    db.commit()
    return {"best_model": result.best_name, "results": result.results,
            "feature_importance": result.artifact["feature_importance"],
            "trained_at": result.artifact["trained_at"]}


def model_info(db: Session) -> dict:
    art = ml_predict.load_artifact()
    runs = db.scalars(select(MLModelRun).order_by(MLModelRun.run_id.desc()).limit(12)).all()
    latest_batch = []
    if runs:
        newest = runs[0].trained_at
        latest_batch = [r for r in runs if abs((newest - r.trained_at).total_seconds()) < 120]
    fc_count = db.scalar(select(func.count()).select_from(Forecast)) or 0
    fc_created = db.scalar(select(func.max(Forecast.created_at)))
    return {
        "trained": art is not None,
        "model_name": art["model_name"] if art else None,
        "trained_at": art["trained_at"] if art else None,
        "train_end_date": art["train_end_date"] if art else None,
        "metrics": art["metrics"] if art else None,
        "feature_importance": art["feature_importance"] if art else [],
        "runs": [{"model_name": r.model_name, "mae": float(r.mae or 0), "rmse": float(r.rmse or 0),
                  "mape": float(r.mape) if r.mape is not None else None,
                  "is_selected": r.is_selected, "train_rows": r.train_rows,
                  "test_rows": r.test_rows} for r in latest_batch],
        "forecasts_generated": fc_count > 0,
        "forecasts_created_at": fc_created.isoformat(timespec="seconds") if fc_created else None,
    }


# ------------------------------------------------------------------ forecasting
def _require_model() -> dict:
    art = ml_predict.load_artifact()
    if art is None:
        raise ConflictError("No trained model found. Train the model first.")
    return art


def generate_forecasts(db: Session) -> dict:
    art = _require_model()
    grid = load_grid(db)
    if grid.empty:
        raise BadRequestError("No sales history available to forecast from.")
    fc = ml_predict.forecast_demand(art, grid, MAX_HORIZON)

    active_ids = set(db.scalars(select(Product.product_id).where(Product.is_active.is_(True))))
    fc = fc[fc["product_id"].isin(active_ids)]
    db.execute(delete(Forecast))
    db.bulk_insert_mappings(Forecast, [
        {"product_id": int(r.product_id), "forecast_date": r.date.date(),
         "predicted_quantity": float(r.predicted_quantity), "model_name": art["model_name"],
         "created_at": datetime.now()}
        for r in fc.itertuples(index=False)])
    db.commit()
    return {"products_forecasted": int(fc["product_id"].nunique()), "days": MAX_HORIZON,
            "model_name": art["model_name"], "start_date": str(fc["date"].min().date()),
            "end_date": str(fc["date"].max().date())}


def _forecast_frame(db: Session) -> pd.DataFrame:
    rows = db.execute(select(Forecast.product_id, Forecast.forecast_date,
                             Forecast.predicted_quantity, Forecast.model_name)
                      .order_by(Forecast.product_id, Forecast.forecast_date)).all()
    df = pd.DataFrame([tuple(r) for r in rows],
                      columns=["product_id", "forecast_date", "predicted_quantity", "model_name"])
    if not df.empty:
        df["predicted_quantity"] = df["predicted_quantity"].astype(float)
    return df


def _require_forecasts(db: Session) -> pd.DataFrame:
    df = _forecast_frame(db)
    if df.empty:
        if ml_predict.load_artifact() is None:
            raise ConflictError("No trained model found. Train the model first.")
        raise ConflictError("No forecasts generated yet. Click 'Generate Forecasts'.")
    return df


def product_forecast(db: Session, product_id: int, horizon: int) -> dict:
    product = db.scalar(select(Product).where(Product.product_id == product_id,
                                              Product.is_active.is_(True)))
    if not product:
        raise NotFoundError("Product not found")
    df = _require_forecasts(db)
    pf = df[df["product_id"] == product_id].head(horizon)
    # recent actual history (last 60 days)
    grid = load_grid(db)
    hist = grid[grid["product_id"] == product_id].tail(60)
    return {
        "product_id": product_id, "product_name": product.product_name, "sku": product.sku,
        "horizon": horizon, "current_stock": product.current_stock,
        "model_name": pf["model_name"].iloc[0] if not pf.empty else None,
        "history": [{"date": str(d.date()), "quantity": float(q)}
                    for d, q in zip(hist["date"], hist["quantity"])],
        "forecast": [{"date": str(d), "quantity": float(q)}
                     for d, q in zip(pf["forecast_date"], pf["predicted_quantity"])],
        "total_predicted": round(float(pf["predicted_quantity"].sum()), 1),
        "avg_daily": round(float(pf["predicted_quantity"].mean()), 2) if not pf.empty else 0.0,
    }


def forecast_summary(db: Session) -> list[dict]:
    df = _require_forecasts(db)
    products = {p.product_id: p for p in db.scalars(
        select(Product).options(joinedload(Product.category)).where(Product.is_active.is_(True)))}
    out = []
    for pid, g in df.groupby("product_id"):
        p = products.get(int(pid))
        if not p:
            continue
        q = g["predicted_quantity"].to_numpy()
        out.append({"product_id": int(pid), "product_name": p.product_name, "sku": p.sku,
                    "category_name": p.category_name, "current_stock": p.current_stock,
                    "next_7": round(float(q[:7].sum()), 1), "next_30": round(float(q[:30].sum()), 1),
                    "next_90": round(float(q[:90].sum()), 1)})
    out.sort(key=lambda r: -r["next_30"])
    return out


def forecast_overview(db: Session, horizon: int) -> dict:
    """Total predicted units per day across all products + recent actual totals."""
    df = _require_forecasts(db)
    first = df["forecast_date"].min()
    window = df[df["forecast_date"] < first + timedelta(days=horizon)]
    daily = window.groupby("forecast_date")["predicted_quantity"].sum()
    grid = load_grid(db)
    actual = grid.groupby("date")["quantity"].sum().tail(30)
    return {
        "horizon": horizon,
        "forecast": [{"date": str(d), "quantity": round(float(q), 1)} for d, q in daily.items()],
        "history": [{"date": str(d.date()), "quantity": float(q)} for d, q in actual.items()],
        "model_name": df["model_name"].iloc[0],
    }


# ------------------------------------------------------------------ recommendations
def recommendations(db: Session, planning_days: int = 30) -> list[dict]:
    df = _require_forecasts(db)
    grid = load_grid(db)
    std_map = (grid[grid["date"] >= grid["date"].max() - pd.Timedelta(days=89)]
               .groupby("product_id")["quantity"].std().fillna(0).to_dict()) if not grid.empty else {}

    on_order = dict(db.execute(
        select(PurchaseItem.product_id, func.sum(PurchaseItem.quantity))
        .join(Purchase, Purchase.purchase_id == PurchaseItem.purchase_id)
        .where(Purchase.status == "pending").group_by(PurchaseItem.product_id)).all())
    products = db.scalars(select(Product).options(joinedload(Product.supplier),
                                                  joinedload(Product.category))
                          .where(Product.is_active.is_(True))).all()
    fc_by_pid = {int(pid): g["predicted_quantity"].tolist() for pid, g in df.groupby("product_id")}

    result = []
    for p in products:
        daily = fc_by_pid.get(p.product_id)
        lead = p.supplier.lead_time_days if p.supplier else settings.DEFAULT_LEAD_TIME_DAYS
        if daily is None:
            daily = [0.0] * MAX_HORIZON  # no sales history -> no demand signal
        rec = compute_recommendation(
            stock=p.current_stock, on_order=int(on_order.get(p.product_id, 0) or 0),
            minimum_stock=p.minimum_stock, lead_time_days=lead, daily_forecast=daily,
            daily_std=float(std_map.get(p.product_id, 0.0)), planning_days=planning_days,
            z=settings.SERVICE_LEVEL_Z)
        result.append({
            "product_id": p.product_id, "product_name": p.product_name, "sku": p.sku,
            "category_name": p.category_name, "supplier_id": p.supplier_id,
            "supplier_name": p.supplier_name, "current_stock": p.current_stock,
            "minimum_stock": p.minimum_stock, "on_order": int(on_order.get(p.product_id, 0) or 0),
            "purchase_price": float(p.purchase_price),
            "estimated_cost": round(rec["suggested_order_qty"] * float(p.purchase_price), 2),
            "has_forecast": p.product_id in fc_by_pid, **rec})
    order = {"out_of_stock": 0, "urgent": 1, "reorder": 2, "ok": 3, "overstock": 4}
    result.sort(key=lambda r: (order[r["status"]], -r["suggested_order_qty"]))
    return result


def segments(db: Session) -> list[dict]:
    grid = load_grid(db)
    seg = segment_products(grid)
    names = {p.product_id: (p.product_name, p.sku) for p in db.scalars(
        select(Product).where(Product.is_active.is_(True)))}
    out = []
    for r in seg.itertuples(index=False):
        if int(r.product_id) in names:
            out.append({"product_id": int(r.product_id), "product_name": names[int(r.product_id)][0],
                        "sku": names[int(r.product_id)][1],
                        "avg_daily_demand": round(float(r.avg_daily_demand), 2),
                        "demand_std": round(float(r.demand_std), 2), "segment": r.segment})
    out.sort(key=lambda x: -x["avg_daily_demand"])
    return out

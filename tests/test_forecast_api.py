"""Forecast endpoints end-to-end: seeds 220 days of sales, trains, forecasts, recommends, reports."""
from datetime import date, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy import insert

from app.db.database import SessionLocal
from app.ml import config as ml_config
from app.ml import predict as ml_predict
from app.models import Product, Sale, SaleItem, User


@pytest.fixture(autouse=True)
def isolated_artifact(tmp_path, monkeypatch):
    """Keep trained artifacts out of the real saved_models folder."""
    path = tmp_path / "best_model.joblib"
    import app.ml.predict as p, app.ml.train as t
    for mod in (ml_config, p, t):
        monkeypatch.setattr(mod, "ARTIFACT_PATH", path)
    ml_predict.clear_cache()
    yield
    ml_predict.clear_cache()


@pytest.fixture
def history():
    rng = np.random.default_rng(3)
    with SessionLocal() as db:
        pid = db.query(Product).first().product_id
        uid = db.query(User).first().user_id
        sales, items, sid = [], [], 1
        for n in range(220, 0, -1):
            day = date.today() - timedelta(days=n)
            q = int(rng.poisson(6))
            if q:
                sales.append({"sale_id": sid, "user_id": uid, "total_amount": q * 5,
                              "sale_date": datetime.combine(day, datetime.min.time()) + timedelta(hours=12)})
                items.append({"sale_id": sid, "product_id": pid, "quantity": q, "unit_price": 5,
                              "discount": 0, "subtotal": q * 5})
                sid += 1
        db.execute(insert(Sale), sales)
        db.execute(insert(SaleItem), items)
        db.commit()
    yield pid


def test_requires_training_first(manager):
    assert manager.post("/api/forecast/generate").status_code == 409
    assert manager.get("/api/forecast/recommendations").status_code == 409


def test_full_forecast_workflow(manager, sales, history):
    pid = history
    r = manager.post("/api/forecast/train")
    assert r.status_code == 200, r.text
    assert r.json()["best_model"] in ("Linear Regression", "Random Forest", "XGBoost")

    g = manager.post("/api/forecast/generate")
    assert g.status_code == 200 and g.json()["days"] == 90

    f = manager.get(f"/api/forecast/product/{pid}?horizon=7").json()
    assert len(f["forecast"]) == 7 and f["forecast"][0]["date"] == date.today().isoformat()
    assert 2 < f["avg_daily"] < 12
    assert len(manager.get(f"/api/forecast/product/{pid}?horizon=90").json()["forecast"]) == 90
    assert manager.get(f"/api/forecast/product/{pid}?horizon=500").status_code == 422
    assert manager.get("/api/forecast/product/9999").status_code == 404

    rec = manager.get("/api/forecast/recommendations?planning_days=30").json()[0]
    assert rec["product_id"] == pid and rec["reorder_point"] > 0 and rec["lead_time_days"] == 5
    assert manager.get("/api/forecast/summary").json()[0]["next_30"] > 0
    assert manager.get("/api/forecast/model").json()["trained"] is True
    assert manager.get("/api/forecast/segments").status_code == 200
    assert manager.get("/api/dashboard/summary").json()["forecast_chart"]["forecast"]
    assert sales.post("/api/forecast/train").status_code == 403


def test_reports(manager, sales, history):
    manager.post("/api/forecast/train")
    manager.post("/api/forecast/generate")
    for kind in ("sales", "inventory", "forecast"):
        assert manager.get(f"/api/reports/{kind}").status_code == 200
        csv = manager.get(f"/api/reports/{kind}?format=csv")
        assert csv.status_code == 200 and "text/csv" in csv.headers["content-type"]
        pdf = manager.get(f"/api/reports/{kind}?format=pdf")
        assert pdf.content[:4] == b"%PDF"
    assert sales.get("/api/reports/sales").status_code == 403


def test_csv_import_admin_only(admin, manager, history):
    csv = b"Date,SKU,Quantity_Sold,Unit_Price,Discount\n2026-01-05,WID-1,3,5,0\n2026-01-06,NOPE,2,5,0\nbad,WID-1,1,5,0\n"
    assert manager.post("/api/sales/import", files={"file": ("x.csv", csv, "text/csv")}).status_code == 403
    r = admin.post("/api/sales/import", files={"file": ("x.csv", csv, "text/csv")})
    assert r.status_code == 200 and r.json()["imported"] == 1 and r.json()["skipped"] == 2
    assert admin.post("/api/sales/import", files={"file": ("x.txt", b"a", "text/plain")}).status_code == 400
    assert admin.get("/api/products?q=widget").json()["items"][0]["current_stock"] == 50   # stock untouched

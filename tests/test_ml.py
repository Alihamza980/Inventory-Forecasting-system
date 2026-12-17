"""Machine-learning pipeline tests on synthetic data (no database needed)."""
import numpy as np
import pandas as pd
import pytest

from app.ml.data_prep import build_daily_grid, clean_raw
from app.ml.evaluate import mape, rmse
from app.ml.features import FEATURE_COLS, add_features, make_training_frame
from app.ml.predict import forecast_demand
from app.ml.recommend import compute_recommendation
from app.ml.train import train_and_select


@pytest.fixture(scope="module")
def raw():
    rng = np.random.default_rng(0)
    rows = []
    for d in pd.date_range("2026-01-01", "2026-09-30"):
        for pid, base in [(1, 10), (2, 3)]:
            q = rng.poisson(base * (1.4 if d.dayofweek >= 5 else 1))
            if q:
                rows.append((d, pid, q, 0, 10.0))
    return pd.DataFrame(rows, columns=["date", "product_id", "quantity", "discount", "price"])


def test_clean_raw_removes_bad_rows():
    df = pd.DataFrame({"date": ["2026-01-01", "2026-01-01", "bad", "2026-01-02", "2026-01-03"],
                       "product_id": [1, 1, 1, 1, 1], "quantity": [5, 5, 3, -2, None],
                       "discount": [None, None, 0, 0, 0], "price": [1, 1, 1, 1, 1]})
    out = clean_raw(df)
    assert len(out) == 1 and out.iloc[0]["discount"] == 0       # duplicates, bad date, negative, NaN removed


def test_grid_fills_zero_days(raw):
    grid = build_daily_grid(raw, "2026-09-30")
    assert grid.groupby("product_id")["date"].max().nunique() == 1          # all series end on end_date
    one = grid[grid["product_id"] == 1]
    assert one["date"].diff().dropna().eq(pd.Timedelta(days=1)).all()      # contiguous daily series
    assert (grid["quantity"] >= 0).all()
    assert (grid["quantity"] == 0).any()                          # missing days became zeros
    assert grid["price"].notna().all()


def test_features_have_no_leakage(raw):
    grid = build_daily_grid(raw, "2026-09-30")
    f = add_features(grid)
    p1 = f[f["product_id"] == 1].reset_index(drop=True)
    assert p1.loc[20, "lag_1"] == p1.loc[19, "quantity"]
    assert p1.loc[20, "roll_sum_7"] == p1.loc[13:19, "quantity"].sum()   # strictly past days
    td = make_training_frame(grid)
    assert td[FEATURE_COLS].isna().sum().sum() == 0


def test_train_select_and_forecast(raw):
    grid = build_daily_grid(raw, "2026-09-30")
    result = train_and_select(grid)
    assert result.best_name in {r["model_name"] for r in result.results}
    assert len(result.results) >= 2
    for r in result.results:
        assert r["mae"] >= 0 and r["rmse"] >= r["mae"] - 1e-9
    fc = forecast_demand(result.artifact, grid, 30)
    assert len(fc) == 30 * 2 and (fc["predicted_quantity"] >= 0).all()
    assert fc["date"].min() == pd.Timestamp("2026-10-01")
    means = fc.groupby("product_id")["predicted_quantity"].mean()
    assert 6 < means[1] < 16 and 1 < means[2] < 6                 # tracks the true demand level


def test_train_rejects_small_history():
    tiny = build_daily_grid(pd.DataFrame({"date": pd.date_range("2026-01-01", periods=10),
                                          "product_id": 1, "quantity": 2, "discount": 0, "price": 1.0}),
                            "2026-01-10")
    with pytest.raises(ValueError):
        train_and_select(tiny)


def test_metrics():
    assert rmse([1, 2, 3], [1, 2, 3]) == 0
    assert mape([0, 10], [5, 5]) == 50.0                          # zero-actual days ignored


def test_recommendation_logic():
    fc = [10.0] * 90
    out = compute_recommendation(stock=20, on_order=0, minimum_stock=10, lead_time_days=5,
                                 daily_forecast=fc, daily_std=3, planning_days=30)
    assert out["demand_lead_time"] == 50 and out["status"] == "urgent"
    assert out["reorder_point"] > 50
    assert out["suggested_order_qty"] >= 300 + out["safety_stock"] - 20 - 1
    covered = compute_recommendation(stock=20, on_order=500, minimum_stock=10, lead_time_days=5,
                                     daily_forecast=fc, daily_std=3, planning_days=30)
    assert covered["suggested_order_qty"] == 0 or covered["status"] != "ok"
    assert compute_recommendation(stock=0, on_order=0, minimum_stock=5, lead_time_days=3,
                                  daily_forecast=fc, daily_std=0, planning_days=30)["status"] == "out_of_stock"
    over = compute_recommendation(stock=5000, on_order=0, minimum_stock=10, lead_time_days=5,
                                  daily_forecast=fc, daily_std=2, planning_days=30)
    assert over["status"] == "overstock" and over["suggested_order_qty"] == 0

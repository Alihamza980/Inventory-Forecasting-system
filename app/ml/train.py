"""Model training, comparison and selection."""
from dataclasses import dataclass
from datetime import datetime

import joblib
import numpy as np
import pandas as pd

from app.ml.config import (ARTIFACT_PATH, MIN_TOTAL_DAYS, MIN_TRAIN_ROWS, SAVED_MODELS_DIR,
                           TEST_DAYS)
from app.ml.evaluate import chronological_split, evaluate
from app.ml.features import FEATURE_COLS, make_training_frame
from app.ml.models import get_candidate_models
from app.ml.predict import forecast_demand

BACKTEST_HORIZON = 30


def recursive_backtest(model, grid: pd.DataFrame, cutoff, horizon: int) -> dict | None:
    """Forecast `horizon` days after `cutoff` WITHOUT seeing actuals, compare to truth.

    This mimics real use (multi-step forecasting) and is used to select the model.
    """
    history = grid[grid["date"] <= cutoff]
    truth = grid[(grid["date"] > cutoff) & (grid["date"] <= cutoff + pd.Timedelta(days=horizon))]
    if history.empty or truth.empty:
        return None
    art = {"model": model, "feature_cols": FEATURE_COLS}
    fc = forecast_demand(art, history, horizon)
    merged = truth.merge(fc, on=["date", "product_id"], how="inner")
    if merged.empty:
        return None
    return evaluate(merged["quantity"], merged["predicted_quantity"])


@dataclass
class TrainResult:
    results: list[dict]
    best_name: str
    artifact: dict


def train_and_select(grid: pd.DataFrame, test_days: int = TEST_DAYS) -> TrainResult:
    """Train all candidate models, compare on a chronological hold-out, refit the best."""
    if grid.empty:
        raise ValueError("No sales history found. Record or import sales data first.")
    span = (grid["date"].max() - grid["date"].min()).days + 1
    if span < MIN_TOTAL_DAYS:
        raise ValueError(f"At least {MIN_TOTAL_DAYS} days of sales history are required "
                         f"(found {span}).")

    data = make_training_frame(grid)
    if len(data) < MIN_TRAIN_ROWS:
        raise ValueError(f"Not enough training rows ({len(data)}); need at least {MIN_TRAIN_ROWS}.")

    test_days = min(test_days, max(14, int(span * 0.2)))
    train, test = chronological_split(data, test_days)
    if train.empty or test.empty:
        raise ValueError("Could not create a chronological train/test split.")

    X_train, y_train = train[FEATURE_COLS], train["quantity"]
    X_test, y_test = test[FEATURE_COLS], test["quantity"]

    cutoff = train["date"].max()
    horizon = min(BACKTEST_HORIZON, test_days)

    results, importance = [], []
    for name, model in get_candidate_models().items():
        model.fit(X_train, y_train)
        # (a) one-step-ahead error on the hold-out set (uses true lags)
        pred = np.clip(model.predict(X_test), 0, None)
        onestep = evaluate(y_test, pred)
        # (b) multi-step recursive backtest (what the forecasting page really does)
        multi = recursive_backtest(model, grid, cutoff, horizon) or onestep
        results.append({
            "model_name": name, **multi,
            "onestep_mae": onestep["mae"], "onestep_rmse": onestep["rmse"],
            "onestep_mape": onestep["mape"], "backtest_days": horizon,
            "train_rows": int(len(train)), "test_rows": int(len(test))})
        if name == "Random Forest":
            imp = sorted(zip(FEATURE_COLS, model.feature_importances_), key=lambda x: -x[1])
            importance = [{"feature": f, "importance": round(float(v), 4)} for f, v in imp[:10]]

    best = min(results, key=lambda r: (r["rmse"], r["mae"]))
    # Refit the winner on ALL available data before saving
    final_model = get_candidate_models()[best["model_name"]]
    final_model.fit(data[FEATURE_COLS], data["quantity"])

    artifact = {
        "model": final_model,
        "model_name": best["model_name"],
        "feature_cols": FEATURE_COLS,
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "train_end_date": str(grid["date"].max().date()),
        "test_days": test_days,
        "metrics": {k: best[k] for k in ("mae", "rmse", "mape")},
        "all_metrics": results,
        "feature_importance": importance,
        "n_products": int(grid["product_id"].nunique()),
    }
    return TrainResult(results=results, best_name=best["model_name"], artifact=artifact)


def save_artifact(artifact: dict) -> str:
    SAVED_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, ARTIFACT_PATH)
    return str(ARTIFACT_PATH)

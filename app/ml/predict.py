"""Loading the trained model and recursive multi-step forecasting (Section 11.6)."""
import numpy as np
import pandas as pd
import joblib

from app.ml.config import ARTIFACT_PATH, HISTORY_WINDOW
from app.ml.features import add_features

_cache: dict = {"mtime": None, "artifact": None}


def load_artifact() -> dict | None:
    """Load the saved model (cached; reloads automatically if the file changes)."""
    if not ARTIFACT_PATH.exists():
        _cache.update(mtime=None, artifact=None)
        return None
    mtime = ARTIFACT_PATH.stat().st_mtime
    if _cache["mtime"] != mtime:
        _cache["artifact"] = joblib.load(ARTIFACT_PATH)
        _cache["mtime"] = mtime
    return _cache["artifact"]


def clear_cache() -> None:
    _cache.update(mtime=None, artifact=None)


def forecast_demand(artifact: dict, grid: pd.DataFrame, horizon: int) -> pd.DataFrame:
    """Predict daily demand for `horizon` days after the last date in `grid`.

    Recursive strategy: each predicted day is appended to the history so the next
    day's lag / rolling features can use it. Future discount = recent average discount,
    future price = last known price.
    Returns columns: date, product_id, predicted_quantity.
    """
    model, cols = artifact["model"], artifact["feature_cols"]
    last_date = grid["date"].max()

    work = (grid.sort_values(["product_id", "date"])
                .groupby("product_id", group_keys=False).tail(HISTORY_WINDOW)
                .reset_index(drop=True))
    pids = work["product_id"].unique()
    recent_disc = work.groupby("product_id")["discount"].apply(lambda s: s.tail(30).mean())
    last_price = work.groupby("product_id")["price"].last()
    caps = (work.groupby("product_id")["quantity"].max() * 2).clip(lower=1.0)

    out = []
    for step in range(1, horizon + 1):
        day = last_date + pd.Timedelta(days=step)
        new = pd.DataFrame({
            "date": day, "product_id": pids, "quantity": np.nan,
            "discount": recent_disc.reindex(pids).fillna(0).values,
            "price": last_price.reindex(pids).values,
        })
        work = pd.concat([work, new], ignore_index=True)
        work = (work.sort_values(["product_id", "date"], kind="stable")
                    .groupby("product_id", group_keys=False).tail(HISTORY_WINDOW)
                    .reset_index(drop=True))
        feats = add_features(work)
        rows = feats[feats["date"] == day]
        pred = np.clip(model.predict(rows[cols].fillna(0)), 0, None)
        # Sanity cap: never forecast above 2x the product's recent peak (guards against drift)
        pred = np.minimum(pred, caps.reindex(rows["product_id"]).values)
        work.loc[rows.index, "quantity"] = pred
        out.append(pd.DataFrame({"date": day, "product_id": rows["product_id"].values,
                                 "predicted_quantity": np.round(pred, 2)}))
    return pd.concat(out, ignore_index=True)

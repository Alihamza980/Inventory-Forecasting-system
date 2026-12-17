"""Feature engineering (Section 11.3). Shared by training and prediction."""
import numpy as np
import pandas as pd

FEATURE_COLS = [
    "product_id", "day_of_week", "month", "day_of_month", "week_of_year", "is_weekend",
    "month_sin", "month_cos",
    "lag_1", "lag_7", "lag_14",
    "roll_mean_7", "roll_mean_30", "roll_sum_7", "roll_sum_30",
    "discount", "price",
]


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add calendar, lag, rolling and seasonal features.

    Input must be sorted by (product_id, date) with a contiguous daily index per product.
    Rolling/lag features only use PAST days (shifted by one), so there is no data leakage.
    """
    out = df.copy()
    d = out["date"]
    out["day_of_week"] = d.dt.dayofweek
    out["month"] = d.dt.month
    out["day_of_month"] = d.dt.day
    out["week_of_year"] = d.dt.isocalendar().week.astype(int)
    out["is_weekend"] = (out["day_of_week"] >= 5).astype(int)
    out["month_sin"] = np.sin(2 * np.pi * out["month"] / 12)
    out["month_cos"] = np.cos(2 * np.pi * out["month"] / 12)

    qty = out.groupby("product_id")["quantity"]
    out["lag_1"] = qty.shift(1)
    out["lag_7"] = qty.shift(7)
    out["lag_14"] = qty.shift(14)

    past = qty.shift(1)
    by_pid = past.groupby(out["product_id"])
    out["roll_mean_7"] = by_pid.transform(lambda s: s.rolling(7, min_periods=1).mean())
    out["roll_mean_30"] = by_pid.transform(lambda s: s.rolling(30, min_periods=1).mean())
    out["roll_sum_7"] = by_pid.transform(lambda s: s.rolling(7, min_periods=1).sum())
    out["roll_sum_30"] = by_pid.transform(lambda s: s.rolling(30, min_periods=1).sum())
    return out


def make_training_frame(grid: pd.DataFrame) -> pd.DataFrame:
    """Feature frame with warm-up rows (no lag history yet) removed."""
    feats = add_features(grid)
    return feats.dropna(subset=FEATURE_COLS).reset_index(drop=True)

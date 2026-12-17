"""Candidate regression models (Section 11.4)."""
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.ml.config import RANDOM_STATE


def get_candidate_models() -> dict:
    """Return {name: unfitted estimator}. XGBoost is included only if installed."""
    models = {
        # Baseline: product one-hot encoded + scaled numeric features
        "Linear Regression": Pipeline([
            ("prep", ColumnTransformer(
                [("pid", OneHotEncoder(handle_unknown="ignore"), ["product_id"])],
                remainder=StandardScaler(), sparse_threshold=0.0)),
            ("model", LinearRegression()),
        ]),
        "Random Forest": RandomForestRegressor(
            n_estimators=200, max_depth=14, min_samples_leaf=3,
            n_jobs=-1, random_state=RANDOM_STATE),
    }
    try:  # optional
        from xgboost import XGBRegressor
        models["XGBoost"] = XGBRegressor(
            n_estimators=300, learning_rate=0.05, max_depth=5, subsample=0.9,
            random_state=RANDOM_STATE, n_jobs=-1)
    except Exception:  # xgboost not installed - skip silently
        pass
    return models

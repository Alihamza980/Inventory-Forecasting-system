"""K-Means product segmentation by sales behaviour (Section 11.4, optional algorithm 4)."""
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

from app.ml.config import RANDOM_STATE

LABELS_3 = ["Slow-moving", "Medium demand", "High demand"]


def segment_products(grid: pd.DataFrame, days: int = 90) -> pd.DataFrame:
    """Cluster products by average daily demand, variability and trend.

    Returns product_id, avg_daily_demand, demand_std, cv, segment.
    """
    if grid.empty:
        return pd.DataFrame(columns=["product_id", "avg_daily_demand", "demand_std", "cv", "segment"])
    cutoff = grid["date"].max() - pd.Timedelta(days=days - 1)
    recent = grid[grid["date"] >= cutoff]
    stats = recent.groupby("product_id")["quantity"].agg(avg_daily_demand="mean", demand_std="std").fillna(0)
    stats["cv"] = np.where(stats["avg_daily_demand"] > 0, stats["demand_std"] / stats["avg_daily_demand"], 0)
    stats = stats.reset_index()

    k = min(3, len(stats))
    if k < 2:
        stats["segment"] = "High demand"
        return stats
    X = StandardScaler().fit_transform(stats[["avg_daily_demand", "demand_std", "cv"]])
    km = KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE).fit(X)
    stats["cluster"] = km.labels_
    # Rank clusters by mean demand: lowest -> Slow-moving, highest -> High demand
    order = stats.groupby("cluster")["avg_daily_demand"].mean().sort_values().index.tolist()
    names = LABELS_3 if k == 3 else ["Slow-moving", "High demand"]
    stats["segment"] = stats["cluster"].map({c: names[i] for i, c in enumerate(order)})
    return stats.drop(columns="cluster")

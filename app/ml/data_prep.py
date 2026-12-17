"""Data cleaning and construction of the continuous daily sales grid (Section 11.2)."""
import numpy as np
import pandas as pd

RAW_COLUMNS = ["date", "product_id", "quantity", "discount", "price"]


def clean_raw(raw: pd.DataFrame) -> pd.DataFrame:
    """Steps 1-4 of preprocessing: missing values, duplicates, dates, invalid values."""
    df = raw.copy()
    for col in RAW_COLUMNS:
        if col not in df.columns:
            raise ValueError(f"Missing required column: {col}")
    df = df[RAW_COLUMNS]
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
    for col in ("product_id", "quantity", "discount", "price"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["date", "product_id", "quantity"])      # unusable rows
    df["discount"] = df["discount"].fillna(0).clip(0, 100)          # missing -> 0, clip
    df = df[df["quantity"] >= 0]                                    # invalid values
    df["product_id"] = df["product_id"].astype(int)
    df = df.drop_duplicates()                                       # exact duplicates
    return df.reset_index(drop=True)


def build_daily_grid(raw: pd.DataFrame, end_date) -> pd.DataFrame:
    """Aggregate by product/day and fill days without sales with zero demand.

    Each product's series starts at its first recorded sale and runs to `end_date`.
    Returns columns: date, product_id, quantity, discount, price (sorted).
    """
    df = clean_raw(raw)
    if df.empty:
        return pd.DataFrame(columns=RAW_COLUMNS)
    end = pd.Timestamp(end_date).normalize()

    # Aggregate duplicates of (product, day): sum quantity, mean discount / price
    daily = (
        df.groupby(["product_id", "date"], as_index=False)
        .agg(quantity=("quantity", "sum"), discount=("discount", "mean"), price=("price", "mean"))
    )

    frames = []
    for pid, g in daily.groupby("product_id"):
        start = g["date"].min()
        if start > end:
            continue
        idx = pd.date_range(start, end, freq="D", name="date")
        full = g.drop(columns="product_id").set_index("date").reindex(idx)
        full["quantity"] = full["quantity"].fillna(0.0)
        full["discount"] = full["discount"].fillna(0.0)
        full["price"] = full["price"].ffill().bfill()
        full.insert(0, "product_id", int(pid))
        frames.append(full.reset_index())
    if not frames:
        return pd.DataFrame(columns=RAW_COLUMNS)
    grid = pd.concat(frames, ignore_index=True)
    grid = grid.sort_values(["product_id", "date"], kind="stable").reset_index(drop=True)
    grid["price"] = grid["price"].astype(float)
    return grid[RAW_COLUMNS]

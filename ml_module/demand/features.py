"""Leakage-safe forecasting features.

The SAME function builds features for training rows and for the prediction
row, so there is no train/serve skew. Every history feature for date ``d`` is
computed only from quantities on dates strictly before ``d``.

History features
  lag_1         demand on the previous operating day
  lag_7         demand exactly 7 calendar days earlier (same weekday last week)
  lag_14        demand exactly 14 calendar days earlier
  roll_mean_7   mean of the previous 7 operating days
  roll_mean_14  mean of the previous 14 operating days
  roll_std_7    std-dev of the previous 7 operating days
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CALENDAR_FEATURES = ["day_of_week", "day_of_month", "month", "day_of_year", "is_weekend"]
HISTORY_FEATURES = ["lag_1", "lag_7", "lag_14", "roll_mean_7", "roll_mean_14", "roll_std_7"]
NUMERIC_FEATURES = CALENDAR_FEATURES + HISTORY_FEATURES
CATEGORICAL_FEATURES = ["food_item_name", "food_category"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
TARGET = "quantity"


def add_calendar_features(df: pd.DataFrame) -> pd.DataFrame:
    d = df["date"]
    df["day_of_week"] = d.dt.dayofweek
    df["day_of_month"] = d.dt.day
    df["month"] = d.dt.month
    df["day_of_year"] = d.dt.dayofyear
    df["is_weekend"] = (d.dt.dayofweek >= 5).astype(int)
    return df


def add_history_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["food_item_id", "date"]).reset_index(drop=True)
    g = df.groupby("food_item_id")["quantity"]
    past = g.shift(1)  # strictly-before-today values -> no leakage
    df["lag_1"] = past
    past_g = past.groupby(df["food_item_id"])
    df["roll_mean_7"] = past_g.transform(lambda s: s.rolling(7, min_periods=7).mean())
    df["roll_mean_14"] = past_g.transform(lambda s: s.rolling(14, min_periods=14).mean())
    df["roll_std_7"] = past_g.transform(lambda s: s.rolling(7, min_periods=7).std())

    # calendar-day lags via self-merge (robust to closed days / gaps)
    base = df[["food_item_id", "date", "quantity"]]
    for k in (7, 14):
        shifted = base.assign(date=base["date"] + pd.Timedelta(days=k)).rename(columns={"quantity": f"lag_{k}"})
        df = df.merge(shifted, on=["food_item_id", "date"], how="left")
    return df


def build_features(daily: pd.DataFrame) -> pd.DataFrame:
    """Features for every (date, item) row of a daily demand table."""
    df = daily.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = add_history_features(df)
    df = add_calendar_features(df)
    return df.sort_values(["date", "food_item_id"]).reset_index(drop=True)


def training_frame(daily: pd.DataFrame) -> pd.DataFrame:
    """Rows usable for training: known target and complete history features."""
    df = build_features(daily)
    df = df.dropna(subset=HISTORY_FEATURES + [TARGET])
    return df.reset_index(drop=True)


def build_features_for_date(daily: pd.DataFrame, target_date) -> pd.DataFrame:
    """One feature row per item for ``target_date`` using only earlier data.

    Any rows on/after ``target_date`` in ``daily`` are discarded first, so a
    caller cannot accidentally leak the answer into the features.
    """
    target_date = pd.Timestamp(target_date).normalize()
    hist = daily[pd.to_datetime(daily["date"]) < target_date].copy()
    if hist.empty:
        return pd.DataFrame(columns=["date", "food_item_id"] + FEATURES)
    items = hist.drop_duplicates("food_item_id")[["food_item_id", "food_item_name", "food_category"]]
    future = items.assign(date=target_date, quantity=np.nan)
    feats = build_features(pd.concat([hist, future], ignore_index=True))
    return feats[feats["date"] == target_date].reset_index(drop=True)

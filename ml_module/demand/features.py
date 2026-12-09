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

Academic-calendar features (known in advance -> no leakage)
  is_semester_break    1 if the date is inside a semester break
  is_exam_period       1 if the date is inside an exam period
  break_share_last_7   share of the previous 7 operating days that were break days
  exam_share_last_7    share of the previous 7 operating days that were exam days
The two "share" features tell the model when it is at the START or END of a
break/exam period, i.e. when the recent averages are about to be misleading.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from demand import academic_calendar

CALENDAR_FEATURES = ["day_of_week", "day_of_month", "month", "day_of_year", "is_weekend"]
HISTORY_FEATURES = ["lag_1", "lag_7", "lag_14", "roll_mean_7", "roll_mean_14", "roll_std_7"]
ACADEMIC_FEATURES = ["is_semester_break", "is_exam_period", "break_share_last_7", "exam_share_last_7"]
NUMERIC_FEATURES = CALENDAR_FEATURES + ACADEMIC_FEATURES + HISTORY_FEATURES
CATEGORICAL_FEATURES = ["menu_item_id", "category"]  # menu_item_id = unique item identity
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
    df = df.sort_values(["menu_item_id", "date"]).reset_index(drop=True)
    g = df.groupby("menu_item_id")["quantity"]
    past = g.shift(1)  # strictly-before-today values -> no leakage
    df["lag_1"] = past
    past_g = past.groupby(df["menu_item_id"])
    df["roll_mean_7"] = past_g.transform(lambda s: s.rolling(7, min_periods=7).mean())
    df["roll_mean_14"] = past_g.transform(lambda s: s.rolling(14, min_periods=14).mean())
    df["roll_std_7"] = past_g.transform(lambda s: s.rolling(7, min_periods=7).std())

    # Calendar-day lags: demand k days earlier. If that day was closed (e.g. a
    # holiday), use the latest open day before it instead of leaving a gap.
    base = (df[["menu_item_id", "date", "quantity"]].dropna(subset=["quantity"])
              .sort_values("date"))
    for k in (7, 14):
        probe = df[["menu_item_id", "date"]].assign(_ref=df["date"] - pd.Timedelta(days=k))
        probe = probe.reset_index().sort_values("_ref")
        hit = pd.merge_asof(probe, base.rename(columns={"date": "_ref", "quantity": f"lag_{k}"}),
                            on="_ref", by="menu_item_id", direction="backward",
                            tolerance=pd.Timedelta(days=6))
        df[f"lag_{k}"] = hit.set_index("index")[f"lag_{k}"].reindex(df.index)
    return df


def add_academic_features(df: pd.DataFrame, cal=None) -> pd.DataFrame:
    df = df.sort_values(["menu_item_id", "date"]).reset_index(drop=True)
    flags = academic_calendar.period_flags(df["date"], cal)
    df["is_semester_break"] = flags["is_semester_break"].to_numpy()
    df["is_exam_period"] = flags["is_exam_period"].to_numpy()
    for col, out in (("is_semester_break", "break_share_last_7"), ("is_exam_period", "exam_share_last_7")):
        past = df.groupby("menu_item_id")[col].shift(1)
        df[out] = past.groupby(df["menu_item_id"]).transform(
            lambda s: s.rolling(7, min_periods=1).mean()).fillna(0.0)
    return df


def build_features(daily: pd.DataFrame, cal=None) -> pd.DataFrame:
    """Features for every (date, item) row of a daily demand table."""
    df = daily.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = add_history_features(df)
    df = add_academic_features(df, cal)
    df = add_calendar_features(df)
    return df.sort_values(["date", "menu_item_id"]).reset_index(drop=True)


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
        return pd.DataFrame(columns=["date", "menu_item_id"] + FEATURES)
    items = hist.drop_duplicates("menu_item_id")[["menu_item_id", "item_name", "category"]]
    future = items.assign(date=target_date, quantity=np.nan)
    feats = build_features(pd.concat([hist, future], ignore_index=True))
    return feats[feats["date"] == target_date].reset_index(drop=True)

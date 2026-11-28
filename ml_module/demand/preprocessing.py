"""Cleaning, validation and daily aggregation of raw order lines.

Pipeline:  load -> validate -> clean -> keep fulfilled orders -> aggregate per
(date, item) -> continuous operating-day time series.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Union

import numpy as np
import pandas as pd

from demand import academic_calendar, config

OrdersSource = Union[str, Path, pd.DataFrame]
OUTLIER_LINE_QTY = 20  # an order line above this is flagged (not removed)


class DataValidationError(ValueError):
    """Raised when the input data does not follow the agreed schema."""


def load_orders(source: OrdersSource) -> pd.DataFrame:
    """Load order lines from a CSV path or an existing DataFrame (copied)."""
    if isinstance(source, pd.DataFrame):
        return source.copy()
    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(f"Order data not found: {path}")
    return pd.read_csv(path)


def validate_columns(df: pd.DataFrame) -> None:
    missing = [c for c in config.REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise DataValidationError(f"Missing required columns: {missing}")
    if df.empty:
        raise DataValidationError("Order data is empty")


def is_synthetic(df: pd.DataFrame) -> bool:
    return "data_source" in df.columns and df["data_source"].astype(str).str.upper().eq("SYNTHETIC").any()


def clean_orders(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Return (clean fulfilled order lines, summary of what was removed)."""
    validate_columns(df)
    df = df.copy()
    summary: dict = {"rows_in": int(len(df))}

    # --- dates
    df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce").dt.normalize()
    bad_dates = df["order_date"].isna()
    summary["invalid_dates_removed"] = int(bad_dates.sum())
    df = df[~bad_dates]

    # --- item id must exist
    df["food_item_id"] = pd.to_numeric(df["food_item_id"], errors="coerce")
    missing_item = df["food_item_id"].isna()
    summary["missing_item_removed"] = int(missing_item.sum())
    df = df[~missing_item]
    df["food_item_id"] = df["food_item_id"].astype(int)

    # --- fill recoverable fields from catalogue / other rows of the same item
    summary["missing_values_filled"] = {
        "food_item_name": int(df["food_item_name"].isna().sum()),
        "food_category": int(df["food_category"].isna().sum()),
        "unit_price": int(df["unit_price"].isna().sum()),
    }
    cat = config.ITEM_CATALOGUE
    for col, key in (("food_item_name", "name"), ("food_category", "category"), ("unit_price", "price")):
        known = df.dropna(subset=[col]).groupby("food_item_id")[col].agg(lambda s: s.mode().iloc[0])
        fill = df["food_item_id"].map(known)
        fill = fill.fillna(df["food_item_id"].map(lambda i: cat.get(i, {}).get(key)))
        df[col] = df[col].fillna(fill)
    df["food_item_name"] = df["food_item_name"].fillna(df["food_item_id"].map(lambda i: f"Item {i}"))
    df["food_category"] = df["food_category"].fillna("Unknown")

    # --- duplicates (exact copies, then same order_id + item)
    exact_dups = df.duplicated()
    summary["exact_duplicates_removed"] = int(exact_dups.sum())
    df = df[~exact_dups]
    key_dups = df.duplicated(subset=["order_id", "food_item_id"], keep="first")
    summary["order_item_duplicates_removed"] = int(key_dups.sum())
    df = df[~key_dups]

    # --- quantity
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    missing_qty = df["quantity"].isna()
    summary["missing_quantity_removed"] = int(missing_qty.sum())
    df = df[~missing_qty]
    invalid_qty = (df["quantity"] <= 0) | (df["quantity"] % 1 != 0)
    summary["invalid_quantity_removed"] = int(invalid_qty.sum())
    df = df[~invalid_qty]
    df["quantity"] = df["quantity"].astype(int)
    summary["outlier_lines_flagged"] = int((df["quantity"] > OUTLIER_LINE_QTY).sum())
    df["total_price"] = df["unit_price"] * df["quantity"]

    # --- keep fulfilled demand only (cancelled / pending are NOT demand)
    status = df["order_status"].astype(str).str.strip().str.lower()
    summary["status_counts"] = {k: int(v) for k, v in status.value_counts().items()}
    fulfilled = status.isin(config.FULFILLED_STATUSES)
    summary["non_fulfilled_removed"] = int((~fulfilled).sum())
    df = df[fulfilled].copy()
    df["order_status"] = "completed"

    if df.empty:
        raise DataValidationError("No valid fulfilled orders left after cleaning")

    summary["rows_out"] = int(len(df))
    summary["orders_out"] = int(df["order_id"].nunique())
    summary["date_range"] = [df["order_date"].min().strftime("%Y-%m-%d"),
                             df["order_date"].max().strftime("%Y-%m-%d")]
    summary["n_items"] = int(df["food_item_id"].nunique())
    return df.reset_index(drop=True), summary


def operating_days(start, end, observed_dates=None,
                   closed_weekdays=config.CLOSED_WEEKDAYS, holidays=None) -> pd.DatetimeIndex:
    """All days in [start, end] the canteen is open, plus any day with orders.

    Closed weekdays and calendar holidays are excluded, so they are never
    counted as "zero demand" days.
    """
    holidays = academic_calendar.holiday_dates() if holidays is None else pd.DatetimeIndex(holidays)
    days = pd.date_range(start, end, freq="D")
    days = days[~days.dayofweek.isin(list(closed_weekdays)) & ~days.isin(holidays)]
    if observed_dates is not None:
        days = days.union(pd.DatetimeIndex(observed_dates).unique())
    return days.sort_values()


def aggregate_daily(clean: pd.DataFrame, assume_complete: bool = config.ASSUME_COMPLETE_PERIOD,
                    closed_weekdays=config.CLOSED_WEEKDAYS) -> pd.DataFrame:
    """Daily fulfilled quantity per item on a continuous operating-day index.

    * Each item's series starts at its first sale (items launched later are not
      back-filled with zeros) and ends at the last date in the data.
    * If ``assume_complete`` is True a missing operating day means 0 sold;
      otherwise it is left as NaN (unknown) and never treated as zero.
    """
    daily = (clean.groupby(["order_date", "food_item_id"], as_index=False)["quantity"].sum()
                  .rename(columns={"order_date": "date"}))
    meta = (clean.groupby("food_item_id")
                 .agg(food_item_name=("food_item_name", lambda s: s.mode().iloc[0]),
                      food_category=("food_category", lambda s: s.mode().iloc[0])))
    end = daily["date"].max()
    all_days = operating_days(daily["date"].min(), end, daily["date"], closed_weekdays)

    frames = []
    for item_id, grp in daily.groupby("food_item_id"):
        idx = all_days[all_days >= grp["date"].min()]
        s = grp.set_index("date")["quantity"].reindex(idx)
        if assume_complete:
            s = s.fillna(0)
        f = s.rename("quantity").rename_axis("date").reset_index()
        f["food_item_id"] = item_id
        frames.append(f)
    out = pd.concat(frames, ignore_index=True)
    out = out.join(meta, on="food_item_id")
    out = out[["date", "food_item_id", "food_item_name", "food_category", "quantity"]]
    return out.sort_values(["date", "food_item_id"]).reset_index(drop=True)


def preprocess(source: OrdersSource, assume_complete: bool = config.ASSUME_COMPLETE_PERIOD,
               ) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Full preprocessing. Returns (clean order lines, daily series, summary)."""
    raw = load_orders(source)
    synthetic = is_synthetic(raw)
    clean, summary = clean_orders(raw)
    daily = aggregate_daily(clean, assume_complete=assume_complete)
    summary["data_is_synthetic"] = bool(synthetic)
    summary["assume_complete_period"] = bool(assume_complete)
    summary["operating_days"] = int(daily["date"].nunique())
    summary["daily_rows"] = int(len(daily))
    summary["zero_demand_days_filled"] = int((daily["quantity"] == 0).sum()) if assume_complete else 0
    summary["unknown_demand_days"] = int(daily["quantity"].isna().sum())
    return clean, daily, summary


def save_summary(summary: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2, default=_json_default))


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (pd.Timestamp,)):
        return o.strftime("%Y-%m-%d")
    raise TypeError(f"Not JSON serialisable: {type(o)}")

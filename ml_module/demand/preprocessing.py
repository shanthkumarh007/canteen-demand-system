"""Cleaning, validation and daily aggregation of order lines from MongoDB.

Input: one row per order line, i.e. `order_items` joined with its parent
`orders` document (build it with demand.mongo_input.build_orders_dataframe).
Optional: the `menu_items` catalogue (demand.mongo_input.normalize_menu).

Pipeline: validate -> local dates -> drop incomplete current day -> fill names
from menu -> remove duplicates / invalid quantities -> exclude cancelled ->
sum per (day, menu_item_id) -> continuous operating-day time series.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, Union

import numpy as np
import pandas as pd

from demand import academic_calendar, config
from demand.mongo_input import DataValidationError, id_to_str, load_collections, normalize_menu

OrdersSource = Union[str, Path, pd.DataFrame]
OUTLIER_LINE_QTY = 20  # an order line above this is flagged (not removed)

__all__ = ["DataValidationError", "OrdersSource", "load_orders", "clean_orders", "aggregate_daily",
           "operating_days", "preprocess", "save_summary", "local_dates", "today_local",
           "first_incomplete_day"]


def load_orders(source: OrdersSource) -> tuple[pd.DataFrame, Optional[pd.DataFrame]]:
    """Return (order lines, menu or None).

    ``source`` may be the order-line DataFrame itself, a folder holding
    orders.csv / order_items.csv / menu_items.csv, or a CSV of order lines.
    """
    if isinstance(source, pd.DataFrame):
        return source.copy(), None
    path = Path(source)
    if path.is_dir():
        return load_collections(path)
    if not path.exists():
        raise FileNotFoundError(f"Order data not found: {path}")
    return pd.read_csv(path), None


def today_local() -> pd.Timestamp:
    return now_local().normalize()


def now_local() -> pd.Timestamp:
    return pd.Timestamp.now(tz=config.LOCAL_TIMEZONE).tz_localize(None)


def _as_of_moment(as_of=None) -> pd.Timestamp:
    """``as_of`` as a naive local timestamp (default: now). Tz-aware values are converted."""
    if as_of is None:
        return now_local()
    ts = pd.Timestamp(as_of)
    if ts.tzinfo is not None:
        ts = ts.tz_convert(config.LOCAL_TIMEZONE).tz_localize(None)
    return ts


def first_incomplete_day(as_of=None) -> pd.Timestamp:
    """First local day whose orders are NOT used: today before closing time, tomorrow after it.

    A bare date (``"2026-07-01"``) means midnight, so that whole day is excluded.
    """
    moment = _as_of_moment(as_of)
    day = moment.normalize()
    closing = pd.Timedelta(config.CLOSING_TIME + ":00")
    return day + pd.Timedelta(days=1) if moment - day >= closing else day


def local_dates(created_at: pd.Series) -> pd.Series:
    """MongoDB `created_at` (datetime / ISO string, UTC or tz-aware) -> local timestamp.

    Naive values are assumed to be in config.NAIVE_DATETIME_TZ (UTC, as PyMongo
    returns them) and converted to config.LOCAL_TIMEZONE, so an order at
    00:30 IST lands on the right day.
    """
    if isinstance(created_at.dtype, pd.DatetimeTZDtype):
        parsed = created_at
    else:
        try:
            parsed = pd.to_datetime(created_at, errors="coerce")
        except (ValueError, TypeError):
            parsed = None
        if parsed is None or parsed.dtype == object:
            # mixed offsets / mixed naive+aware values: naive ones are read as UTC here
            parsed = pd.to_datetime(created_at, errors="coerce", utc=True, format="mixed")
    if getattr(parsed.dt, "tz", None) is None:
        parsed = parsed.dt.tz_localize(config.NAIVE_DATETIME_TZ, ambiguous="NaT", nonexistent="NaT")
    return parsed.dt.tz_convert(config.LOCAL_TIMEZONE).dt.tz_localize(None)


def is_synthetic(df: pd.DataFrame) -> bool:
    return "data_source" in df.columns and df["data_source"].astype(str).str.upper().eq("SYNTHETIC").any()


def _fill_from(df: pd.DataFrame, col: str, mapping: pd.Series) -> None:
    df[col] = df["menu_item_id"].map(mapping).where(lambda s: s.notna(), df[col])


def clean_orders(df: pd.DataFrame, menu: Optional[pd.DataFrame] = None,
                 as_of=None) -> tuple[pd.DataFrame, dict]:
    """Return (clean demand order lines, summary of what was removed).

    ``as_of``: the moment the data was read (default: now, local time). Orders
    on that day or later are dropped, because the day is not finished yet;
    after config.CLOSING_TIME the day counts as finished and is kept.
    """
    missing = [c for c in config.REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise DataValidationError(f"Order DataFrame is missing required columns: {missing}. "
                                  "Build it with demand.mongo_input.build_orders_dataframe().")
    if df.empty:
        raise DataValidationError("Order data is empty")
    df = df.copy()
    summary: dict = {"rows_in": int(len(df))}
    for col in ("order_id", "menu_item_id", "order_item_id"):
        if col in df.columns:
            df[col] = id_to_str(df[col])

    # --- lines whose parent order was not found (no status and no created_at)
    orphan = df["status"].isna() & df["created_at"].isna()
    summary["orphan_lines_removed"] = int(orphan.sum())
    df = df[~orphan]

    # --- dates: local canteen day
    df["created_at"] = local_dates(df["created_at"])
    bad_dates = df["created_at"].isna()
    summary["invalid_dates_removed"] = int(bad_dates.sum())
    df = df[~bad_dates]
    df["order_date"] = df["created_at"].dt.normalize()

    # --- incomplete current day (and any future-dated rows)
    cutoff = first_incomplete_day(as_of)
    incomplete = df["order_date"] >= cutoff
    summary["incomplete_day_rows_removed"] = int(incomplete.sum())
    summary["as_of_date"] = _as_of_moment(as_of).strftime("%Y-%m-%d")
    summary["complete_through_date"] = (cutoff - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    df = df[~incomplete]

    # --- item id must exist
    no_item = df["menu_item_id"].isna()
    summary["missing_menu_item_id_removed"] = int(no_item.sum())
    df = df[~no_item]

    # --- names/categories: menu catalogue first, then the most common value in the data
    summary["missing_values_filled"] = {c: int(df[c].isna().sum()) for c in ("item_name", "category")}
    if menu is not None:
        m = menu.set_index("menu_item_id")
        _fill_from(df, "item_name", m["name"])
        _fill_from(df, "category", m["category"])
    for col in ("item_name", "category"):
        known = df.dropna(subset=[col]).groupby("menu_item_id")[col].agg(lambda s: s.mode().iloc[0])
        df[col] = df[col].fillna(df["menu_item_id"].map(known))
    df["item_name"] = df["item_name"].fillna("Item " + df["menu_item_id"].str[-6:])
    df["category"] = df["category"].fillna("Unknown")

    # --- duplicate records. The same item twice in one order is NOT a duplicate
    # (it is summed later); only the same order_items document twice is.
    if "order_item_id" in df.columns and df["order_item_id"].notna().any():
        dups = df["order_item_id"].notna() & df.duplicated(subset=["order_item_id"], keep="first")
    else:
        dups = df.duplicated(keep="first")
    summary["duplicate_records_removed"] = int(dups.sum())
    df = df[~dups]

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

    # --- demand = every non-cancelled order; unknown statuses are excluded and reported
    status = df["status"].astype(str).str.strip().str.lower()
    summary["status_counts"] = {k: int(v) for k, v in status.value_counts().items()}
    summary["cancelled_removed"] = int(status.isin(config.EXCLUDED_STATUSES).sum())
    unknown = ~status.isin(config.EXCLUDED_STATUSES | config.DEMAND_STATUSES)
    summary["unknown_status_removed"] = int(unknown.sum())
    df = df[status.isin(config.DEMAND_STATUSES)].copy()

    if df.empty:
        raise DataValidationError("No valid demand order lines left after cleaning")
    summary["rows_out"] = int(len(df))
    summary["orders_out"] = int(df["order_id"].nunique())
    summary["date_range"] = [df["order_date"].min().strftime("%Y-%m-%d"),
                             df["order_date"].max().strftime("%Y-%m-%d")]
    summary["n_items"] = int(df["menu_item_id"].nunique())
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


def aggregate_daily(clean: pd.DataFrame, menu: Optional[pd.DataFrame] = None,
                    assume_complete: bool = config.ASSUME_COMPLETE_PERIOD,
                    closed_weekdays=config.CLOSED_WEEKDAYS) -> pd.DataFrame:
    """Total quantity per (day, menu_item_id) on a continuous operating-day index.

    * Lines for the same item (also within one order) are summed.
    * Each item's series starts at its first sale (items launched later are
      not back-filled with zeros). It runs to the last date in the data for
      items on sale, and stops at the last sale for items the menu marks as
      unavailable (no trailing "zero demand" while it was not offered).
    * If ``assume_complete`` is True a missing operating day means 0 sold;
      otherwise it is left as NaN (unknown) and never treated as zero.
    """
    daily = (clean.groupby(["order_date", "menu_item_id"], as_index=False)["quantity"].sum()
                  .rename(columns={"order_date": "date"}))
    meta = (clean.sort_values("created_at").groupby("menu_item_id")
                 .agg(item_name=("item_name", "last"), category=("category", "last")))
    unavailable = set()
    if menu is not None:
        unavailable = set(menu.loc[~menu["is_available"], "menu_item_id"])
    end = daily["date"].max()
    all_days = operating_days(daily["date"].min(), end, daily["date"], closed_weekdays)

    frames = []
    for item_id, grp in daily.groupby("menu_item_id"):
        last = grp["date"].max() if item_id in unavailable else end
        idx = all_days[(all_days >= grp["date"].min()) & (all_days <= last)]
        s = grp.set_index("date")["quantity"].reindex(idx)
        if assume_complete:
            s = s.fillna(0)
        f = s.rename("quantity").rename_axis("date").reset_index()
        f["menu_item_id"] = item_id
        frames.append(f)
    out = pd.concat(frames, ignore_index=True).join(meta, on="menu_item_id")
    out = out[["date", "menu_item_id", "item_name", "category", "quantity"]]
    return out.sort_values(["date", "menu_item_id"]).reset_index(drop=True)


def preprocess(source: OrdersSource, menu=None, as_of=None,
               assume_complete: bool = config.ASSUME_COMPLETE_PERIOD,
               ) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Full preprocessing. Returns (clean order lines, daily series, summary).

    ``menu``: `menu_items` documents or a normalised menu DataFrame (optional;
    loaded automatically when ``source`` is a collections folder).
    """
    raw, folder_menu = load_orders(source)
    if menu is None:
        menu = folder_menu
    elif not {"menu_item_id", "is_available"} <= set(getattr(menu, "columns", [])):
        menu = normalize_menu(menu)
    clean, summary = clean_orders(raw, menu, as_of)
    daily = aggregate_daily(clean, menu, assume_complete=assume_complete)
    summary["data_is_synthetic"] = bool(is_synthetic(raw))
    summary["assume_complete_period"] = bool(assume_complete)
    summary["operating_days"] = int(daily["date"].nunique())
    summary["daily_rows"] = int(len(daily))
    summary["zero_demand_days_filled"] = int((daily["quantity"] == 0).sum()) if assume_complete else 0
    summary["unknown_demand_days"] = int(daily["quantity"].isna().sum())
    if menu is not None:
        summary["menu_items"] = int(len(menu))
        summary["menu_items_without_history"] = sorted(
            set(menu["menu_item_id"]) - set(daily["menu_item_id"]))
    summary["_menu"] = menu  # internal: passed on to prediction, removed before saving
    return clean, daily, summary


def save_summary(summary: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in summary.items() if not k.startswith("_")}
    path.write_text(json.dumps(clean, indent=2, default=_json_default))


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (pd.Timestamp,)):
        return o.strftime("%Y-%m-%d")
    raise TypeError(f"Not JSON serialisable: {type(o)}")

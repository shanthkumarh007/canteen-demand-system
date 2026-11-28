"""Generate a realistic **SYNTHETIC** canteen order dataset.

No real order history exists yet, so this script creates development and demo
data that follows the agreed order-line schema (see config.REQUIRED_COLUMNS).
Every row carries the column ``data_source = "SYNTHETIC"`` and the file is named
``synthetic_orders.csv`` so it is never confused with real data.

Patterns built in (so the models have something real to learn):
  * per-item base demand and weekday profile (Biryani peaks on Friday, ...)
  * lower Saturday demand, canteen closed on Sunday
  * semester breaks, exam periods and holidays (canteen closed) taken from
    data/academic_calendar.csv
  * seasonality (Juice up in summer, Tea/Coffee up in winter)
  * mild long-term trends (some items rising, Idli falling)
  * negative-binomial noise
  * ~5% cancelled orders and a few pending ones (NOT fulfilled demand)
  * deliberate dirty records to exercise the cleaning step

Run:  python -m demand.data_generator
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from demand import academic_calendar, config

START_DATE = "2025-06-02"
END_DATE = "2026-11-27"

BASE_DEMAND = {1: 80, 2: 55, 3: 35, 4: 45, 5: 35, 6: 30, 7: 120, 8: 70, 9: 30}

# Mon..Sat multipliers (Sunday is closed)
DEFAULT_WEEKDAY = [1.00, 1.00, 1.00, 1.05, 1.10, 0.60]
WEEKDAY_PROFILE = {
    4: [0.90, 0.95, 1.00, 1.05, 1.45, 0.65],   # Biryani: Friday special
    5: [0.95, 1.00, 1.00, 1.05, 1.20, 0.65],   # Fried Rice
    7: [1.00, 1.00, 1.00, 1.00, 1.00, 0.80],   # Tea: steady
    3: [1.10, 1.00, 0.95, 1.00, 1.00, 0.70],   # Poori: Monday
}

# Total trend across the whole period (+0.15 = +15% by the end)
TREND = {1: 0.15, 4: 0.10, 9: 0.20, 2: -0.12}

# Semester breaks / exams / holidays come from data/academic_calendar.csv
BREAK_MULTIPLIER = 0.32


def _season(item_id: int, month: int) -> float:
    if item_id == 9:  # Juice
        return {3: 1.3, 4: 1.5, 5: 1.4, 6: 1.2, 11: 0.8, 12: 0.75, 1: 0.75}.get(month, 1.0)
    if item_id in (7, 8):  # Tea, Coffee
        return {12: 1.2, 1: 1.2, 11: 1.1, 4: 0.85, 5: 0.85}.get(month, 1.0)
    return 1.0


def _period_multiplier(is_break: int, is_exam: int, item_id: int) -> float:
    if is_break:
        return BREAK_MULTIPLIER
    if is_exam:
        return 1.15 if item_id in (7, 8) else 0.80
    return 1.0


def generate_daily_demand(start=START_DATE, end=END_DATE, seed=config.RANDOM_SEED) -> pd.DataFrame:
    """True (fulfilled) daily demand per item on operating days."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start, end, freq="D")
    dates = dates[~dates.dayofweek.isin(list(config.CLOSED_WEEKDAYS))]
    cal = academic_calendar.load_calendar()
    dates = dates[~dates.isin(academic_calendar.holiday_dates(cal))]   # canteen closed
    flags = academic_calendar.period_flags(dates, cal)
    n = len(dates)
    rows = []
    for item_id, base in BASE_DEMAND.items():
        profile = WEEKDAY_PROFILE.get(item_id, DEFAULT_WEEKDAY)
        trend = 1 + TREND.get(item_id, 0.0) * np.arange(n) / (n - 1)
        for i, d in enumerate(dates):
            mu = (base * profile[d.dayofweek] * _season(item_id, d.month)
                  * _period_multiplier(flags.at[i, "is_semester_break"], flags.at[i, "is_exam_period"], item_id)
                  * trend[i])
            r = 20.0  # dispersion of negative-binomial noise
            qty = rng.negative_binomial(r, r / (r + mu))
            rows.append((d, item_id, int(qty)))
    return pd.DataFrame(rows, columns=["date", "food_item_id", "quantity"])


def _explode_to_orders(daily: pd.DataFrame, rng: np.random.Generator, status: str,
                       start_id: int) -> pd.DataFrame:
    """Split daily item totals into order lines grouped into multi-item orders."""
    records = []
    next_id = start_id
    for date, day in daily.groupby("date"):
        lines = []
        for item_id, qty in zip(day["food_item_id"], day["quantity"]):
            remaining = int(qty)
            while remaining > 0:
                q = int(min(remaining, rng.choice([1, 1, 1, 2, 2, 3])))
                lines.append((item_id, q))
                remaining -= q
        if not lines:
            continue
        order_idx = rng.permutation(len(lines))
        sizes = rng.choice([1, 1, 2, 2, 3], size=len(lines))
        pos = 0
        while pos < len(lines):
            size = int(sizes[pos])
            chunk = [lines[j] for j in order_idx[pos:pos + size]]
            merged: dict[int, int] = {}
            for item_id, q in chunk:
                merged[item_id] = merged.get(item_id, 0) + q
            for item_id, q in merged.items():
                records.append((next_id, date, item_id, q, status))
            next_id += 1
            pos += size
    return pd.DataFrame(records, columns=["order_id", "order_date", "food_item_id",
                                          "quantity", "order_status"])


def _add_dirty_records(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    df = df.copy()
    n = len(df)
    df["order_date"] = df["order_date"].astype(str)
    df["quantity"] = df["quantity"].astype(float)
    # missing names / categories (recoverable from item catalogue)
    idx = rng.choice(n, size=int(n * 0.002), replace=False)
    df.loc[idx, "food_item_name"] = np.nan
    idx = rng.choice(n, size=int(n * 0.002), replace=False)
    df.loc[idx, "food_category"] = np.nan
    # missing quantities (unrecoverable -> dropped)
    idx = rng.choice(n, size=int(n * 0.001), replace=False)
    df.loc[idx, "quantity"] = np.nan
    # zero / negative quantities (invalid)
    idx = rng.choice(n, size=int(n * 0.001), replace=False)
    df.loc[idx, "quantity"] = rng.choice([0, -1, -2], size=len(idx))
    # unparseable dates
    idx = rng.choice(n, size=20, replace=False)
    df.loc[idx, "order_date"] = "not-a-date"
    # exact duplicate rows (e.g. double submission)
    dup = df.sample(frac=0.003, random_state=int(rng.integers(1e6)))
    df = pd.concat([df, dup], ignore_index=True)
    return df.sample(frac=1.0, random_state=int(rng.integers(1e6))).reset_index(drop=True)


def generate_orders(start=START_DATE, end=END_DATE, seed=config.RANDOM_SEED,
                    dirty: bool = True) -> pd.DataFrame:
    """Full synthetic order-line dataset matching the agreed schema."""
    rng = np.random.default_rng(seed)
    daily = generate_daily_demand(start, end, seed)

    completed = _explode_to_orders(daily, rng, "completed", start_id=100001)

    # Cancelled orders are EXTRA rows on top of true demand (~5% of volume)
    cancelled_daily = daily.copy()
    cancelled_daily["quantity"] = rng.binomial(cancelled_daily["quantity"], 0.05)
    cancelled = _explode_to_orders(cancelled_daily, rng, "cancelled",
                                   start_id=int(completed["order_id"].max()) + 1)

    # A few orders on the last day are still pending (not yet fulfilled)
    last_day = daily[daily["date"] == daily["date"].max()].copy()
    last_day["quantity"] = rng.binomial(last_day["quantity"], 0.03)
    pending = _explode_to_orders(last_day, rng, "pending",
                                 start_id=int(cancelled["order_id"].max()) + 1)

    df = pd.concat([completed, cancelled, pending], ignore_index=True)
    df["food_item_name"] = df["food_item_id"].map(lambda i: config.ITEM_CATALOGUE[i]["name"])
    df["food_category"] = df["food_item_id"].map(lambda i: config.ITEM_CATALOGUE[i]["category"])
    df["unit_price"] = df["food_item_id"].map(lambda i: config.ITEM_CATALOGUE[i]["price"]).astype(float)
    df["total_price"] = df["unit_price"] * df["quantity"]
    df["order_date"] = pd.to_datetime(df["order_date"]).dt.strftime("%Y-%m-%d")
    df = df.sort_values(["order_date", "order_id"]).reset_index(drop=True)

    if dirty:
        df = _add_dirty_records(df, rng)
    df["data_source"] = "SYNTHETIC"
    return df[config.REQUIRED_COLUMNS + ["data_source"]]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate SYNTHETIC canteen orders")
    parser.add_argument("--start", default=START_DATE)
    parser.add_argument("--end", default=END_DATE)
    parser.add_argument("--seed", type=int, default=config.RANDOM_SEED)
    parser.add_argument("--out", default=str(config.SYNTHETIC_ORDERS_CSV))
    args = parser.parse_args(argv)

    df = generate_orders(args.start, args.end, args.seed)
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    print(f"[SYNTHETIC] wrote {len(df):,} order lines "
          f"({df['order_id'].nunique():,} orders) to {args.out}")
    print(df["order_status"].value_counts().to_string())


if __name__ == "__main__":
    main()

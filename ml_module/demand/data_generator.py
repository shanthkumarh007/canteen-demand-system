"""Generate a realistic **SYNTHETIC** canteen dataset shaped like the backend's
MongoDB collections.

No real order history exists yet, so this script writes demo data to
``data/raw/synthetic/``:

  orders.csv       _id, status, created_at (UTC), total_amount, data_source
  order_items.csv  _id, order_id, menu_item_id, item_name, category, quantity, line_total
  menu_items.csv   _id, name, category, is_available

Every order carries ``data_source = "SYNTHETIC"`` so predictions made from it
are flagged as demo results and never mistaken for real canteen performance.

Patterns built in (so the models have something real to learn):
  * per-item base demand and weekday profile (Biryani peaks on Friday, ...)
  * lower Saturday demand, canteen closed on Sunday
  * semester breaks, exam periods and holidays (canteen closed) taken from
    data/academic_calendar.csv
  * seasonality (Juice up in summer, Tea/Coffee up in winter)
  * mild long-term trends (some items rising, Idli falling)
  * negative-binomial noise
  * ~5% cancelled orders; the same item sometimes appears twice in one order
  * a recently launched item (Pav Bhaji) and a brand-new one with no sales
    (Masala Puri) to exercise the fallback strategy
  * deliberate dirty records to exercise the cleaning step

Run:  python -m demand.data_generator
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from demand import academic_calendar, config

START_DATE = "2025-06-02"
END_DATE = "2026-11-27"

# Demo menu (the real catalogue comes from the backend's menu_items collection)
DEMO_MENU = [
    # key, name, category, price, base demand/day
    (1, "Dosa", "Breakfast", 40, 80),
    (2, "Idli", "Breakfast", 30, 55),
    (3, "Poori", "Breakfast", 35, 35),
    (4, "Biryani", "Meals", 90, 45),
    (5, "Fried Rice", "Meals", 70, 35),
    (6, "Sandwich", "Snacks", 45, 30),
    (7, "Tea", "Beverages", 12, 120),
    (8, "Coffee", "Beverages", 15, 70),
    (9, "Juice", "Beverages", 35, 30),
    (10, "Pav Bhaji", "Snacks", 50, 25),     # launched 8 operating days before END_DATE
    (11, "Masala Puri", "Snacks", 40, 0),    # on the menu, never sold yet
]
LAUNCH_OFFSET = {10: 8}  # key -> number of final operating days it has been sold

# Mon..Sat multipliers (Sunday is closed)
DEFAULT_WEEKDAY = [1.00, 1.00, 1.00, 1.05, 1.10, 0.60]
WEEKDAY_PROFILE = {
    4: [0.90, 0.95, 1.00, 1.05, 1.45, 0.65],   # Biryani: Friday special
    5: [0.95, 1.00, 1.00, 1.05, 1.20, 0.65],   # Fried Rice
    7: [1.00, 1.00, 1.00, 1.00, 1.00, 0.80],   # Tea: steady
    3: [1.10, 1.00, 0.95, 1.00, 1.00, 0.70],   # Poori: Monday
}
TREND = {1: 0.15, 4: 0.10, 9: 0.20, 2: -0.12}   # total change across the period
BREAK_MULTIPLIER = 0.32


def menu_item_id(key: int) -> str:
    """Stable 24-hex id that looks like a MongoDB ObjectId."""
    return hashlib.md5(f"menu-{key}".encode()).hexdigest()[:24]


def _season(key: int, month: int) -> float:
    if key == 9:  # Juice
        return {3: 1.3, 4: 1.5, 5: 1.4, 6: 1.2, 11: 0.8, 12: 0.75, 1: 0.75}.get(month, 1.0)
    if key in (7, 8):  # Tea, Coffee
        return {12: 1.2, 1: 1.2, 11: 1.1, 4: 0.85, 5: 0.85}.get(month, 1.0)
    return 1.0


def _period_multiplier(is_break: int, is_exam: int, key: int) -> float:
    if is_break:
        return BREAK_MULTIPLIER
    if is_exam:
        return 1.15 if key in (7, 8) else 0.80
    return 1.0


def generate_daily_demand(start=START_DATE, end=END_DATE, seed=config.RANDOM_SEED) -> pd.DataFrame:
    """True daily demand per menu item (key) on operating days."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start, end, freq="D")
    dates = dates[~dates.dayofweek.isin(list(config.CLOSED_WEEKDAYS))]
    cal = academic_calendar.load_calendar()
    dates = dates[~dates.isin(academic_calendar.holiday_dates(cal))]   # canteen closed
    flags = academic_calendar.period_flags(dates, cal)
    n = len(dates)
    rows = []
    for key, _name, _cat, _price, base in DEMO_MENU:
        if base == 0:
            continue
        first = n - LAUNCH_OFFSET[key] if key in LAUNCH_OFFSET else 0
        profile = WEEKDAY_PROFILE.get(key, DEFAULT_WEEKDAY)
        trend = 1 + TREND.get(key, 0.0) * np.arange(n) / (n - 1)
        for i in range(first, n):
            d = dates[i]
            mu = (base * profile[d.dayofweek] * _season(key, d.month)
                  * _period_multiplier(flags.at[i, "is_semester_break"], flags.at[i, "is_exam_period"], key)
                  * trend[i])
            r = 20.0  # dispersion of negative-binomial noise
            rows.append((d, key, int(rng.negative_binomial(r, r / (r + mu)))))
    return pd.DataFrame(rows, columns=["date", "key", "quantity"])


def _object_ids(rng: np.random.Generator, n: int) -> list[str]:
    a = rng.integers(0, 2**63, size=n, dtype=np.int64)
    b = rng.integers(0, 2**32, size=n, dtype=np.int64)
    return [f"{x:016x}{y:08x}" for x, y in zip(a, b)]


def _explode_to_orders(daily: pd.DataFrame, rng: np.random.Generator, status: str):
    """Split daily item totals into multi-item orders (order docs + line docs)."""
    orders, lines_out = [], []
    for date, day in daily.groupby("date"):
        lines = []
        for key, qty in zip(day["key"], day["quantity"]):
            remaining = int(qty)
            while remaining > 0:
                q = int(min(remaining, rng.choice([1, 1, 1, 2, 2, 3])))
                lines.append((key, q))
                remaining -= q
        if not lines:
            continue
        perm = rng.permutation(len(lines))
        sizes = rng.choice([1, 1, 2, 2, 3], size=len(lines))
        pos = 0
        while pos < len(lines):
            chunk = [lines[j] for j in perm[pos:pos + int(sizes[pos])]]
            # local canteen time 08:00-17:30, stored as UTC like MongoDB does
            local = date + pd.Timedelta(minutes=int(rng.integers(8 * 60, 17 * 60 + 30)))
            orders.append({"status": status, "created_at": local - pd.Timedelta(hours=5, minutes=30),
                           "_lines": chunk})
            pos += len(chunk)
    return orders


def generate_collections(start=START_DATE, end=END_DATE, seed=config.RANDOM_SEED,
                         dirty: bool = True) -> dict[str, pd.DataFrame]:
    """SYNTHETIC `orders`, `order_items` and `menu_items` collections."""
    rng = np.random.default_rng(seed)
    daily = generate_daily_demand(start, end, seed)
    menu = {k: (name, cat, price) for k, name, cat, price, _ in DEMO_MENU}

    real = _explode_to_orders(daily, rng, "delivered")
    cancelled_daily = daily.assign(quantity=rng.binomial(daily["quantity"], 0.05))
    cancelled = _explode_to_orders(cancelled_daily, rng, "cancelled")
    # last day: a few orders were still open when the data was exported
    last = [o for o in real if o["created_at"].normalize() >= daily["date"].max() - pd.Timedelta(days=1)]
    for o in rng.choice(last, size=min(30, len(last)), replace=False):
        o["status"] = str(rng.choice(["pending", "in_preparation", "ready"]))

    all_orders = real + cancelled
    order_ids = _object_ids(rng, len(all_orders))
    order_docs, item_docs = [], []
    for oid, o in zip(order_ids, all_orders):
        total = 0.0
        for key, q in o["_lines"]:
            name, cat, price = menu[key]
            item_docs.append({"order_id": oid, "menu_item_id": menu_item_id(key), "item_name": name,
                              "category": cat, "quantity": float(q), "line_total": float(q * price)})
            total += q * price
        order_docs.append({"_id": oid, "status": o["status"], "created_at": o["created_at"],
                           "total_amount": total, "data_source": "SYNTHETIC"})
    orders = pd.DataFrame(order_docs)
    items = pd.DataFrame(item_docs)
    items.insert(0, "_id", _object_ids(rng, len(items)))

    if dirty:
        orders, items = _add_dirty_records(orders, items, rng)
    orders["created_at"] = pd.to_datetime(orders["created_at"]).dt.strftime("%Y-%m-%dT%H:%M:%S")
    orders = orders.sort_values("created_at").reset_index(drop=True)

    menu_docs = pd.DataFrame([{"_id": menu_item_id(k), "name": name, "category": cat, "is_available": True}
                              for k, name, cat, _price, _ in DEMO_MENU])
    return {"orders": orders, "order_items": items, "menu_items": menu_docs}


def _add_dirty_records(orders: pd.DataFrame, items: pd.DataFrame, rng: np.random.Generator):
    items = items.copy()
    n = len(items)
    pick = lambda frac: rng.choice(n, size=max(1, int(n * frac)), replace=False)  # noqa: E731
    items.loc[pick(0.002), "item_name"] = np.nan          # recoverable from menu_items
    items.loc[pick(0.002), "category"] = np.nan           # recoverable from menu_items
    items.loc[pick(0.001), "quantity"] = np.nan           # unrecoverable -> dropped
    idx = pick(0.001)
    items.loc[idx, "quantity"] = rng.choice([0, -1, -2], size=len(idx))   # invalid
    idx = pick(0.0005)
    items.loc[idx, "order_id"] = _object_ids(rng, len(idx))              # orphan lines
    dup = items.sample(frac=0.003, random_state=int(rng.integers(1e6)))  # same _id twice
    items = pd.concat([items, dup], ignore_index=True)
    items = items.sample(frac=1.0, random_state=int(rng.integers(1e6))).reset_index(drop=True)

    orders = orders.copy()
    orders.loc[rng.choice(len(orders), size=10, replace=False), "created_at"] = pd.NaT
    return orders, items


def write_collections(collections: dict[str, pd.DataFrame], folder: Path = config.SYNTHETIC_DIR) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, df in collections.items():
        df.to_csv(folder / f"{name}.csv", index=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate SYNTHETIC MongoDB-shaped canteen data")
    parser.add_argument("--start", default=START_DATE)
    parser.add_argument("--end", default=END_DATE)
    parser.add_argument("--seed", type=int, default=config.RANDOM_SEED)
    parser.add_argument("--out", default=str(config.SYNTHETIC_DIR))
    args = parser.parse_args(argv)

    cols = generate_collections(args.start, args.end, args.seed)
    write_collections(cols, Path(args.out))
    print(f"[SYNTHETIC] wrote {len(cols['orders']):,} orders, {len(cols['order_items']):,} order_items, "
          f"{len(cols['menu_items'])} menu_items to {args.out}")
    print(cols["orders"]["status"].value_counts().to_string())


if __name__ == "__main__":
    main()

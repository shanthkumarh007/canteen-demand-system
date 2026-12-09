"""Turn MongoDB documents into the DataFrames the ML module expects.

The ML module never connects to a database. The Flask backend reads the
collections with PyMongo and hands the documents (lists of dicts or
DataFrames) to these helpers:

    orders      = list(db.orders.find({}, {"_id": 1, "status": 1, "created_at": 1, "total_amount": 1}))
    order_items = list(db.order_items.find({}))
    menu_items  = list(db.menu_items.find({}, {"_id": 1, "name": 1, "category": 1, "is_available": 1}))

    df   = build_orders_dataframe(orders, order_items)   # one row per order line
    menu = normalize_menu(menu_items)

ObjectId values are converted to their 24-character hex strings, so the
results are plain pandas types and JSON-serialisable.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Union

import pandas as pd

from demand import config

Docs = Union[pd.DataFrame, Iterable[dict]]


class DataValidationError(ValueError):
    """Raised when input data does not follow the documented schema."""


def _frame(docs: Docs, name: str) -> pd.DataFrame:
    df = docs.copy() if isinstance(docs, pd.DataFrame) else pd.DataFrame(list(docs))
    if df.empty:
        raise DataValidationError(f"`{name}` is empty")
    return df


def _require(df: pd.DataFrame, cols, name: str) -> None:
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise DataValidationError(f"`{name}` is missing required fields: {missing}")


def id_to_str(series: pd.Series) -> pd.Series:
    """ObjectId / int / str ids -> str (missing stays missing)."""
    return series.map(lambda v: None if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v))


def build_orders_dataframe(orders: Docs, order_items: Docs) -> pd.DataFrame:
    """Join `order_items` to their parent `orders` on order_items.order_id == orders._id.

    Returns one row per order line with the columns in config.REQUIRED_COLUMNS
    (+ any of config.OPTIONAL_COLUMNS that exist). ``created_at`` and
    ``status`` always come from the parent order. Lines whose order is missing
    keep NaN in those fields and are dropped (and counted) during cleaning.
    """
    o = _frame(orders, "orders")
    i = _frame(order_items, "order_items")
    _require(o, ["_id", "status", "created_at"], "orders")
    _require(i, ["order_id", "menu_item_id", "quantity"], "order_items")

    o = o.rename(columns={"_id": "order_id"})
    o["order_id"] = id_to_str(o["order_id"])
    o = o.drop_duplicates("order_id", keep="first")
    keep = [c for c in ["order_id", "status", "created_at", "total_amount", "data_source"] if c in o.columns]

    i = i.rename(columns={"_id": "order_item_id"})
    for col in ("order_id", "menu_item_id", "order_item_id"):
        if col in i.columns:
            i[col] = id_to_str(i[col])
    for col in ("item_name", "category"):
        if col not in i.columns:
            i[col] = None
    # created_at / status must come from the parent order, never the line
    i = i.drop(columns=[c for c in ("created_at", "status", "data_source") if c in i.columns])

    df = i.merge(o[keep], on="order_id", how="left")
    cols = config.REQUIRED_COLUMNS + [c for c in config.OPTIONAL_COLUMNS if c in df.columns]
    return df[cols]


def normalize_menu(menu_items: Docs) -> pd.DataFrame:
    """`menu_items` documents -> menu_item_id, name, category, is_available."""
    m = _frame(menu_items, "menu_items")
    _require(m, ["_id", "name"], "menu_items")
    m = m.rename(columns={"_id": "menu_item_id"})
    m["menu_item_id"] = id_to_str(m["menu_item_id"])
    if "category" not in m.columns:
        m["category"] = None
    if "is_available" not in m.columns:
        m["is_available"] = True
    m["is_available"] = m["is_available"].map(
        lambda v: str(v).strip().lower() in {"true", "1", "yes"} if isinstance(v, str) else bool(v)
                  if not pd.isna(v) else True)
    return m[config.MENU_COLUMNS].drop_duplicates("menu_item_id").reset_index(drop=True)


def load_collections(folder: Path | str = config.SYNTHETIC_DIR) -> tuple[pd.DataFrame, pd.DataFrame | None]:
    """Read orders.csv / order_items.csv / menu_items.csv exported from MongoDB
    (or produced by the synthetic generator) and return (orders_df, menu_df)."""
    folder = Path(folder)
    if not (folder / "orders.csv").exists():
        raise FileNotFoundError(f"No orders.csv in {folder}. Run `python -m demand.data_generator` first.")
    orders = pd.read_csv(folder / "orders.csv")
    items = pd.read_csv(folder / "order_items.csv")
    menu_path = folder / "menu_items.csv"
    menu = normalize_menu(pd.read_csv(menu_path)) if menu_path.exists() else None
    return build_orders_dataframe(orders, items), menu

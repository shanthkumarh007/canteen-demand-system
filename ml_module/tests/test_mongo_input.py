import datetime as dt

import pandas as pd
import pytest
from bson import ObjectId

from demand.mongo_input import DataValidationError, build_orders_dataframe, normalize_menu
from demand.preprocessing import local_dates

O1, O2, MISSING = ObjectId(), ObjectId(), ObjectId()
DOSA, TEA = ObjectId(), ObjectId()


def test_join_uses_parent_order_fields_and_stringifies_object_ids():
    orders = [  # PyMongo documents: ObjectId + naive UTC datetimes
        {"_id": O1, "status": "delivered", "created_at": dt.datetime(2026, 3, 2, 4, 0), "total_amount": 92},
        {"_id": O2, "status": "cancelled", "created_at": dt.datetime(2026, 3, 2, 5, 0), "total_amount": 40},
    ]
    items = [
        {"_id": ObjectId(), "order_id": O1, "menu_item_id": DOSA, "item_name": "Dosa",
         "category": "Breakfast", "quantity": 2, "line_total": 80, "status": "WRONG"},
        {"_id": ObjectId(), "order_id": O1, "menu_item_id": TEA, "item_name": "Tea",
         "category": "Beverages", "quantity": 1, "line_total": 12},
        {"_id": ObjectId(), "order_id": O2, "menu_item_id": DOSA, "item_name": "Dosa",
         "category": "Breakfast", "quantity": 1, "line_total": 40},
        {"_id": ObjectId(), "order_id": MISSING, "menu_item_id": TEA, "item_name": "Tea",
         "category": "Beverages", "quantity": 1, "line_total": 12},
    ]
    df = build_orders_dataframe(orders, items)
    assert list(df.columns[:7]) == ["order_id", "created_at", "status", "menu_item_id",
                                    "item_name", "category", "quantity"]
    assert df.loc[0, "order_id"] == str(O1) and df.loc[0, "menu_item_id"] == str(DOSA)
    assert df.loc[0, "status"] == "delivered"          # from the order, not the line
    assert df.loc[2, "status"] == "cancelled"
    assert pd.isna(df.loc[3, "created_at"])            # orphan line: order not found
    assert "order_item_id" in df.columns and "line_total" in df.columns


def test_dataframes_are_accepted_too():
    orders = pd.DataFrame({"_id": ["a"], "status": ["ready"], "created_at": ["2026-03-02T04:00:00Z"]})
    items = pd.DataFrame({"order_id": ["a"], "menu_item_id": [7], "quantity": [3]})
    df = build_orders_dataframe(orders, items)
    assert df.loc[0, "menu_item_id"] == "7" and df.loc[0, "quantity"] == 3
    assert df["item_name"].isna().all()                # filled later from the menu


def test_missing_required_fields_raise():
    with pytest.raises(DataValidationError, match="created_at"):
        build_orders_dataframe([{"_id": 1, "status": "delivered"}], [{"order_id": 1, "menu_item_id": 1, "quantity": 1}])
    with pytest.raises(DataValidationError, match="empty"):
        build_orders_dataframe([], [])


def test_normalize_menu():
    m = normalize_menu([
        {"_id": DOSA, "name": "Dosa", "category": "Breakfast", "is_available": True},
        {"_id": TEA, "name": "Tea", "category": "Beverages", "is_available": "false"},
        {"_id": "x9", "name": "New dish"},
    ])
    assert list(m.columns) == ["menu_item_id", "name", "category", "is_available"]
    assert m["menu_item_id"].tolist() == [str(DOSA), str(TEA), "x9"]
    assert m["is_available"].tolist() == [True, False, True]


def test_utc_times_become_local_canteen_days():
    s = pd.Series([dt.datetime(2026, 3, 2, 19, 0),                    # naive UTC -> 00:30 IST next day
                   "2026-03-02T19:00:00+00:00",
                   pd.Timestamp("2026-03-03 00:30", tz="Asia/Kolkata"),
                   "garbage"])
    d = local_dates(s)
    assert d.iloc[0] == pd.Timestamp("2026-03-03 00:30")
    assert d.iloc[1] == pd.Timestamp("2026-03-03 00:30")
    assert d.iloc[2] == pd.Timestamp("2026-03-03 00:30")
    assert pd.isna(d.iloc[3])

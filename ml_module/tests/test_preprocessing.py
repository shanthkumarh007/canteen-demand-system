import numpy as np
import pandas as pd
import pytest

from demand.mongo_input import DataValidationError, normalize_menu
from demand.preprocessing import aggregate_daily, clean_orders, preprocess

DOSA, TEA, IDLI = "d" * 24, "t" * 24, "i" * 24
MENU = normalize_menu([
    {"_id": DOSA, "name": "Masala Dosa", "category": "Breakfast", "is_available": True},
    {"_id": TEA, "name": "Tea", "category": "Beverages", "is_available": True},
    {"_id": IDLI, "name": "Idli", "category": "Breakfast", "is_available": False},
])
COLS = ["order_item_id", "order_id", "created_at", "status", "menu_item_id", "item_name", "category", "quantity"]
# created_at is UTC (as MongoDB stores it); 04:00 UTC = 09:30 IST same day
ROWS = [
    ("L1", "o1", "2026-03-02T04:00:00", "delivered", DOSA, "Dosa", "Breakfast", 2),
    ("L2", "o1", "2026-03-02T04:00:00", "delivered", DOSA, "Dosa", "Breakfast", 1),   # same item twice -> summed
    ("L2", "o1", "2026-03-02T04:00:00", "delivered", DOSA, "Dosa", "Breakfast", 1),   # same document twice -> duplicate
    ("L3", "o2", "2026-03-02T05:00:00", "cancelled", TEA, "Tea", "Beverages", 3),     # not demand
    ("L4", "o3", "2026-03-02T05:00:00", "pending", TEA, None, None, 1),               # demand; names from menu
    ("L5", "o4", "2026-03-02T06:00:00", "delivered", TEA, "Tea", "Beverages", -1),    # invalid qty
    ("L6", "o5", "2026-03-02T06:00:00", "delivered", TEA, "Tea", "Beverages", None),  # missing qty
    ("L7", "o6", None, None, TEA, "Tea", "Beverages", 1),                             # orphan line
    ("L8", "o7", "2026-03-02T06:00:00", "refunded", TEA, "Tea", "Beverages", 1),      # unknown status
    ("L9", "o8", "2026-03-04T04:00:00", "in_preparation", DOSA, "Dosa", "Breakfast", 5),
    ("L10", "o9", "2026-03-04T04:00:00", "delivered", IDLI, "Idli", "Breakfast", 2),
    ("L11", "o10", "2026-03-05T04:00:00", "delivered", DOSA, "Dosa", "Breakfast", 4),  # "today" -> incomplete
]
AS_OF = "2026-03-05"


def _orders(rows=ROWS):
    return pd.DataFrame(rows, columns=COLS)


def test_clean_handles_mongo_order_lines():
    clean, s = clean_orders(_orders(), MENU, as_of=AS_OF)
    assert s["orphan_lines_removed"] == 1
    assert s["duplicate_records_removed"] == 1
    assert s["invalid_quantity_removed"] == 1
    assert s["missing_quantity_removed"] == 1
    assert s["cancelled_removed"] == 1
    assert s["unknown_status_removed"] == 1
    assert s["incomplete_day_rows_removed"] == 1
    assert sorted(clean["order_item_id"]) == ["L1", "L10", "L2", "L4", "L9"]
    assert set(clean.loc[clean["menu_item_id"] == DOSA, "item_name"]) == {"Masala Dosa"}  # menu name wins
    assert clean.loc[clean["order_item_id"] == "L4", "category"].iloc[0] == "Beverages"


def test_same_item_twice_in_one_order_is_summed():
    clean, _ = clean_orders(_orders(), MENU, as_of=AS_OF)
    daily = aggregate_daily(clean, MENU).set_index(["date", "menu_item_id"])["quantity"]
    assert daily[(pd.Timestamp("2026-03-02"), DOSA)] == 3


def test_daily_series_is_continuous_and_zero_filled():
    clean, _ = clean_orders(_orders(), MENU, as_of=AS_OF)
    daily = aggregate_daily(clean, MENU, assume_complete=True)
    dosa = daily[daily["menu_item_id"] == DOSA].set_index("date")["quantity"]
    assert list(dosa.index.strftime("%d")) == ["02", "03", "04"]   # 5th excluded: incomplete day
    assert list(dosa) == [3, 0, 5]


def test_unavailable_item_is_not_zero_filled_after_its_last_sale():
    rows = ROWS + [("L12", "o11", "2026-03-06T04:00:00", "delivered", DOSA, "Dosa", "Breakfast", 1)]
    clean, _ = clean_orders(_orders(rows), MENU, as_of="2026-03-07")
    daily = aggregate_daily(clean, MENU)
    idli = daily[daily["menu_item_id"] == IDLI]
    assert idli["date"].max() == pd.Timestamp("2026-03-04")   # stops at its last sale


def test_incomplete_period_keeps_gaps_unknown():
    clean, _ = clean_orders(_orders(), MENU, as_of=AS_OF)
    daily = aggregate_daily(clean, MENU, assume_complete=False)
    dosa = daily[daily["menu_item_id"] == DOSA].set_index("date")["quantity"]
    assert np.isnan(dosa.loc["2026-03-03"])


def test_missing_columns_raise():
    with pytest.raises(DataValidationError, match="build_orders_dataframe"):
        clean_orders(pd.DataFrame({"order_id": [1]}))


def test_generated_collections_preprocess(small_orders, menu):
    _, daily, summary = preprocess(small_orders, menu=menu, as_of="2026-07-01")
    assert not (pd.to_datetime(daily["date"]).dt.dayofweek == 6).any()   # Sundays closed, not zero
    assert summary["data_is_synthetic"] is True
    assert summary["duplicate_records_removed"] > 0 and summary["orphan_lines_removed"] > 0
    assert summary["menu_items_without_history"] == [m for m in menu["menu_item_id"]
                                                     if m not in set(daily["menu_item_id"])]


def test_closing_time_decides_if_today_is_complete():
    from demand.preprocessing import first_incomplete_day
    assert first_incomplete_day("2026-03-04 12:00") == pd.Timestamp("2026-03-04")   # open: today excluded
    assert first_incomplete_day("2026-03-04 18:00") == pd.Timestamp("2026-03-05")   # closed: today kept
    assert first_incomplete_day("2026-03-04") == pd.Timestamp("2026-03-04")         # bare date = midnight
    # tz-aware "now" from a server in UTC: 13:00 UTC = 18:30 IST, after closing
    assert first_incomplete_day(pd.Timestamp("2026-03-04 13:00", tz="UTC")) == pd.Timestamp("2026-03-05")

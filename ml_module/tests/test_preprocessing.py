import numpy as np
import pandas as pd
import pytest

from demand import config
from demand.preprocessing import DataValidationError, aggregate_daily, clean_orders, preprocess


def _orders(rows):
    cols = config.REQUIRED_COLUMNS
    return pd.DataFrame(rows, columns=cols)


BASE = [
    (1, "2026-03-02", 1, "Dosa", "Breakfast", 2, 40, 80, "completed"),
    (1, "2026-03-02", 1, "Dosa", "Breakfast", 2, 40, 80, "completed"),    # exact duplicate
    (2, "2026-03-02", 2, "Idli", "Breakfast", 3, 30, 90, "cancelled"),    # not demand
    (3, "2026-03-02", 2, np.nan, None, -1, 30, -30, "completed"),         # invalid qty
    (4, "bad-date", 1, "Dosa", "Breakfast", 1, 40, 40, "completed"),      # invalid date
    (5, "2026-03-04", 1, "Dosa", "Breakfast", 5, 40, 200, "Completed "),  # status casing
    (6, "2026-03-04", 2, None, None, 1, 30, 30, "completed"),             # fill from catalogue
    (7, "2026-03-04", 1, "Dosa", "Breakfast", np.nan, 40, 0, "completed"),  # missing qty
]


def test_clean_removes_bad_rows_and_cancelled():
    clean, s = clean_orders(_orders(BASE))
    assert s["exact_duplicates_removed"] == 1
    assert s["invalid_dates_removed"] == 1
    assert s["invalid_quantity_removed"] == 1
    assert s["missing_quantity_removed"] == 1
    assert s["non_fulfilled_removed"] == 1
    assert set(clean["order_status"]) == {"completed"}
    assert clean["quantity"].sum() == 2 + 5 + 1
    assert clean.loc[clean["order_id"] == 6, "food_item_name"].iloc[0] == "Idli"


def test_missing_columns_raise():
    with pytest.raises(DataValidationError):
        clean_orders(pd.DataFrame({"order_id": [1]}))


def test_daily_series_is_continuous_and_zero_filled():
    clean, _ = clean_orders(_orders(BASE))
    daily = aggregate_daily(clean, assume_complete=True)
    dosa = daily[daily["food_item_id"] == 1].set_index("date")["quantity"]
    # Mon 2nd .. Wed 4th: Tuesday had no orders -> 0 because period is complete
    assert list(dosa.index.strftime("%d")) == ["02", "03", "04"]
    assert list(dosa) == [2, 0, 5]
    # Idli first sold on the 4th (cancelled row on the 2nd doesn't count)
    assert daily[daily["food_item_id"] == 2]["date"].min() == pd.Timestamp("2026-03-04")


def test_incomplete_period_keeps_gaps_unknown():
    clean, _ = clean_orders(_orders(BASE))
    daily = aggregate_daily(clean, assume_complete=False)
    dosa = daily[daily["food_item_id"] == 1].set_index("date")["quantity"]
    assert np.isnan(dosa.loc["2026-03-03"])


def test_closed_days_are_not_zero_demand(small_orders):
    _, daily, summary = preprocess(small_orders)
    assert not (pd.to_datetime(daily["date"]).dt.dayofweek == 6).any()
    assert summary["data_is_synthetic"] is True
    assert summary["exact_duplicates_removed"] > 0

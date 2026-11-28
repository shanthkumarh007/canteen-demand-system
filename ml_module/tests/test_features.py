import numpy as np
import pandas as pd

from demand.features import HISTORY_FEATURES, build_features, build_features_for_date


def _daily(values, start="2026-03-02"):
    dates = pd.bdate_range(start, periods=len(values))  # Mon-Fri, simple for hand checks
    return pd.DataFrame({"date": dates, "food_item_id": 1, "food_item_name": "Dosa",
                         "food_category": "Breakfast", "quantity": values})


def test_lags_match_hand_computation():
    vals = list(range(1, 31))
    f = build_features(_daily(vals)).set_index("date")
    row = f.iloc[20]
    assert row["lag_1"] == vals[19]
    assert row["roll_mean_7"] == np.mean(vals[13:20])
    assert row["roll_std_7"] == pd.Series(vals[13:20]).std()
    # lag_7 is 7 *calendar* days earlier (same weekday last week)
    assert row["lag_7"] == f.loc[f.index[20] - pd.Timedelta(days=7), "quantity"]


def test_no_future_leakage():
    vals = list(np.random.default_rng(0).integers(10, 50, 40))
    a = build_features(_daily(vals))
    changed = vals.copy()
    changed[30:] = [999] * 10            # change only the future
    b = build_features(_daily(changed))
    cols = HISTORY_FEATURES + ["day_of_week"]
    pd.testing.assert_frame_equal(a.iloc[:31][cols], b.iloc[:31][cols])


def test_prediction_row_ignores_target_and_later_rows():
    d = _daily(list(range(1, 31)))
    target = d["date"].iloc[25]
    row = build_features_for_date(d, target)
    assert len(row) == 1
    assert row["lag_1"].iloc[0] == 25            # value of the day before target
    assert np.isnan(row["quantity"].iloc[0])

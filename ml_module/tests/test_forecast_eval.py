import json

import pandas as pd
import pytest
from bson import ObjectId

from demand import service
from demand.forecast_eval import normalize_forecasts
from demand.mongo_input import DataValidationError

DOSA, TEA = "65f000000000000000000001", "65f000000000000000000002"
AS_OF = "2026-03-05"   # Mon 2 - Wed 4 March are finished days


def _orders():
    # (order, UTC created_at, item, qty): Dosa 3 / - / 5, Tea 2 / 4 / 1 on Mon / Tue / Wed
    lines = [("o1", "2026-03-02 05:00", DOSA, 3), ("o2", "2026-03-02 06:00", TEA, 2),
             ("o3", "2026-03-03 05:00", TEA, 4),
             ("o4", "2026-03-04 05:00", DOSA, 5), ("o5", "2026-03-04 06:00", TEA, 1)]
    names = {DOSA: ("Masala Dosa", "Breakfast"), TEA: ("Tea", "Beverages")}
    return pd.DataFrame([{"order_id": o, "created_at": t, "status": "delivered", "menu_item_id": i,
                          "item_name": names[i][0], "category": names[i][1], "quantity": q}
                         for o, t, i, q in lines])


def _forecasts():
    f = lambda d, i, q, **kw: {"_id": ObjectId(), "prediction_date": d, "menu_item_id": i,
                               "predicted_next_day_quantity": q, "model_name": "Random Forest", **kw}
    return [f("2026-03-02", ObjectId(DOSA), 4),      # actual 3  -> +1
            f("2026-03-03", DOSA, 2),                # no Dosa sold that day -> actual 0 -> +2
            f("2026-03-04", DOSA, 5),                # actual 5  -> 0
            f("2026-03-04", TEA, 3),                 # replaced by the re-run below
            f("2026-03-04", TEA, 1, model_name="Fallback - recent average", is_fallback=True),  # actual 1
            f("2026-03-05", TEA, 3),                 # day not finished yet
            f("2026-03-01", TEA, 3)]                 # Sunday, canteen closed


def test_compares_only_finished_open_days():
    r = service.compare_forecasts_to_actuals(_forecasts(), _orders(), as_of=AS_OF)
    assert (r["forecasts_received"], r["compared"], r["awaiting_actuals"], r["skipped"]) == (6, 4, 1, 1)
    assert r["date_range"] == ["2026-03-02", "2026-03-04"] and r["complete_through_date"] == "2026-03-04"
    o = r["overall"]
    assert o["MAE"] == 0.75 and o["bias"] == 0.75 and o["WAPE"] == round(3 / 9, 4) and o["accuracy_pct"] == 66.7
    assert (o["total_predicted"], o["total_actual"]) == (12, 9)
    assert (o["over_forecast_units"], o["under_forecast_units"]) == (3, 0)
    json.dumps(r)


def test_breakdowns_and_rows():
    r = service.compare_forecasts_to_actuals(_forecasts(), _orders(), as_of=AS_OF)
    by_item = {x["item_name"]: x for x in r["by_item"]}
    assert by_item["Masala Dosa"]["MAE"] == 1.0 and by_item["Tea"]["MAE"] == 0.0
    assert {x["model_name"]: x["n"] for x in r["by_method"]} == {"Random Forest": 3, "Fallback - recent average": 1}
    assert [x["date"] for x in r["by_date"]] == ["2026-03-02", "2026-03-03", "2026-03-04"]
    tue = next(x for x in r["rows"] if x["prediction_date"] == "2026-03-03")
    assert (tue["item_name"], tue["predicted"], tue["actual"], tue["error"]) == ("Masala Dosa", 2, 0, 2)
    assert r["rows"][0]["prediction_date"] == "2026-03-04"         # newest first


def test_menu_names_win():
    menu = [{"_id": ObjectId(DOSA), "name": "Dosa (plain)", "category": "Breakfast", "is_available": True},
            {"_id": ObjectId(TEA), "name": "Tea", "category": "Beverages", "is_available": True}]
    r = service.compare_forecasts_to_actuals(_forecasts(), _orders(), menu=menu, as_of=AS_OF)
    assert "Dosa (plain)" in {x["item_name"] for x in r["by_item"]}


def test_nothing_finished_yet():
    future = [{"prediction_date": "2026-03-06", "menu_item_id": TEA, "predicted_next_day_quantity": 2}]
    r = service.compare_forecasts_to_actuals(future, _orders(), as_of=AS_OF)
    assert r["compared"] == 0 and r["awaiting_actuals"] == 1 and r["overall"] is None
    json.dumps(r)


def test_missing_fields_raise():
    with pytest.raises(DataValidationError, match="predicted_next_day_quantity"):
        normalize_forecasts([{"prediction_date": "2026-03-02", "menu_item_id": TEA}])


def test_accepts_predict_next_day_output(trained, small_orders, menu):
    """Records straight from predict_next_day (what the backend stores) are accepted."""
    from conftest import AS_OF as SMALL_AS_OF
    out, _ = trained
    res = service.predict_next_day(small_orders, menu=menu, target_date="2026-06-26", as_of=SMALL_AS_OF,
                                   model_path=out / "model.joblib")
    r = service.compare_forecasts_to_actuals(res["predictions"], small_orders, menu=menu, as_of=SMALL_AS_OF)
    assert r["compared"] > 0 and r["date_range"] == ["2026-06-26", "2026-06-26"]
    assert r["data_is_synthetic"] and r["warnings"][0].startswith("DEMO RESULT")

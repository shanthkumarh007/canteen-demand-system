import json

import pandas as pd
import pytest

from demand import service
from demand.data_generator import menu_item_id
from demand.predict import FALLBACK_CATEGORY, FALLBACK_RECENT, ModelNotFoundError, load_model, predict_from_daily
from demand.preprocessing import preprocess

from conftest import AS_OF

REQUIRED_RECORD_FIELDS = {"menu_item_id", "item_name", "category", "predicted_next_day_quantity",
                          "prediction_date", "model_name"}


def _predict(trained, small_orders, menu, **kw):
    out, _ = trained
    return service.predict_next_day(small_orders, menu=menu, as_of=AS_OF, model_path=out / "model.joblib", **kw)


def test_next_day_prediction_contract(trained, small_orders, menu):
    res = _predict(trained, small_orders, menu)
    assert res["prediction_date"] == "2026-06-29"        # Sat 27th -> skip closed Sunday
    assert res["history_end_date"] == "2026-06-27"
    assert res["data_is_synthetic"] is True and res["warnings"][0].startswith("DEMO RESULT")
    assert res["model_info"]["validation_metrics"]["CV_MAE_mean"] > 0
    assert "SYNTHETIC" in res["model_info"]["metrics_note"]
    assert {p["menu_item_id"] for p in res["predictions"]} == set(menu.loc[menu["is_available"], "menu_item_id"])
    for p in res["predictions"]:
        assert REQUIRED_RECORD_FIELDS <= p.keys()
        assert isinstance(p["predicted_next_day_quantity"], int) and p["predicted_next_day_quantity"] >= 0
        assert p["prediction_date"] == "2026-06-29"
    s = res["summary"]
    assert s["total_predicted_quantity"] == sum(p["predicted_next_day_quantity"] for p in res["predictions"])
    json.dumps(res)  # must be JSON-serialisable for Flask / MongoDB


def test_fallbacks_for_new_and_recent_items(trained, small_orders, menu):
    res = _predict(trained, small_orders, menu)
    by_name = {p["item_name"]: p for p in res["predictions"]}
    assert by_name["Dosa"]["model_name"] == res["model_name"] and not by_name["Dosa"]["is_fallback"]
    assert by_name["Pav Bhaji"]["model_name"] == FALLBACK_RECENT and by_name["Pav Bhaji"]["history_days"] == 8
    assert by_name["Masala Puri"]["model_name"] == FALLBACK_CATEGORY
    assert by_name["Masala Puri"]["history_days"] == 0 and by_name["Masala Puri"]["trend"] == "new"


def test_unavailable_items_are_not_predicted(trained, small_orders, menu):
    m = menu.copy()
    m.loc[m["name"] == "Tea", "is_available"] = False
    names = {p["item_name"] for p in _predict(trained, small_orders, m)["predictions"]}
    assert "Tea" not in names and "Dosa" in names


def test_menu_is_optional(trained, small_orders):
    out, _ = trained
    res = service.predict_next_day(small_orders, as_of=AS_OF, model_path=out / "model.joblib")
    names = {p["item_name"] for p in res["predictions"]}
    assert "Masala Puri" not in names and "Dosa" in names   # only items seen in the orders


def test_explicit_date_ignores_later_history(trained, small_orders, menu):
    res = _predict(trained, small_orders, menu, target_date="2026-06-01")
    assert res["history_end_date"] == "2026-05-30"


def test_short_history_uses_recent_average(trained, small_orders, menu):
    out, _ = trained
    bundle = load_model(out / "model.joblib")
    _, daily, _ = preprocess(small_orders, menu=menu, as_of=AS_OF)
    daily = pd.concat([daily, pd.DataFrame({
        "date": pd.to_datetime(["2026-06-25", "2026-06-26", "2026-06-27"]),
        "menu_item_id": "vada", "item_name": "Vada", "category": "Snacks", "quantity": [10, 12, 14]})])
    res = predict_from_daily(daily, bundle)
    vada = next(p for p in res["predictions"] if p["item_name"] == "Vada")
    assert vada["model_name"] == FALLBACK_RECENT and vada["predicted_next_day_quantity"] == 12


def test_missing_model_gives_clear_error(tmp_path):
    with pytest.raises(ModelNotFoundError, match="demand.train"):
        load_model(tmp_path / "nope.joblib")


def test_analytics_and_model_info(trained, small_orders, menu):
    out, _ = trained
    a = service.get_analytics(small_orders, menu=menu, as_of=AS_OF)
    assert a["total_quantity_sold"] > 0 and a["data_is_synthetic"] is True
    json.dumps(a)
    info = service.model_info(out / "model.joblib")
    assert info["selection_metric"].startswith("CV_MAE_mean")
    assert {"menu_item_id", "item_name"} <= info["items"][0].keys()
    json.dumps(info)


def test_demo_menu_ids_look_like_object_ids():
    assert len(menu_item_id(1)) == 24 and int(menu_item_id(1), 16) >= 0


# ---- "today" handling: closing time and default prediction date (data ends Sat 2026-06-27)

def test_evening_run_uses_today_and_predicts_tomorrow(trained, small_orders, menu):
    out, _ = trained
    res = service.predict_next_day(small_orders, menu=menu, as_of="2026-06-26 20:00",  # Fri, after closing
                                   model_path=out / "model.joblib")
    assert res["history_end_date"] == "2026-06-26" and res["prediction_date"] == "2026-06-27"


def test_midday_run_ignores_today_but_still_predicts_tomorrow(trained, small_orders, menu):
    out, _ = trained
    res = service.predict_next_day(small_orders, menu=menu, as_of="2026-06-26 11:00",  # Fri, canteen open
                                   model_path=out / "model.joblib")
    assert res["history_end_date"] == "2026-06-25" and res["prediction_date"] == "2026-06-27"


def test_stale_data_forecasts_day_after_data_with_warning(trained, small_orders, menu):
    out, _ = trained
    res = service.predict_next_day(small_orders, menu=menu, as_of="2026-07-20",
                                   model_path=out / "model.joblib")
    assert res["prediction_date"] == "2026-06-29"
    assert any("Latest complete order data is from 2026-06-27" in w for w in res["warnings"])


def test_service_retrain_to_other_folder_leaves_real_reports_alone(small_orders, menu, tmp_path):
    from demand import config
    real = config.REPORTS_DIR / "model_comparison.csv"
    before = real.stat().st_mtime if real.exists() else None
    service.train_from_dataframe(small_orders.sample(50, random_state=1), menu=menu, as_of=AS_OF,
                                 model_path=tmp_path / "m.joblib")
    assert (tmp_path / "reports" / "model_comparison.csv").exists()
    assert (real.stat().st_mtime if real.exists() else None) == before


def test_service_exports_error_types(small_orders, tmp_path):
    with pytest.raises(service.ModelNotFoundError):
        service.predict_next_day(small_orders, model_path=tmp_path / "none.joblib")
    with pytest.raises(service.DataValidationError):
        one_week = small_orders[small_orders["created_at"].astype(str).str.startswith("2026-06-2")]
        service.train_from_dataframe(one_week, as_of=AS_OF, model_path=tmp_path / "m.joblib")

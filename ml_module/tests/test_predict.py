import json

import pandas as pd
import pytest

from demand import config, service
from demand.predict import ModelNotFoundError, load_model, predict_from_daily
from demand.preprocessing import preprocess


def test_next_day_prediction_contract(trained, small_orders):
    out, _ = trained
    res = service.predict_next_day(small_orders, model_path=out / "model.joblib")
    assert res["prediction_date"] == "2026-06-29"        # Sat 27th -> skip closed Sunday
    assert res["history_end_date"] == "2026-06-27"
    assert res["model_name"]
    assert len(res["predictions"]) == len(config.ITEM_CATALOGUE)
    for p in res["predictions"]:
        assert isinstance(p["predicted_quantity"], int) and p["predicted_quantity"] >= 0
        assert p["method"] == "model"
        assert {"food_item_id", "food_item_name"} <= p.keys()
    s = res["summary"]
    assert s["total_predicted_quantity"] == sum(p["predicted_quantity"] for p in res["predictions"])
    json.dumps(res)  # must be JSON-serialisable for the backend


def test_explicit_date_ignores_later_history(trained, small_orders):
    out, _ = trained
    res = service.predict_next_day(small_orders, target_date="2026-06-01", model_path=out / "model.joblib")
    assert res["history_end_date"] == "2026-05-30"


def test_short_history_falls_back(trained, small_orders):
    out, _ = trained
    bundle = load_model(out / "model.joblib")
    _, daily, _ = preprocess(small_orders)
    daily = pd.concat([daily, pd.DataFrame({
        "date": pd.to_datetime(["2026-06-25", "2026-06-26", "2026-06-27"]),
        "food_item_id": 99, "food_item_name": "Vada", "food_category": "Snacks", "quantity": [10, 12, 14]})])
    res = predict_from_daily(daily, bundle)
    vada = next(p for p in res["predictions"] if p["food_item_name"] == "Vada")
    assert vada["method"] == "fallback_mean" and vada["predicted_quantity"] == 12
    assert any("Vada" in w for w in res["warnings"])


def test_missing_model_gives_clear_error(tmp_path):
    with pytest.raises(ModelNotFoundError, match="demand.train"):
        load_model(tmp_path / "nope.joblib")


def test_analytics_and_model_info(trained, small_orders):
    out, _ = trained
    a = service.get_analytics(small_orders)
    assert a["total_quantity_sold"] > 0 and a["data_is_synthetic"] is True
    json.dumps(a)
    assert service.model_info(out / "model.joblib")["selection_metric"] == "MAE"

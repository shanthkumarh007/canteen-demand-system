from datetime import date, timedelta

import pytest

REQUIRED = {"menu_item_id", "item_name", "category", "predicted_next_day_quantity", "prediction_date", "model_name"}


def test_ml_endpoints_explain_missing_data_and_model(client, admin_h, menu):
    r = client.post("/api/admin/forecast", headers=admin_h)
    assert r.status_code == 400 and "no orders" in r.get_json()["error"].lower()
    client.post("/api/orders", headers=admin_h, json={"items": [{"menu_item_id": menu["Tea"]["id"], "quantity": 1}]})
    r = client.post("/api/admin/forecast", headers=admin_h)
    assert r.status_code == 503 and "Retrain" in r.get_json()["error"]
    r = client.post("/api/admin/retrain", headers=admin_h)
    assert r.status_code == 400 and "Not enough history" in r.get_json()["error"]
    assert client.get("/api/admin/forecasts", headers=admin_h).status_code == 404


@pytest.mark.slow
def test_train_forecast_store_and_measure(client, admin_h, with_history):
    db = with_history.db
    r = client.post("/api/admin/retrain", headers=admin_h)
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["model_name"] in {"Random Forest", "Linear Regression", "Baseline (7-day avg)"}
    assert client.get("/api/admin/model-info", headers=admin_h).get_json()["data_is_synthetic"] is True

    # tomorrow's forecast (default) is stored in `forecasts`
    r = client.post("/api/admin/forecast", headers=admin_h)
    assert r.status_code == 200, r.get_json()
    res = r.get_json()
    assert res["prediction_date"] > (date.today() - timedelta(days=1)).isoformat()
    assert len(res["predictions"]) == 11 and all(REQUIRED <= p.keys() for p in res["predictions"])
    assert db.forecasts.count_documents({"prediction_date": res["prediction_date"]}) == 11
    stored = client.get("/api/admin/forecasts", headers=admin_h).get_json()
    assert stored["prediction_date"] == res["prediction_date"] and len(stored["predictions"]) == 11
    assert "id" not in stored["predictions"][0]
    # re-running replaces that day's forecast instead of duplicating it
    client.post("/api/admin/forecast", headers=admin_h)
    assert db.forecasts.count_documents({"prediction_date": res["prediction_date"]}) == 11

    # a forecast for a past day can be checked against what was sold
    past = sorted(db.orders.distinct("created_at"))[-1].date() - timedelta(days=2)
    while past.weekday() == 6:
        past -= timedelta(days=1)
    r = client.post("/api/admin/forecast", headers=admin_h, json={"target_date": past.isoformat()})
    assert r.status_code == 200
    assert r.get_json()["in_sample"] is True and "after the fact" in r.get_json()["warnings"][-1]
    acc = client.get("/api/admin/forecast-accuracy", headers=admin_h).get_json()
    assert acc["compared"] > 0 and acc["overall"]["MAE"] >= 0 and acc["awaiting_actuals"] >= 11

    a = client.get("/api/admin/demand-analytics", headers=admin_h).get_json()
    assert a["total_quantity_sold"] > 0 and a["data_is_synthetic"] is True
    dash = client.get("/api/admin/dashboard", headers=admin_h).get_json()
    assert dash["forecast"]["predictions"]

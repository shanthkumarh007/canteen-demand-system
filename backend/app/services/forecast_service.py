"""Bridge between MongoDB and the ML module (ml_module/demand).

This replaces the old weighted-moving-average forecast: every forecast now comes
from the trained ML model (or its documented fallbacks for new items).
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone

from flask import current_app

from app.utils import utcnow

_train_lock = threading.Lock()

ORDER_FIELDS = {"_id": 1, "status": 1, "created_at": 1, "total_amount": 1, "data_source": 1}
ITEM_FIELDS = {"_id": 1, "order_id": 1, "menu_item_id": 1, "item_name": 1, "category": 1,
               "quantity": 1, "line_total": 1}
MENU_FIELDS = {"_id": 1, "name": 1, "category": 1, "is_available": 1}


def _ml():
    from demand import service  # imported lazily: ml_module is added to sys.path by create_app
    return service


def load_inputs(db):
    """orders + order_items + menu_items -> (order-line DataFrame, menu DataFrame)."""
    svc = _ml()
    orders = list(db.orders.find({}, ORDER_FIELDS))
    items = list(db.order_items.find({}, ITEM_FIELDS))
    menu = svc.normalize_menu(list(db.menu_items.find({}, MENU_FIELDS)))
    if not orders:
        raise svc.DataValidationError("There are no orders yet, so there is nothing to learn from.")
    return svc.build_orders_dataframe(orders, items), menu


def model_path():
    return current_app.config["ML_MODEL_PATH"]


def generate_forecast(db, target_date=None) -> dict:
    """Predict per-item demand, store it in `forecasts` (replacing that day's), return it."""
    df, menu = load_inputs(db)
    svc = _ml()
    result = svc.predict_next_day(df, menu=menu, target_date=target_date, model_path=model_path())
    trained_to = (svc.model_info(model_path()).get("training_data_range") or [None, None])[1]
    if trained_to and result["prediction_date"] <= trained_to:
        result["in_sample"] = True
        result["warnings"].append(
            f"The model was trained on sales up to {trained_to}, which includes {result['prediction_date']}. "
            "A forecast made after the fact for that day looks better than a real one; "
            "true accuracy comes from forecasts saved before the day.")
    now = utcnow()
    records = [{**r, "generated_at": now} for r in result["predictions"]]
    db.forecasts.delete_many({"prediction_date": result["prediction_date"]})
    if records:
        db.forecasts.insert_many(records)
    db.forecast_runs.insert_one({k: v for k, v in result.items() if k != "predictions"} | {"created_at": now})
    return result


def stored_forecast(db, prediction_date: str | None = None) -> dict | None:
    """The forecast saved for ``prediction_date`` (default: the newest one)."""
    if prediction_date is None:
        latest = db.forecasts.find_one(sort=[("prediction_date", -1)])
        if latest is None:
            return None
        prediction_date = latest["prediction_date"]
    rows = list(db.forecasts.find({"prediction_date": prediction_date}, {"_id": 0}).sort(
        "predicted_next_day_quantity", -1))
    if not rows:
        return None
    run = db.forecast_runs.find_one({"prediction_date": prediction_date}, {"_id": 0}, sort=[("created_at", -1)])
    return {**(run or {}), "prediction_date": prediction_date, "predictions": rows}


def analytics(db) -> dict:
    df, menu = load_inputs(db)
    return _ml().get_analytics(df, menu=menu)


def retrain(db) -> dict:
    if not _train_lock.acquire(blocking=False):
        from app.utils import ApiError
        raise ApiError("Training is already running; try again in a minute", 409)
    try:
        df, menu = load_inputs(db)
        return _ml().train_from_dataframe(df, menu=menu, model_path=model_path())
    finally:
        _train_lock.release()


def model_info() -> dict:
    return _ml().model_info(model_path())


def accuracy(db) -> dict:
    df, menu = load_inputs(db)
    forecasts = list(db.forecasts.find({}, {"_id": 0}).sort("generated_at", 1))
    return _ml().compare_forecasts_to_actuals(forecasts, df, menu=menu)


# ------------------------------------------------------------------ today's numbers
def _local_day_bounds_utc(tz_name: str):
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(tz_name)
    now_local = datetime.now(tz)
    start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    start = start_local.astimezone(timezone.utc).replace(tzinfo=None)
    return start, start + timedelta(days=1), start_local.date().isoformat()


def today_summary(db, tz_name: str = "Asia/Kolkata") -> dict:
    start, end, day = _local_day_bounds_utc(tz_name)
    orders = list(db.orders.find({"created_at": {"$gte": start, "$lt": end}}, {"status": 1, "total_amount": 1}))
    by_status: dict = {}
    for o in orders:
        by_status[o["status"]] = by_status.get(o["status"], 0) + 1
    live_ids = [o["_id"] for o in orders if o["status"] != "cancelled"]
    item_qty: dict = {}
    for line in db.order_items.find({"order_id": {"$in": live_ids}}, {"item_name": 1, "quantity": 1}):
        item_qty[line["item_name"]] = item_qty.get(line["item_name"], 0) + int(line.get("quantity") or 0)
    return {
        "date": day,
        "orders": len(orders),
        "by_status": by_status,
        "revenue": round(sum(o.get("total_amount", 0) for o in orders if o["status"] != "cancelled"), 2),
        "open_orders": sum(by_status.get(s, 0) for s in ("pending", "in_preparation", "ready")),
        "items_sold": sorted(({"item_name": k, "quantity": v} for k, v in item_qty.items()),
                             key=lambda r: -r["quantity"]),
    }

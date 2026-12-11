"""Admin dashboard and ML (demand forecasting) endpoints."""
from flask import Blueprint, jsonify, request

from app.auth import admin_required
from app.db import get_db
from app.services import forecast_service as fs
from app.utils import ApiError, to_json

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/dashboard")
@admin_required
def dashboard():
    db = get_db()
    return jsonify({"today": fs.today_summary(db), "forecast": to_json(fs.stored_forecast(db))})


@bp.post("/forecast")
@admin_required
def forecast():
    """Generate (and store) the ML forecast. Body: {"target_date": "YYYY-MM-DD"} (optional)."""
    data = request.get_json(silent=True) or {}
    return jsonify(to_json(fs.generate_forecast(get_db(), data.get("target_date") or None)))


@bp.get("/forecasts")
@admin_required
def forecasts():
    """Stored forecast for ?date=YYYY-MM-DD (default: the newest)."""
    result = fs.stored_forecast(get_db(), request.args.get("date"))
    if result is None:
        raise ApiError("No forecast stored yet. Generate one first.", 404)
    return jsonify(to_json(result))


@bp.get("/demand-analytics")
@admin_required
def demand_analytics():
    return jsonify(fs.analytics(get_db()))


@bp.post("/retrain")
@admin_required
def retrain():
    return jsonify(fs.retrain(get_db()))


@bp.get("/model-info")
@admin_required
def model_info():
    return jsonify(fs.model_info())


@bp.get("/forecast-accuracy")
@admin_required
def forecast_accuracy():
    return jsonify(fs.accuracy(get_db()))

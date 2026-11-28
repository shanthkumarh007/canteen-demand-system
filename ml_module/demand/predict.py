"""Next-day demand prediction with the saved model.

Run:  python -m demand.predict [--data orders.csv] [--date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from demand import academic_calendar, config
from demand.features import FEATURES, HISTORY_FEATURES, build_features_for_date
from demand.preprocessing import OrdersSource, preprocess


class ModelNotFoundError(FileNotFoundError):
    """Raised when no trained model exists yet (run demand.train first)."""


def load_model(model_path: Path = config.MODEL_PATH) -> dict:
    path = Path(model_path)
    if not path.exists():
        raise ModelNotFoundError(f"No trained model at {path}. Run `python -m demand.train` first.")
    bundle = joblib.load(path)
    if not isinstance(bundle, dict) or "model" not in bundle:
        raise ValueError(f"{path} is not a valid demand model bundle")
    return bundle


def next_operating_day(last_date, closed_weekdays=config.CLOSED_WEEKDAYS, holidays=None) -> pd.Timestamp:
    """First day after ``last_date`` that is not a closed weekday or holiday."""
    holidays = academic_calendar.holiday_dates() if holidays is None else pd.DatetimeIndex(holidays)
    d = pd.Timestamp(last_date).normalize() + pd.Timedelta(days=1)
    while d.dayofweek in closed_weekdays or d in holidays:
        d += pd.Timedelta(days=1)
    return d


def _trend(pred: float, reference: float) -> str:
    if reference is None or np.isnan(reference) or reference == 0:
        return "stable" if pred == 0 else "increasing"
    change = (pred - reference) / reference
    if change > config.TREND_THRESHOLD:
        return "increasing"
    if change < -config.TREND_THRESHOLD:
        return "decreasing"
    return "stable"


def predict_from_daily(daily: pd.DataFrame, bundle: dict, target_date=None,
                       data_is_synthetic: bool = False) -> dict:
    """Core prediction on an already-preprocessed daily demand table."""
    daily = daily.copy()
    daily["date"] = pd.to_datetime(daily["date"])
    last_date = daily["date"].max()
    target = next_operating_day(last_date) if target_date is None else pd.Timestamp(target_date).normalize()
    hist = daily[daily["date"] < target]
    model, meta = bundle["model"], bundle.get("metadata", {})
    warnings: list[str] = []
    if target.dayofweek in config.CLOSED_WEEKDAYS:
        warnings.append(f"{target:%Y-%m-%d} is a normally closed day; prediction may be unreliable.")
    cal = academic_calendar.load_calendar()
    status = academic_calendar.describe_date(target, cal)
    if status["academic_period"] == "holiday":
        warnings.append(f"{target:%Y-%m-%d} is a holiday ({status['academic_event']}); the canteen is normally closed.")
    if cal.empty or target > cal["end_date"].max():
        warnings.append("Prediction date is beyond the academic calendar; assuming a regular day. "
                        "Update data/academic_calendar.csv.")
    if not hist.empty and (target - hist["date"].max()).days > 7:
        warnings.append("Latest history is more than 7 days before the prediction date.")

    feats = build_features_for_date(hist, target)
    model_preds = {}
    if not feats.empty:
        ok = feats.dropna(subset=HISTORY_FEATURES)
        if not ok.empty:
            model_preds = dict(zip(ok["food_item_id"], np.clip(model.predict(ok[FEATURES]), 0, None)))

    items = (daily.drop_duplicates("food_item_id")
                  .set_index("food_item_id")[["food_item_name", "food_category"]])
    predictions = []
    for item_id, info in items.sort_index().iterrows():
        s = hist[hist["food_item_id"] == item_id].dropna(subset=["quantity"]).sort_values("date")
        n = len(s)
        recent7 = float(s["quantity"].tail(7).mean()) if n else None
        same_wd = s[(s["date"].dt.dayofweek == target.dayofweek) & (s["date"] >= target - pd.Timedelta(days=28))]
        same_wd_avg = float(same_wd["quantity"].mean()) if len(same_wd) else recent7
        entry = {"food_item_id": int(item_id), "food_item_name": info["food_item_name"],
                 "food_category": info["food_category"], "history_days": int(n)}
        if n == 0:
            entry.update(predicted_quantity=None, method="no_history")
            warnings.append(f"{info['food_item_name']}: no history before {target:%Y-%m-%d}; no prediction.")
        elif n >= config.MIN_HISTORY_DAYS and item_id in model_preds:
            entry.update(predicted_quantity=int(round(model_preds[item_id])), method="model")
        else:
            fb = float(s["quantity"].tail(config.MIN_HISTORY_DAYS).mean())
            entry.update(predicted_quantity=int(round(max(fb, 0))), method="fallback_mean")
            warnings.append(f"{info['food_item_name']}: only {n} usable history days "
                            f"(< {config.MIN_HISTORY_DAYS}) or gaps; used recent mean instead of model.")
        entry["recent_7day_avg"] = None if recent7 is None else round(recent7, 2)
        entry["same_weekday_avg"] = None if same_wd_avg is None else round(same_wd_avg, 2)
        entry["trend"] = None if entry["predicted_quantity"] is None else _trend(entry["predicted_quantity"], same_wd_avg)
        predictions.append(entry)

    valid = [p for p in predictions if p["predicted_quantity"] is not None]
    summary = {
        "most_demanded": max(valid, key=lambda p: p["predicted_quantity"])["food_item_name"] if valid else None,
        "least_demanded": min(valid, key=lambda p: p["predicted_quantity"])["food_item_name"] if valid else None,
        "total_predicted_quantity": int(sum(p["predicted_quantity"] for p in valid)),
        "increasing": [p["food_item_name"] for p in valid if p["trend"] == "increasing"],
        "decreasing": [p["food_item_name"] for p in valid if p["trend"] == "decreasing"],
        "stable": [p["food_item_name"] for p in valid if p["trend"] == "stable"],
        "trend_basis": f"prediction vs same-weekday average of last 4 weeks (+/-{config.TREND_THRESHOLD:.0%})",
    }
    return {
        "prediction_date": target.strftime("%Y-%m-%d"),
        "academic_period": status["academic_period"],
        "academic_event": status["academic_event"],
        "history_end_date": None if hist.empty else hist["date"].max().strftime("%Y-%m-%d"),
        "model_name": meta.get("model_name", type(model).__name__),
        "model_trained_at": meta.get("trained_at"),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "data_is_synthetic": bool(data_is_synthetic),
        "predictions": predictions,
        "summary": summary,
        "warnings": warnings,
    }


def predict_next_day(source: OrdersSource = config.SYNTHETIC_ORDERS_CSV, target_date=None,
                     model_path: Path = config.MODEL_PATH) -> dict:
    """Load the model, preprocess raw orders and predict each item's demand."""
    bundle = load_model(model_path)
    _, daily, summary = preprocess(source)
    return predict_from_daily(daily, bundle, target_date, summary["data_is_synthetic"])


def main(argv=None):
    from demand import report, visualize as viz

    p = argparse.ArgumentParser(description="Predict next-day demand per food item")
    p.add_argument("--data", default=str(config.SYNTHETIC_ORDERS_CSV))
    p.add_argument("--date", default=None, help="prediction date YYYY-MM-DD (default: next operating day)")
    p.add_argument("--no-plots", action="store_true")
    args = p.parse_args(argv)

    bundle = load_model()
    _, daily, summary = preprocess(args.data)
    result = predict_from_daily(daily, bundle, args.date, summary["data_is_synthetic"])
    paths = report.write_prediction_report(result, daily)
    if not args.no_plots:
        viz.plot_history_vs_forecast(daily[pd.to_datetime(daily["date"]) < result["prediction_date"]], result)
        viz.plot_item_forecast_bars(result)
    print(json.dumps(result, indent=2))
    print("\nReports:", ", ".join(str(p) for p in paths))


if __name__ == "__main__":
    main()

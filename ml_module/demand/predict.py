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


FALLBACK_RECENT = "Fallback - recent average"
FALLBACK_CATEGORY = "Fallback - category average"


def default_target_date(last_date, as_of_date=None) -> tuple[pd.Timestamp, str | None]:
    """Default prediction date and an optional warning.

    Normally the next operating day after "today" (``as_of_date``): run on
    Friday, morning or evening, it forecasts Saturday. If the newest data is
    more than config.MAX_DATA_GAP_DAYS older than today, the data is stale and
    the forecast is for the next operating day after the data instead.
    """
    last_date = pd.Timestamp(last_date).normalize()
    if as_of_date is None:
        return next_operating_day(last_date), None
    today = pd.Timestamp(as_of_date).normalize()
    gap = (today - last_date).days
    if 0 <= gap <= config.MAX_DATA_GAP_DAYS:
        return next_operating_day(today), None
    if gap > config.MAX_DATA_GAP_DAYS:
        return next_operating_day(last_date), (
            f"Latest complete order data is from {last_date:%Y-%m-%d}, {gap} days before "
            f"{today:%Y-%m-%d}; forecasting the day after the data instead of tomorrow.")
    return next_operating_day(last_date), None


def predict_from_daily(daily: pd.DataFrame, bundle: dict, target_date=None,
                       data_is_synthetic: bool = False, menu: pd.DataFrame | None = None,
                       as_of_date=None) -> dict:
    """Core prediction on an already-preprocessed daily demand table.

    Items predicted: the AVAILABLE items of ``menu`` (the live catalogue) when
    given, otherwise every item seen in the history. Strategy per item:

      model                    >= MIN_HISTORY_DAYS of history -> trained model
      Fallback - recent average  1..13 days of history -> mean of those days
      Fallback - category average no history (new menu item) -> median recent
                                 7-day average of items in the same category
    """
    daily = daily.copy()
    daily["date"] = pd.to_datetime(daily["date"])
    last_date = daily["date"].max()
    warnings: list[str] = []
    if target_date is None:
        target, stale = default_target_date(last_date, as_of_date)
        if stale:
            warnings.append(stale)
    else:
        target = pd.Timestamp(target_date).normalize()
    hist = daily[daily["date"] < target]
    model, meta = bundle["model"], bundle.get("metadata", {})
    model_name = meta.get("model_name", type(model).__name__)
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
            model_preds = dict(zip(ok["menu_item_id"], np.clip(model.predict(ok[FEATURES]), 0, None)))

    items = (daily.sort_values("date").drop_duplicates("menu_item_id", keep="last")
                  .set_index("menu_item_id")[["item_name", "category"]])
    if menu is not None:
        avail = menu[menu["is_available"]].set_index("menu_item_id")
        items = avail.rename(columns={"name": "item_name"})[["item_name", "category"]].combine_first(
            items.loc[items.index.intersection(avail.index)])
        items["category"] = items["category"].fillna("Unknown")

    recent = (hist.dropna(subset=["quantity"]).sort_values("date").groupby("menu_item_id")["quantity"]
                  .apply(lambda s: s.tail(7).mean()))
    rows = hist[["menu_item_id", "category"]].drop_duplicates("menu_item_id").set_index("menu_item_id")
    cat_of_recent = recent.to_frame("avg").join(rows)

    predictions = []
    for item_id, info in items.sort_values("item_name").iterrows():
        s = hist[hist["menu_item_id"] == item_id].dropna(subset=["quantity"]).sort_values("date")
        n = len(s)
        recent7 = float(s["quantity"].tail(7).mean()) if n else None
        same_wd = s[(s["date"].dt.dayofweek == target.dayofweek) & (s["date"] >= target - pd.Timedelta(days=28))]
        same_wd_avg = float(same_wd["quantity"].mean()) if len(same_wd) else recent7
        if n >= config.MIN_HISTORY_DAYS and item_id in model_preds:
            qty, method = model_preds[item_id], model_name
        elif n > 0:
            qty, method = float(s["quantity"].tail(config.MIN_HISTORY_DAYS).mean()), FALLBACK_RECENT
            warnings.append(f"{info['item_name']}: only {n} usable history days (< {config.MIN_HISTORY_DAYS}) "
                            "or gaps; used its recent average instead of the model.")
        else:
            peers = cat_of_recent[cat_of_recent["category"] == info["category"]]["avg"]
            pool = peers if len(peers) else cat_of_recent["avg"]
            qty, method = (float(pool.median()) if len(pool) else 0.0), FALLBACK_CATEGORY
            warnings.append(f"{info['item_name']}: new item with no sales history; used the median recent "
                            f"demand of {'other ' + str(info['category']) if len(peers) else 'all'} items.")
        qty = int(round(max(qty, 0.0)))
        predictions.append({
            "menu_item_id": str(item_id),
            "item_name": info["item_name"],
            "category": info["category"],
            "predicted_next_day_quantity": qty,
            "prediction_date": target.strftime("%Y-%m-%d"),
            "model_name": method,
            "is_fallback": method != model_name,
            "history_days": int(n),
            "recent_7day_avg": None if recent7 is None else round(recent7, 2),
            "same_weekday_avg": None if same_wd_avg is None else round(same_wd_avg, 2),
            "trend": _trend(qty, same_wd_avg) if same_wd_avg is not None else "new",
            "data_is_synthetic": bool(data_is_synthetic),
        })

    summary = {
        "most_demanded": max(predictions, key=lambda p: p["predicted_next_day_quantity"])["item_name"] if predictions else None,
        "least_demanded": min(predictions, key=lambda p: p["predicted_next_day_quantity"])["item_name"] if predictions else None,
        "total_predicted_quantity": int(sum(p["predicted_next_day_quantity"] for p in predictions)),
        "increasing": [p["item_name"] for p in predictions if p["trend"] == "increasing"],
        "decreasing": [p["item_name"] for p in predictions if p["trend"] == "decreasing"],
        "stable": [p["item_name"] for p in predictions if p["trend"] == "stable"],
        "new_items": [p["item_name"] for p in predictions if p["trend"] == "new"],
        "trend_basis": f"prediction vs same-weekday average of last 4 weeks (+/-{config.TREND_THRESHOLD:.0%})",
    }
    trained_synthetic = bool(meta.get("data_is_synthetic", False))
    if data_is_synthetic or trained_synthetic:
        warnings.insert(0, "DEMO RESULT: based on SYNTHETIC data"
                        + (" (model trained on synthetic data)" if trained_synthetic else "")
                        + "; not real canteen performance.")
    return {
        "prediction_date": target.strftime("%Y-%m-%d"),
        "model_name": model_name,
        "academic_period": status["academic_period"],
        "academic_event": status["academic_event"],
        "history_end_date": None if hist.empty else hist["date"].max().strftime("%Y-%m-%d"),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "data_is_synthetic": bool(data_is_synthetic),
        "model_info": {
            "model_name": model_name,
            "trained_at": meta.get("trained_at"),
            "trained_on_synthetic_data": trained_synthetic,
            "training_data_range": meta.get("training_data_range"),
            "selection_metric": meta.get("selection_metric"),
            "validation_metrics": meta.get("validation_metrics"),
            "test_metrics": meta.get("test_metrics_selected"),
            "metrics_note": meta.get("metrics_note"),
        },
        "predictions": predictions,
        "summary": summary,
        "warnings": warnings,
    }


def predict_next_day(source: OrdersSource = config.SYNTHETIC_DIR, target_date=None,
                     model_path: Path = config.MODEL_PATH, menu=None, as_of=None) -> dict:
    """Load the model, preprocess the orders and predict each menu item's demand."""
    bundle = load_model(model_path)
    _, daily, summary = preprocess(source, menu=menu, as_of=as_of)
    return predict_from_daily(daily, bundle, target_date, summary["data_is_synthetic"], summary["_menu"],
                              summary["as_of_date"])


def main(argv=None):
    from demand import report, visualize as viz

    p = argparse.ArgumentParser(description="Predict next-day demand per food item")
    p.add_argument("--data", default=str(config.SYNTHETIC_DIR))
    p.add_argument("--date", default=None, help="prediction date YYYY-MM-DD (default: next operating day)")
    p.add_argument("--no-plots", action="store_true")
    args = p.parse_args(argv)

    bundle = load_model()
    _, daily, summary = preprocess(args.data)
    result = predict_from_daily(daily, bundle, args.date, summary["data_is_synthetic"], summary["_menu"],
                                summary["as_of_date"])
    paths = report.write_prediction_report(result, daily)
    if not args.no_plots:
        viz.plot_history_vs_forecast(daily[pd.to_datetime(daily["date"]) < result["prediction_date"]], result)
        viz.plot_item_forecast_bars(result)
    print(json.dumps(result, indent=2))
    print("\nReports:", ", ".join(str(p) for p in paths))


if __name__ == "__main__":
    main()

# AI/ML Module: Next-Day Food Demand Estimation

This is the Member 3 module of the *Automated Food Ordering and Demand Estimation System* (BCI586 Mini Project, SVIT). It learns from past canteen orders and predicts how many of **each menu item** will be needed on the next operating day.

- **Built for:** the project's **Flask + MongoDB** backend.
- **No database access:** the module never connects to a database. It has no MySQL, SQL or PyMongo connection code.
- **How the backend uses it:** the backend reads its own `orders`, `order_items` and `menu_items` collections, passes them in as pandas DataFrames, and stores the result in its `forecasts` collection.

> **Data notice:** no real order history exists yet. `data/raw/synthetic/` holds **SYNTHETIC** demo collections from `demand/data_generator.py`.
> Every demo order has `data_source = "SYNTHETIC"`. Every prediction made from it, or from a model trained on it, carries `data_is_synthetic: true` and a "DEMO RESULT" warning.
> The metrics below are demo figures, **not** real canteen accuracy.

## Setup

Use Python 3.9–3.12.

```bash
cd ml_module
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Run (demo data)

```bash
.venv/bin/python -m demand.data_generator      # 1. SYNTHETIC orders / order_items / menu_items CSVs
.venv/bin/python -m demand.train               # 2. clean, analyse, compare models, save the best
.venv/bin/python -m demand.predict             # 3. next-day prediction + report + charts
.venv/bin/python -m demand.predict --date 2026-12-01
.venv/bin/python -m demand.calendar_impact     # with vs without academic-calendar features
.venv/bin/python -m demand.forecast_eval       # forecast vs actual (simulated live run, demo)
.venv/bin/python -m pytest -q                  # 4. tests (49)
```

`train` and `predict` read `data/raw/synthetic/` by default. `--data <folder>` points them at a folder holding `orders.csv`, `order_items.csv` and `menu_items.csv`, for example a `mongoexport --type=csv` of the real collections.

## Input data (exact schema)

### MongoDB collections used

| Collection | Fields read |
|---|---|
| `orders` | `_id`, `status`, `created_at`, `total_amount` (optional) |
| `order_items` | `_id` (optional), `order_id`, `menu_item_id`, `item_name`, `category`, `quantity`, `line_total` (optional) |
| `menu_items` | `_id`, `name`, `category`, `is_available` |

### Order-line DataFrame (`df`)

Build it with `build_orders_dataframe(orders, order_items)`. It joins `order_items.order_id` to `orders._id` and takes `status` and `created_at` **from the parent order**. You get one row per order line:

| Column | Type | Required | Notes |
|---|---|---|---|
| `order_id` | str | ✅ | `orders._id` as a 24-char hex string (ObjectIds are converted) |
| `created_at` | datetime / ISO string | ✅ | From the order. Naive values are treated as **UTC** (PyMongo's default) and converted to **Asia/Kolkata** before cutting days |
| `status` | str | ✅ | `pending`, `in_preparation`, `ready`, `delivered`, `cancelled` |
| `menu_item_id` | str | ✅ | `order_items.menu_item_id`: the item's identity |
| `item_name` | str | ✅ (may be null) | Filled from `menu_items.name` when missing; the menu name always wins |
| `category` | str | ✅ (may be null) | Filled from `menu_items.category` |
| `quantity` | int | ✅ | Must be > 0 and a whole number; other rows are dropped |
| `order_item_id` | str | optional | `order_items._id`: used to detect duplicate documents |
| `line_total`, `total_amount` | float | optional | Used for revenue in analytics |
| `data_source` | str | optional | `"SYNTHETIC"` marks demo data |

Status rules:
- **Counted as demand:** `pending`, `in_preparation`, `ready`, `delivered` (and `completed`).
- **Excluded:** `cancelled`.
- **Unknown statuses** are excluded and counted in the cleaning summary.

### Menu DataFrame (`menu`)

Build it with `normalize_menu(menu_items)`. The columns are `menu_item_id` (str), `name` (str), `category` (str) and `is_available` (bool; missing means `True`).

The menu is optional but recommended. Without it, the module predicts only for items that appear in the orders. With it, the module:
- predicts only for **available** items, including **new items with no sales yet**
- uses the menu's names and categories

Samples:
- `examples/sample_input_orders_dataframe.csv` and `examples/sample_input_menu.csv` are example inputs.
- `examples/sample_prediction_output.json` is a full example result.

## Backend integration (Flask + PyMongo)

Add the `ml_module/` folder to `PYTHONPATH`, or put it next to the backend, then:

```python
from flask import jsonify
from demand import service
from demand.service import (DataValidationError, ModelNotFoundError,
                            build_orders_dataframe, normalize_menu)

@app.errorhandler(DataValidationError)   # bad input or too little history to train
def _bad_data(e):
    return jsonify({"error": str(e)}), 400

@app.errorhandler(ModelNotFoundError)    # no trained model yet: call /api/admin/retrain first
def _no_model(e):
    return jsonify({"error": str(e)}), 503

def _load_inputs():
    orders = list(db.orders.find({}, {"_id": 1, "status": 1, "created_at": 1, "total_amount": 1}))
    order_items = list(db.order_items.find({}, {"_id": 1, "order_id": 1, "menu_item_id": 1, "item_name": 1,
                                                 "category": 1, "quantity": 1, "line_total": 1}))
    menu = normalize_menu(list(db.menu_items.find({}, {"_id": 1, "name": 1, "category": 1, "is_available": 1})))
    return build_orders_dataframe(orders, order_items), menu

@app.post("/api/admin/forecast")
def forecast():
    df, menu = _load_inputs()
    result = service.predict_next_day(df, menu=menu)           # optional: target_date="2026-12-10"
    records = [dict(r) for r in result["predictions"]]         # insert_many adds _id to the dicts it gets
    db.forecasts.delete_many({"prediction_date": result["prediction_date"]})
    db.forecasts.insert_many(records)
    return jsonify(result)

@app.get("/api/admin/demand-analytics")
def demand_analytics():
    df, menu = _load_inputs()
    return jsonify(service.get_analytics(df, menu=menu))

@app.post("/api/admin/retrain")        # e.g. weekly, once there is enough real history
def retrain():
    df, menu = _load_inputs()
    return jsonify(service.train_from_dataframe(df, menu=menu))

@app.get("/api/admin/model-info")
def model_info():
    return jsonify(service.model_info())

@app.get("/api/admin/forecast-accuracy")   # stored forecasts vs what was really sold
def forecast_accuracy():
    df, menu = _load_inputs()
    forecasts = list(db.forecasts.find({}, {"_id": 0}))
    return jsonify(service.compare_forecasts_to_actuals(forecasts, df, menu=menu))
```

| Function | Returns |
|---|---|
| `predict_next_day(df, menu=None, target_date=None, as_of=None)` | The forecast (below). The default date is **tomorrow**: the next operating day after today |
| `get_analytics(df, menu=None, as_of=None)` | Totals, most and least popular items, weekday/weekend, category share, monthly totals, last 30 days |
| `train_from_dataframe(df, menu=None, as_of=None)` | Retrains, saves `models/demand_model.joblib`, and returns metadata with metrics. Raises `DataValidationError` if there is too little history (about 90 operating days with full features, roughly 4 months) |
| `model_info()` | The saved model's name, training range, validation and test metrics, and whether it was trained on synthetic data |
| `compare_forecasts_to_actuals(forecasts, df, menu=None, as_of=None)` | How good the stored forecasts were: each forecast vs what was really sold that day (see below) |

- **`as_of`** is "now" (default: the current time in Asia/Kolkata). Leave it out in the backend.
- **Today's orders:** before `config.CLOSING_TIME` (18:00) today is unfinished, so its orders are ignored and the forecast uses history up to yesterday. From closing time on, today counts as a finished day and is used.
- **Prediction date:** with no `target_date`, the forecast is always for tomorrow, morning or evening (a Sunday or holiday is skipped). Run on Friday, it forecasts Saturday.
- **Stale data:** if the newest orders are more than `config.MAX_DATA_GAP_DAYS` (7) days old, the forecast is for the day after the data, with a warning. This is what happens with the demo data.
- **Errors:** `DataValidationError` (bad input, too little history) and `ModelNotFoundError` (no model trained yet) can be imported from `demand.service`. The Flask example above turns them into 400 and 503 responses.

### Prediction output

One record per available menu item, ready to insert into the `forecasts` collection:

```json
{
  "prediction_date": "2026-11-28",
  "model_name": "Random Forest",
  "academic_period": "regular",
  "academic_event": null,
  "history_end_date": "2026-11-27",
  "data_is_synthetic": true,
  "model_info": {"model_name": "Random Forest", "trained_on_synthetic_data": true,
                 "selection_metric": "CV_MAE_mean (time-series cross-validation MAE)",
                 "validation_metrics": {"CV_MAE_mean": 12.95, "CV_MAE_std": 2.18},
                 "test_metrics": {"MAE": 12.05, "RMSE": 16.76, "WAPE": 0.22, "R2": 0.76},
                 "metrics_note": "Metrics were computed on SYNTHETIC demo data and are NOT real-world accuracy."},
  "predictions": [
    {"menu_item_id": "a8d103f753ee50d4f81aa410", "item_name": "Idli", "category": "Breakfast",
     "predicted_next_day_quantity": 38, "prediction_date": "2026-11-28", "model_name": "Random Forest",
     "is_fallback": false, "history_days": 450, "recent_7day_avg": 51.86, "same_weekday_avg": 30.0,
     "trend": "increasing", "data_is_synthetic": true}
  ],
  "summary": {"most_demanded": "Tea", "least_demanded": "Juice", "total_predicted_quantity": 398,
              "increasing": ["..."], "decreasing": ["..."], "stable": ["..."], "new_items": ["Masala Puri"]},
  "warnings": ["DEMO RESULT: based on SYNTHETIC data (model trained on synthetic data); not real canteen performance.", "..."]
}
```

Quantities are always **non-negative whole numbers**.

### Fallback strategy (new items or too little history)

| Item's sales history | `model_name` in the record | Prediction |
|---|---|---|
| ≥ 14 operating days | e.g. `Random Forest` | The trained model |
| 1–13 days | `Fallback - recent average` | Mean of its available days |
| None (new menu item) | `Fallback - category average` | Median recent 7-day average of the other items in the same category (all items if the category has none) |

Fallback records have `is_fallback: true` and a line in `warnings`.

### Forecast vs actual (real-world accuracy)

Training measures accuracy on past data. `compare_forecasts_to_actuals` measures it on the forecasts the app **really made**: it takes the records stored in `forecasts` and compares each with what was sold that day.

- **Which forecasts count:** only finished days (after closing time) are compared. Future days are counted as `awaiting_actuals`, and closed days as `skipped`.
- **No sales:** if an item had no sales on an open day, it counts as **0 sold**.
- **Re-runs:** if the forecast for a day was re-run, the last record is used.

```json
{
  "compared": 187, "awaiting_actuals": 0, "skipped": 0, "date_range": ["2026-11-03", "2026-11-27"],
  "overall": {"MAE": 12.7, "RMSE": 17.0, "WAPE": 0.233, "accuracy_pct": 76.7, "bias": -0.76,
              "total_predicted": 10062, "total_actual": 10204,
              "over_forecast_units": 1116, "under_forecast_units": 1258},
  "by_item":   [{"item_name": "Dosa", "MAE": 24.6, "total_predicted": 1594, "total_actual": 1736, "...": "..."}],
  "by_date":   [{"date": "2026-11-27", "total_predicted": 592, "total_actual": 656, "...": "..."}],
  "by_method": [{"model_name": "Random Forest", "MAE": 12.9, "...": "..."}],
  "rows":      [{"prediction_date": "2026-11-27", "item_name": "Tea", "predicted": 143, "actual": 177, "error": -34}]
}
```

How to read the fields:

| Field | Meaning |
|---|---|
| `accuracy_pct` | 100% − WAPE: the share of units forecast correctly |
| `bias` | Average error per item-day. Above 0 means the forecasts are too high (risk of waste); below 0 means too low (risk of shortage) |
| `over_forecast_units` / `under_forecast_units` | Total units over- or under-forecast: possible waste and possible shortage |

**Demo:** `python -m demand.forecast_eval` simulates the live app on the synthetic data. It trains a temporary model on data before the last 20 operating days, forecasts each of those days one day ahead, compares, and writes `reports/forecast_vs_actual.json` and figure 18. Demo result: MAE 12.7, accuracy 77%, close to the training test MAE of 12.05.

**This is synthetic data.** Real accuracy comes from running this endpoint after a few weeks of real forecasts.

## How it works

| Stage | File | What it does |
|---|---|---|
| MongoDB input | `mongo_input.py` | Joins `orders` and `order_items`, converts ObjectIds to strings, normalises `menu_items`. |
| Preprocessing | `preprocessing.py` | Several steps, in order: (1) drops orphan lines (no parent order) and bad dates; (2) converts UTC to the local day; (3) drops the **incomplete current day**; (4) fills names and categories from the menu; (5) removes duplicate `order_items` documents (same `_id`), while the same item twice in one order is **summed**, not dropped; (6) drops missing, ≤0 or fractional quantities; (7) excludes cancelled orders; (8) builds a daily total per `menu_item_id` on a continuous operating-day calendar. Writes `reports/preprocessing_summary.json`. |
| EDA | `eda.py` | Totals, most and least popular items, average daily demand, category share, weekday vs weekend, daily/weekly/monthly trends. Writes figures 01–10. |
| Features | `features.py` | Calendar: day_of_week, day_of_month, month, day_of_year, is_weekend. Academic: is_semester_break, is_exam_period, break_share_last_7, exam_share_last_7. History: lag_1 (previous day), lag_7, lag_14, roll_mean_7, roll_mean_14, roll_std_7. Item: `menu_item_id` and `category`, one-hot encoded. |
| Academic calendar | `academic_calendar.py` | Reads the configurable `data/academic_calendar.csv`. |
| Models | `models.py` | 7-day-average baseline, Linear Regression and Random Forest. Each is one global model across items. |
| Training | `train.py` | Chronological hold-out of the last 60 operating days. 5-fold expanding-window time-series CV on the training part, also used to tune the RF. The model with the lowest **validation (CV) MAE** is chosen; the hold-out test and a 4-block rolling backtest are reported as final checks. The chosen model is refit on all data and saved with **Joblib**. |
| Prediction | `predict.py` | Builds features for the target date from earlier data only, applies the model or a fallback, rounds and clips to non-negative integers. |
| Reports | `report.py`, `visualize.py` | `prediction_report.md/.csv`, `latest_prediction.json`, figures 11–17. |
| Forecast vs actual | `forecast_eval.py` | Stored forecasts compared with real sales: overall, per item, per day and per method. Writes figure 18. |

### Zero-sales days
- **Inside an item's life,** an open day with no sales for an available item counts as **0 demand**. An item's life runs from its first sale to the last complete day.
- **Items marked unavailable** in `menu_items` stop at their last sale. Days when the item wasn't offered aren't counted as zero demand.
- **Closed days** (Sundays and calendar holidays) are removed, not zero-filled.
- **Gaps in collection:** if data collection had gaps, set `config.ASSUME_COMPLETE_PERIOD = False`. Missing days then stay unknown instead of becoming zero.

### Academic calendar (exams, breaks, holidays)
Canteen demand depends heavily on the college calendar: it drops by about two-thirds in semester breaks, and in exams meals dip while tea and coffee rise. A model that only looks at recent sales is always a week late at the start and end of each break. So the module reads **`data/academic_calendar.csv`**:

```csv
start_date,end_date,type,name
2026-12-07,2026-12-19,exam,Odd semester exams 2026
2026-12-21,2027-01-03,semester_break,Winter break 2026-27
2026-11-09,2026-11-10,holiday,Deepavali
```

| type | effect |
|---|---|
| `semester_break` | Sets `is_semester_break = 1` on those dates |
| `exam` | Sets `is_exam_period = 1` on those dates |
| `holiday` | The canteen is **closed**: the day is removed from the series (like a Sunday) and skipped when choosing the next prediction day |

- **`break_share_last_7` and `exam_share_last_7`** give the share of the previous 7 open days that were break or exam days. They tell the model it's at the *start* of a break (flag on, share 0, so recent averages are too high) or the *end* (flag off, share high, so recent averages are too low).
- **No leakage:** the calendar is published in advance, so using it for the prediction date is allowed. The share features use only earlier days, which the tests check.
- **`lag_7` and `lag_14` with holidays:** if the same weekday last week was a holiday, the latest open day before it is used instead.
- **Prediction output:** each prediction includes `academic_period` (`regular` / `exam` / `semester_break` / `holiday`) and `academic_event`. There's a warning if the date is a holiday or falls past the end of the calendar.
- **Keeping it current:** the admin must keep the file up to date, including future terms. The dates in the current file are **approximate examples**, so replace them with the official SVIT calendar.

### Missing dates and closed days
- Sunday is configured as closed (`config.CLOSED_WEEKDAYS`), and calendar holidays are closed too. Closed days are left out of the series instead of being counted as zero sales.
- `config.ASSUME_COMPLETE_PERIOD = True` means an open day with no orders for an item counts as 0 sold.
- Set it to `False` for real data with collection gaps. Gaps then stay unknown (NaN), are never zero-filled, and affected rows are skipped.
- An item's series starts at its first sale, so items added later are not padded with zeros.

### Leakage prevention
- Each history feature for date *d* is computed from values strictly before *d*: the code shifts by 1 before any rolling window.
- `build_features_for_date` drops all rows on or after the target date before building features.
- The splits are time-ordered, never random.
- These rules are enforced by the tests in `tests/test_features.py` and `tests/test_models.py`.

## Current results (SYNTHETIC demo data, not real-world accuracy)

### Model selection

The model is chosen by validation MAE (5-fold time-series CV). The hold-out test covers 2026-09-12 to 2026-11-27: 60 operating days × the 9 items with full history.

| model | Validation MAE (CV mean ± std) | Test MAE | Test RMSE | Test WAPE | Test R² | Backtest MAE |
|---|---|---|---|---|---|---|
| **Random Forest** (selected) | **12.95 ± 2.18** | **12.05** | 16.76 | 22.0% | 0.76 | 12.02 |
| Linear Regression | 14.02 ± 3.68 | 12.50 | 17.18 | 22.9% | 0.75 | 12.49 |
| Baseline (7-day avg) | 14.09 ± 1.23 | 14.64 | 20.01 | 26.8% | 0.66 | 14.64 |

### Effect of the academic calendar (`python -m demand.calendar_impact`)

This is a rolling-origin backtest over the last 12 months: refit every 28 days, then predict the next 28. The window includes both breaks and both exam periods. Figures are MAE.

| segment | Baseline | LinReg, no calendar | **LinReg + calendar** | RF, no calendar | **RF + calendar** |
|---|---|---|---|---|---|
| All days | 14.32 | 14.45 | **12.84** (−11%) | 13.40 | **12.72** (−5%) |
| Break days + transitions | 12.63 | 19.31 | **13.56** (−30%) | 15.75 | **12.97** (−18%) |
| Exam days | 12.86 | 11.46 | **11.18** | 11.08 | **10.79** |
| Regular days | 14.90 | 13.38 | **12.78** | 12.96 | **12.80** |

What these results show:
- On demo data, Random Forest beats the 7-day average by about 2.6 units per item-day, with Linear Regression close behind. The calendar features help most around breaks.
- On break days the simple baseline is about as good, because volumes are low then.
- Per-item R² is low (0.07 to 0.43) even though overall R² is 0.76, because most of the overall R² comes from items selling at different levels. See `reports/per_item_metrics.csv`.
- **These figures only show the pipeline works.** Real accuracy is known only after training on real orders, ideally 2–3 months of them.

### Metric limitations
- **MAE** (validation MAE is used for selection): average error in units, easy to explain to canteen staff. It doesn't show whether we over- or under-predict, and it weights a miss on Tea the same as a miss on Sandwich.
- **RMSE**: penalises big misses more, such as Friday Biryani peaks. It is sensitive to outliers and dominated by high-volume items.
- **R²**: share of variance explained. It can look good just because items differ in level, it is not in units, and it can be negative for a single item.
- **WAPE**: total error divided by total sales. It doesn't depend on scale, but it hides how errors are spread across items.
- **All metrics here come from synthetic data.** They show the pipeline works but say nothing about accuracy in the real canteen. Re-evaluate once real orders build up (at least 2–3 months).

## Outputs

- `models/demand_model.joblib` and `model_metadata.json`: the saved model, its name, training range, metrics and parameters.
- `data/processed/daily_demand.csv`: the clean daily series.
- `data/academic_calendar.csv`: semester breaks, exams and holidays, maintained by the admin.
- `data/raw/synthetic/`: SYNTHETIC `orders.csv`, `order_items.csv`, `menu_items.csv`.
- `examples/`: sample input DataFrames and a sample prediction output.
- `reports/`: these files:
  - `preprocessing_summary.json` and `eda_summary.json`
  - `calendar_feature_impact.csv` / `.md`
  - `model_comparison.csv` / `.md` and `per_item_metrics.csv`
  - `test_predictions.csv` and the `feature_importance_*.csv` files
  - `latest_prediction.json` and `prediction_report.md` / `.csv`
  - `forecast_vs_actual.json` (demo)
- `reports/figures/`:

| # | chart |
|---|---|
| 01–03 | daily / weekly / monthly trend |
| 04–05 | weekday profile, weekday vs weekend |
| 06–07 | item popularity, most / least popular |
| 08 | category distribution |
| 09 | item × weekday heatmap |
| 10 | per-item trends |
| 11 | model comparison |
| 12–13 | actual vs predicted |
| 14a/b | feature importance |
| 15 | residual analysis |
| 16 | history vs forecast |
| 17 | item-wise historical vs predicted |
| 18 | forecast vs actual, daily totals (demo) |

In every forecast chart, history is drawn in blue and predictions in orange with dashed lines or hatching, labelled "Predicted".

## Limitations and next steps
- Calendar dates are approximate examples. Load the official SVIT academic calendar before using real data.
- Events outside the calendar (fests, sports days, strikes) are not modelled yet. They could be added as another calendar `type`.
- It predicts one day ahead only.
- `created_at` is assumed to be UTC, which is PyMongo's default. If the backend saved local times with `datetime.now()`, set `config.NAIVE_DATETIME_TZ = "Asia/Kolkata"`.
- Retrain regularly (weekly) as real data builds up.

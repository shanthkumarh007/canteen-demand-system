# AI/ML Module: Next-Day Food Demand Estimation

Member 3 module of the *Automated Food Ordering and Demand Estimation System* (BCI586 Mini Project, SVIT).
The module learns from historical canteen orders and predicts how many units of each food item will be needed on the next operating day.
It runs on its own and plugs into the Flask + MySQL backend through three functions in `demand/service.py`.

> **Data notice:** no real order history exists yet.
> `data/raw/synthetic_orders.csv` is **SYNTHETIC** data made by `demand/data_generator.py`.
> Every row has `data_source = SYNTHETIC`, and every report and prediction carries `data_is_synthetic: true`.
> Swap in real MySQL exports when they are available. The code does not change.

## Setup

```bash
cd ml_module
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Run

```bash
.venv/bin/python -m demand.data_generator      # 1. create SYNTHETIC orders
.venv/bin/python -m demand.train               # 2. preprocess, EDA, compare models, save best
.venv/bin/python -m demand.predict             # 3. next-day prediction + report + charts
.venv/bin/python -m demand.predict --date 2026-12-01
.venv/bin/python -m pytest -q                  # 4. tests
```

To use a real export, add `--data path/to/orders.csv` to `train` or `predict`.

## Data contract (agree with Member 2)

There is one row per **order line**, with these columns:

| column | type | notes |
|---|---|---|
| order_id | int | |
| order_date | date `YYYY-MM-DD` | |
| food_item_id | int | |
| food_item_name | str | filled from catalogue if missing |
| food_category | str | Breakfast / Meals / Snacks / Beverages |
| quantity | int > 0 | invalid values are dropped |
| unit_price, total_price | number | |
| order_status | str | only `completed`/`delivered`/`served` count as demand. `cancelled` and `pending` are excluded |

Example SQL for the backend (adjust table names to the final schema):

```sql
SELECT o.order_id, DATE(o.created_at) AS order_date, oi.food_item_id,
       f.name AS food_item_name, f.category AS food_category,
       oi.quantity, oi.unit_price, oi.quantity * oi.unit_price AS total_price,
       o.status AS order_status
FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
JOIN food_items f ON f.food_item_id = oi.food_item_id;
```

## Backend integration (Member 2)

```python
import pandas as pd
from flask import jsonify
from demand import service          # add ml_module/ to PYTHONPATH

@app.get("/api/admin/demand-prediction")
def demand_prediction():
    df = pd.read_sql(ORDERS_SQL, db_engine)
    return jsonify(service.predict_next_day(df))           # optional: target_date="2026-12-01"

@app.get("/api/admin/demand-analytics")
def demand_analytics():
    return jsonify(service.get_analytics(pd.read_sql(ORDERS_SQL, db_engine)))

@app.post("/api/admin/retrain")                            # e.g. weekly
def retrain():
    return jsonify(service.train_from_dataframe(pd.read_sql(ORDERS_SQL, db_engine)))
```

`service.model_info()` returns the saved model's name, metrics and training range.

Prediction response:

```json
{
  "prediction_date": "2026-11-28",
  "history_end_date": "2026-11-27",
  "model_name": "Random Forest",
  "data_is_synthetic": true,
  "predictions": [
    {"food_item_id": 7, "food_item_name": "Tea", "food_category": "Beverages",
     "predicted_quantity": 121, "same_weekday_avg": 103.5, "recent_7day_avg": 113.71,
     "trend": "increasing", "method": "model", "history_days": 467}
  ],
  "summary": {"most_demanded": "Tea", "least_demanded": "Sandwich",
              "total_predicted_quantity": 391, "increasing": ["..."], "decreasing": ["..."]},
  "warnings": []
}
```

`method` is one of three values:
- `model`: the trained model made the prediction.
- `fallback_mean`: the item has fewer than 14 days of usable history, so the module used the recent mean.
- `no_history`: the item has no history, so `predicted_quantity` is `null`.

## How it works

| Stage | File | What it does |
|---|---|---|
| Preprocessing | `preprocessing.py` | Parses dates; drops bad dates, exact duplicates and duplicate order+item rows; fills name/category from the catalogue; drops missing, zero, negative or fractional quantities; removes cancelled and pending orders; aggregates to a daily total per item on a continuous operating-day calendar. Writes `reports/preprocessing_summary.json`. |
| EDA | `eda.py` | Totals, most and least popular items, average daily demand, category share, weekday vs weekend, daily, weekly and monthly trends. Writes `reports/eda_summary.json` and figures 01–10. |
| Features | `features.py` | Calendar features: day_of_week, day_of_month, month, day_of_year, is_weekend. History features: lag_1, lag_7, lag_14, roll_mean_7, roll_mean_14, roll_std_7. Item features: food_item_name and food_category, one-hot encoded. |
| Models | `models.py` | 7-day-average baseline, Linear Regression and Random Forest. Each is one global model for all items. |
| Training | `train.py` | Chronological hold-out of the last 60 operating days, 5-fold expanding-window CV on the training part (also used to tune the RF), a 4-block rolling backtest, selection by lowest **test MAE**, then a refit on all data and save. |
| Prediction | `predict.py` | Loads the model, builds features for the target date from earlier data only, then rounds and clips predictions to non-negative integers. |
| Reports | `report.py`, `visualize.py` | `prediction_report.md/.csv`, `latest_prediction.json` and figures 11–17. |

### Missing dates and closed days
- Sunday is configured as closed (`config.CLOSED_WEEKDAYS`). Closed days are left out of the series instead of being counted as zero sales.
- `config.ASSUME_COMPLETE_PERIOD = True` means an open day with no orders for an item counts as 0 sold.
- Set it to `False` for real data with collection gaps. Gaps then stay unknown (NaN), are never zero-filled, and affected rows are skipped.
- An item's series starts at its first sale, so items added later are not padded with zeros.

### Leakage prevention
- Each history feature for date *d* is computed from values strictly before *d*: the code shifts by 1 before any rolling window.
- `build_features_for_date` drops all rows on or after the target date before building features.
- The splits are time-ordered, never random.
- These rules are enforced by the tests in `tests/test_features.py` and `tests/test_models.py`.

## Current results (SYNTHETIC data)

Test period: 2026-09-19 to 2026-11-27 (60 operating days × 9 items).

| model | MAE | RMSE | R² | WAPE | CV MAE (mean ± std) | Backtest MAE |
|---|---|---|---|---|---|---|
| **Random Forest** (selected) | **11.70** | 15.91 | 0.78 | 21.0% | 13.91 ± 1.77 | 11.72 |
| Linear Regression | 12.15 | 16.10 | 0.78 | 21.8% | 14.91 ± 2.62 | 12.10 |
| Baseline (7-day avg) | 13.67 | 18.21 | 0.71 | 24.5% | 13.88 ± 1.45 | 13.67 |

What these results show:
- On the hold-out test and in the backtest, Random Forest is best by about 1 to 2 units per item-day.
- In cross-validation the simple baseline does about as well as Random Forest. Those CV folds include semester breaks, which no model can foresee from calendar features alone. So the ML gain is real but modest.
- Per-item R² is low (−0.08 to 0.32), even though overall R² is 0.78. Most of the overall R² comes from items selling at very different levels, not from predicting day-to-day swings. See `reports/per_item_metrics.csv`.
- The most important features are roll_mean_7, lag_1, the item and day_of_week (figure 14b).

### Metric limitations
- **MAE** (used for selection): average error in units, easy to explain to canteen staff. It doesn't show whether we over- or under-predict, and it weights a miss on Tea the same as a miss on Sandwich.
- **RMSE**: penalises big misses more, such as Friday Biryani peaks. It is sensitive to outliers and dominated by high-volume items.
- **R²**: share of variance explained. It can look good just because items differ in level, it is not in units, and it can be negative for a single item.
- **WAPE**: total error divided by total sales. It doesn't depend on scale, but it hides how errors are spread across items.
- **All metrics here come from synthetic data.** They show the pipeline works but say nothing about accuracy in the real canteen. Re-evaluate once real orders build up (at least 2–3 months).

## Outputs

- `models/demand_model.joblib` and `model_metadata.json`: the saved model, its name, training range, metrics and parameters.
- `data/processed/daily_demand.csv`: the clean daily series.
- `reports/`: these files:
  - `preprocessing_summary.json` and `eda_summary.json`
  - `model_comparison.csv` / `.md` and `per_item_metrics.csv`
  - `test_predictions.csv` and the `feature_importance_*.csv` files
  - `latest_prediction.json` and `prediction_report.md` / `.csv`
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

In every forecast chart, history is drawn in blue and predictions in orange with dashed lines or hatching, labelled "Predicted".

## Limitations and next steps
- The model doesn't know about the academic calendar (breaks, exams, holidays), so it lags at the start and end of breaks. Adding a holiday/exam flag from the college calendar is the most valuable next feature.
- It predicts one day ahead only.
- Retrain regularly (weekly) as real data builds up.

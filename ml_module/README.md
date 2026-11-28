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
.venv/bin/python -m demand.calendar_impact     # with vs without academic-calendar features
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
  "academic_period": "regular",
  "academic_event": null,
  "history_end_date": "2026-11-27",
  "model_name": "Random Forest",
  "data_is_synthetic": true,
  "predictions": [
    {"food_item_id": 7, "food_item_name": "Tea", "food_category": "Beverages",
     "predicted_quantity": 96, "same_weekday_avg": 92.5, "recent_7day_avg": 136.0,
     "trend": "stable", "method": "model", "history_days": 450}
  ],
  "summary": {"most_demanded": "Tea", "least_demanded": "Juice",
              "total_predicted_quantity": 351, "increasing": ["..."], "decreasing": ["..."]},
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
| Features | `features.py` | Calendar features: day_of_week, day_of_month, month, day_of_year, is_weekend. **Academic features:** is_semester_break, is_exam_period, break_share_last_7, exam_share_last_7. History features: lag_1, lag_7, lag_14, roll_mean_7, roll_mean_14, roll_std_7. Item features: food_item_name and food_category, one-hot encoded. |
| Academic calendar | `academic_calendar.py` | Loads `data/academic_calendar.csv` (semester breaks, exams, holidays). Holidays are closed days. |
| Models | `models.py` | 7-day-average baseline, Linear Regression and Random Forest. Each is one global model for all items. |
| Training | `train.py` | Chronological hold-out of the last 60 operating days, 5-fold expanding-window CV on the training part (also used to tune the RF), a 4-block rolling backtest, selection by lowest **test MAE**, then a refit on all data and save. |
| Prediction | `predict.py` | Loads the model, builds features for the target date from earlier data only, then rounds and clips predictions to non-negative integers. |
| Reports | `report.py`, `visualize.py` | `prediction_report.md/.csv`, `latest_prediction.json` and figures 11–17. |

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

## Current results (SYNTHETIC data)

### Model selection (60-day chronological hold-out)

Test period: 2026-09-12 to 2026-11-27 (60 operating days × 9 items).

| model | MAE | RMSE | R² | WAPE | CV MAE (mean ± std) | Backtest MAE |
|---|---|---|---|---|---|---|
| **Random Forest** (selected) | **12.02** | 16.77 | 0.76 | 21.9% | 12.97 ± 2.20 | 12.03 |
| Linear Regression | 12.50 | 17.17 | 0.75 | 22.8% | 14.00 ± 3.62 | 12.49 |
| Baseline (7-day avg) | 14.62 | 20.00 | 0.66 | 26.7% | 14.10 ± 1.23 | 14.62 |

### Effect of the academic calendar (`python -m demand.calendar_impact`)

This is a rolling-origin backtest over the last 12 months (2025-12-02 to 2026-11-27): refit every 28 days, then predict the next 28. Unlike the hold-out above, this window includes both breaks and both exam periods. Figures are MAE.

| segment | Baseline | LinReg, no calendar | **LinReg + calendar** | RF, no calendar | **RF + calendar** |
|---|---|---|---|---|---|
| All days | 14.32 | 14.46 | **12.85** (−11%) | 13.44 | **12.76** (−5%) |
| Break days + transitions | 12.62 | 19.28 | **13.55** (−30%) | 15.86 | **13.05** (−18%) |
| Exam days | 12.89 | 11.50 | **11.21** | 11.11 | **10.70** |
| Regular days | 14.89 | 13.40 | **12.80** | 12.97 | **12.85** |

What these results show:
- The calendar features help most where they should, at the start and end of breaks: Linear Regression's error there falls by about 30%.
- On break days the simple baseline is still slightly better (12.6). Volumes are very low then, and a flat recent average is hard to beat. On every other kind of day the ML models with the calendar win.
- On the hold-out, Random Forest beats the baseline by about 2.6 units per item-day, and Linear Regression comes a close second.
- These numbers aren't directly comparable with earlier runs. Adding holidays regenerated the synthetic data.
- Per-item R² is low (0.07 to 0.42) even though overall R² is 0.76. Most of the overall R² comes from items selling at very different levels. See `reports/per_item_metrics.csv`.

### Metric limitations
- **MAE** (used for selection): average error in units, easy to explain to canteen staff. It doesn't show whether we over- or under-predict, and it weights a miss on Tea the same as a miss on Sandwich.
- **RMSE**: penalises big misses more, such as Friday Biryani peaks. It is sensitive to outliers and dominated by high-volume items.
- **R²**: share of variance explained. It can look good just because items differ in level, it is not in units, and it can be negative for a single item.
- **WAPE**: total error divided by total sales. It doesn't depend on scale, but it hides how errors are spread across items.
- **All metrics here come from synthetic data.** They show the pipeline works but say nothing about accuracy in the real canteen. Re-evaluate once real orders build up (at least 2–3 months).

## Outputs

- `models/demand_model.joblib` and `model_metadata.json`: the saved model, its name, training range, metrics and parameters.
- `data/processed/daily_demand.csv`: the clean daily series.
- `data/academic_calendar.csv`: semester breaks, exams and holidays, maintained by the admin.
- `reports/`: these files:
  - `preprocessing_summary.json` and `eda_summary.json`
  - `calendar_feature_impact.csv` / `.md`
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
- Calendar dates are approximate examples. Load the official SVIT academic calendar before using real data.
- Events outside the calendar (fests, sports days, strikes) are not modelled yet. They could be added as another calendar `type`.
- It predicts one day ahead only.
- Retrain regularly (weekly) as real data builds up.

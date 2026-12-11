# Next-day demand prediction report

> **Note:** built from **SYNTHETIC** development data, not real canteen sales.


- Prediction date: **2026-11-28** (academic period: regular)
- Model: **Random Forest** (trained 2026-12-09T23:45:38)
- Validation MAE: 12.9546 | Metrics were computed on SYNTHETIC demo data and are NOT real-world accuracy.
- History used up to: 2026-11-27
- Generated: 2026-12-11T20:27:47

## Part A - Historical observations (recorded sales, last 4 weeks to 2026-11-27)

| item_name | last_4wk_total | last_4wk_daily_avg | last_day_qty |
|---|---|---|---|
| Tea | 2750 | 125.0 | 177 |
| Dosa | 1865 | 84.8 | 80 |
| Coffee | 1503 | 68.3 | 80 |
| Biryani | 1078 | 49.0 | 101 |
| Idli | 1031 | 46.9 | 46 |
| Fried Rice | 753 | 34.2 | 41 |
| Sandwich | 692 | 31.5 | 38 |
| Poori | 649 | 29.5 | 45 |
| Juice | 529 | 24.0 | 28 |
| Pav Bhaji | 180 | 22.5 | 20 |

## Part B - Predicted demand for 2026-11-28 (FORECAST, not actual sales)

| menu_item_id | item_name | category | predicted_next_day_quantity | same_weekday_avg | recent_7day_avg | trend | model_name |
|---|---|---|---|---|---|---|---|
| cf358d090496f84359c11661 | Tea | Beverages | 95 | 94.0 | 135.86 | stable | Random Forest |
| 6e5038d711f2ee8326c79c3a | Dosa | Breakfast | 53 | 51.0 | 84.43 | stable | Random Forest |
| 9229d4af1d68a79e80233bee | Coffee | Beverages | 49 | 37.25 | 70.29 | increasing | Random Forest |
| a8d103f753ee50d4f81aa410 | Idli | Breakfast | 38 | 30.0 | 51.86 | increasing | Random Forest |
| b132c787ffd0cdf02a4d9468 | Biryani | Meals | 32 | 38.25 | 52.29 | decreasing | Random Forest |
| 6295a6d1055ae96f9d037759 | Masala Puri | Snacks | 29 |  |  | new | Fallback - category average |
| 3185199301c62455b8473169 | Fried Rice | Meals | 22 | 18.0 | 33.14 | increasing | Random Forest |
| 547a1a468375fbd1fd47ba61 | Pav Bhaji | Snacks | 22 | 22.0 | 22.43 | stable | Fallback - recent average |
| 7300529d564642c76e61890c | Poori | Breakfast | 20 | 20.5 | 31.57 | stable | Random Forest |
| ef95984dd0fa18483915cc53 | Sandwich | Snacks | 20 | 17.0 | 36.29 | increasing | Random Forest |
| 0abb2a0888b97b5ba08bc3f7 | Juice | Beverages | 18 | 15.75 | 28.29 | increasing | Random Forest |

### Prediction summary

- Most demanded item: **Tea**
- Least demanded item: **Juice**
- Total predicted quantity: **398**
- Increasing demand: Coffee, Fried Rice, Idli, Juice, Sandwich
- Decreasing demand: Biryani
- Trend basis: prediction vs same-weekday average of last 4 weeks (+/-10%)

### Warnings

- DEMO RESULT: based on SYNTHETIC data (model trained on synthetic data); not real canteen performance.
- Latest complete order data is from 2026-11-27, 14 days before 2026-12-11; forecasting the day after the data instead of tomorrow.
- Masala Puri: new item with no sales history; used the median recent demand of other Snacks items.
- Pav Bhaji: only 8 usable history days (< 14) or gaps; used its recent average instead of the model.

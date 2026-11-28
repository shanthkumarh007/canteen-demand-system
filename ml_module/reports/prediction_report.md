# Next-day demand prediction report

> **Note:** built from **SYNTHETIC** development data, not real canteen sales.


- Prediction date: **2026-11-28** (academic period: regular)
- Model: **Random Forest** (trained 2026-11-28T16:13:36)
- History used up to: 2026-11-27
- Generated: 2026-11-28T16:13:38

## Part A - Historical observations (recorded sales, last 4 weeks to 2026-11-27)

| food_item_name | last_4wk_total | last_4wk_daily_avg | last_day_qty |
|---|---|---|---|
| Tea | 2746 | 124.8 | 177 |
| Dosa | 1869 | 85.0 | 80 |
| Coffee | 1503 | 68.3 | 80 |
| Biryani | 1077 | 49.0 | 101 |
| Idli | 1031 | 46.9 | 46 |
| Fried Rice | 753 | 34.2 | 41 |
| Sandwich | 693 | 31.5 | 38 |
| Poori | 652 | 29.6 | 45 |
| Juice | 532 | 24.2 | 28 |

## Part B - Predicted demand for 2026-11-28 (FORECAST, not actual sales)

| food_item_id | food_item_name | food_category | predicted_quantity | same_weekday_avg | recent_7day_avg | trend | method |
|---|---|---|---|---|---|---|---|
| 7 | Tea | Beverages | 96 | 92.5 | 136.0 | stable | model |
| 1 | Dosa | Breakfast | 54 | 51.0 | 84.43 | stable | model |
| 8 | Coffee | Beverages | 50 | 37.0 | 70.43 | increasing | model |
| 2 | Idli | Breakfast | 38 | 30.0 | 51.86 | increasing | model |
| 4 | Biryani | Meals | 32 | 38.5 | 52.29 | decreasing | model |
| 5 | Fried Rice | Meals | 21 | 18.0 | 32.86 | increasing | model |
| 6 | Sandwich | Snacks | 21 | 16.5 | 36.71 | increasing | model |
| 3 | Poori | Breakfast | 20 | 21.25 | 31.86 | stable | model |
| 9 | Juice | Beverages | 19 | 15.75 | 28.43 | increasing | model |

### Prediction summary

- Most demanded item: **Tea**
- Least demanded item: **Juice**
- Total predicted quantity: **351**
- Increasing demand: Idli, Fried Rice, Sandwich, Coffee, Juice
- Decreasing demand: Biryani
- Trend basis: prediction vs same-weekday average of last 4 weeks (+/-10%)

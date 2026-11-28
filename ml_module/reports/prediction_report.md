# Next-day demand prediction report

> **Note:** built from **SYNTHETIC** development data, not real canteen sales.


- Prediction date: **2026-11-28**
- Model: **Random Forest** (trained 2026-11-28T15:52:49)
- History used up to: 2026-11-27
- Generated: 2026-11-28T15:52:50

## Part A - Historical observations (recorded sales, last 4 weeks to 2026-11-27)

| food_item_name | last_4wk_total | last_4wk_daily_avg | last_day_qty |
|---|---|---|---|
| Tea | 2991 | 124.6 | 133 |
| Dosa | 1876 | 78.2 | 122 |
| Coffee | 1802 | 75.1 | 73 |
| Biryani | 1172 | 48.8 | 59 |
| Idli | 1087 | 45.3 | 41 |
| Poori | 900 | 37.5 | 49 |
| Fried Rice | 840 | 35.0 | 48 |
| Juice | 701 | 29.2 | 51 |
| Sandwich | 656 | 27.3 | 32 |

## Part B - Predicted demand for 2026-11-28 (FORECAST, not actual sales)

| food_item_id | food_item_name | food_category | predicted_quantity | same_weekday_avg | recent_7day_avg | trend | method |
|---|---|---|---|---|---|---|---|
| 7 | Tea | Beverages | 121 | 103.5 | 113.71 | increasing | model |
| 1 | Dosa | Breakfast | 59 | 43.75 | 81.0 | increasing | model |
| 8 | Coffee | Beverages | 55 | 47.5 | 82.29 | increasing | model |
| 2 | Idli | Breakfast | 30 | 27.25 | 41.14 | increasing | model |
| 3 | Poori | Breakfast | 30 | 28.5 | 41.57 | stable | model |
| 4 | Biryani | Meals | 30 | 33.75 | 55.29 | decreasing | model |
| 5 | Fried Rice | Meals | 30 | 23.25 | 40.71 | increasing | model |
| 9 | Juice | Beverages | 19 | 16.25 | 33.14 | increasing | model |
| 6 | Sandwich | Snacks | 17 | 14.75 | 30.0 | increasing | model |

### Prediction summary

- Most demanded item: **Tea**
- Least demanded item: **Sandwich**
- Total predicted quantity: **391**
- Increasing demand: Dosa, Idli, Fried Rice, Sandwich, Tea, Coffee, Juice
- Decreasing demand: Biryani
- Trend basis: prediction vs same-weekday average of last 4 weeks (+/-10%)

# Model comparison (SYNTHETIC data)

Chronological hold-out: last 60 operating days (2026-09-12 to 2026-11-27). Selected by lowest test MAE: **Random Forest**.

| model | MAE | RMSE | R2 | WAPE | CV_MAE_mean | CV_MAE_std | Backtest_MAE_mean |
|---|---|---|---|---|---|---|---|
| Random Forest | 12.019 | 16.765 | 0.761 | 0.219 | 12.97 | 2.199 | 12.03 |
| Linear Regression | 12.504 | 17.169 | 0.749 | 0.228 | 13.998 | 3.618 | 12.486 |
| Baseline (7-day avg) | 14.62 | 19.995 | 0.66 | 0.267 | 14.098 | 1.228 | 14.62 |

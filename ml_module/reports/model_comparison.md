# Model comparison (SYNTHETIC data)

Chronological hold-out: last 60 operating days (2026-09-19 to 2026-11-27). Selected by lowest test MAE: **Random Forest**.

| model | MAE | RMSE | R2 | WAPE | CV_MAE_mean | CV_MAE_std | Backtest_MAE_mean |
|---|---|---|---|---|---|---|---|
| Random Forest | 11.699 | 15.906 | 0.78 | 0.21 | 13.906 | 1.768 | 11.715 |
| Linear Regression | 12.146 | 16.095 | 0.775 | 0.218 | 14.906 | 2.619 | 12.1 |
| Baseline (7-day avg) | 13.674 | 18.213 | 0.712 | 0.245 | 13.88 | 1.449 | 13.674 |

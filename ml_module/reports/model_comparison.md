# Model comparison (SYNTHETIC data)

Chronological hold-out: last 60 operating days (2026-09-12 to 2026-11-27). Selected by lowest validation (time-series CV) MAE: **Random Forest**.

| model | MAE | RMSE | R2 | WAPE | CV_MAE_mean | CV_MAE_std | Backtest_MAE_mean |
|---|---|---|---|---|---|---|---|
| Random Forest | 12.05 | 16.757 | 0.762 | 0.22 | 12.955 | 2.179 | 12.023 |
| Linear Regression | 12.505 | 17.184 | 0.75 | 0.228 | 14.015 | 3.68 | 12.486 |
| Baseline (7-day avg) | 14.643 | 20.007 | 0.66 | 0.268 | 14.088 | 1.23 | 14.643 |

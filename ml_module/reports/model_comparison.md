# Model comparison (SYNTHETIC data)

Chronological hold-out: last 60 operating days (2026-04-06 to 2026-06-13). Selected by lowest validation (time-series CV) MAE: **Baseline (7-day avg)**.

| model | MAE | RMSE | R2 | WAPE | CV_MAE_mean | CV_MAE_std | Backtest_MAE_mean |
|---|---|---|---|---|---|---|---|
| Baseline (7-day avg) | 0.113 | 0.354 | -0.11 | 1.821 | 0.117 | 0.038 | 0.114 |
| Random Forest | 0.156 | 0.342 | -0.037 | 2.505 | 0.143 | 0.052 | 0.18 |
| Linear Regression | 0.078 | 0.341 | -0.033 | 1.25 | 0.214 | 0.152 | 0.133 |

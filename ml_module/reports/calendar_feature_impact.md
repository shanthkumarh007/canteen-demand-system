# Academic calendar feature impact (MAE, lower is better)

Rolling-origin backtest 2025-12-02 to 2026-11-27: refit every 28 days, predict the next 28.

| segment | Baseline (7-day avg) | Linear Regression - no calendar | Linear Regression + calendar | Random Forest - no calendar | Random Forest + calendar | rows |
|---|---|---|---|---|---|---|
| All days | 14.32 | 14.45 | 12.84 | 13.4 | 12.72 | 2709.0 |
| Break days + transitions | 12.63 | 19.31 | 13.56 | 15.75 | 12.97 | 540.0 |
| Exam days | 12.86 | 11.46 | 11.18 | 11.08 | 10.79 | 162.0 |
| Regular days | 14.9 | 13.38 | 12.78 | 12.96 | 12.8 | 2007.0 |

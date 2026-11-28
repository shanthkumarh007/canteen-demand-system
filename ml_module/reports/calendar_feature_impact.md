# Academic calendar feature impact (MAE, lower is better)

Rolling-origin backtest 2025-12-02 to 2026-11-27: refit every 28 days, predict the next 28.

| segment | Baseline (7-day avg) | Linear Regression - no calendar | Linear Regression + calendar | Random Forest - no calendar | Random Forest + calendar | rows |
|---|---|---|---|---|---|---|
| All days | 14.32 | 14.46 | 12.85 | 13.44 | 12.76 | 2709.0 |
| Break days + transitions | 12.62 | 19.28 | 13.55 | 15.86 | 13.05 | 540.0 |
| Exam days | 12.89 | 11.5 | 11.21 | 11.11 | 10.7 | 162.0 |
| Regular days | 14.89 | 13.4 | 12.8 | 12.97 | 12.85 | 2007.0 |

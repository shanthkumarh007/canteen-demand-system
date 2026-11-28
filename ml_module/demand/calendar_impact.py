"""Does the academic calendar help? Ablation study.

Trains Linear Regression and Random Forest WITH and WITHOUT the academic
calendar features and compares them in a rolling-origin backtest over the
last 12 months (refit every 28 days, predict the next 28 days). This window
includes a winter break, a summer break and two exam periods, unlike the
60-day hold-out used for model selection.

Run:  python -m demand.calendar_impact
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from demand import config, models
from demand.features import (ACADEMIC_FEATURES, CALENDAR_FEATURES, CATEGORICAL_FEATURES,
                             HISTORY_FEATURES, training_frame)
from demand.preprocessing import preprocess
from demand.report import markdown_table

WITHOUT = CALENDAR_FEATURES + HISTORY_FEATURES
WITH = CALENDAR_FEATURES + ACADEMIC_FEATURES + HISTORY_FEATURES
RF_PARAMS = {"n_estimators": 200, "max_depth": 12, "min_samples_leaf": 5}
COLUMNS = {"Baseline": "Baseline (7-day avg)",
           "lr_without": "Linear Regression - no calendar", "lr_with": "Linear Regression + calendar",
           "rf_without": "Random Forest - no calendar", "rf_with": "Random Forest + calendar"}


def _segment(df: pd.DataFrame) -> pd.Series:
    in_transition = (df["break_share_last_7"] > 0) & (df["break_share_last_7"] < 1)
    return pd.Series(np.select([(df["is_semester_break"] == 1) | in_transition, df["is_exam_period"] == 1],
                               ["Break days + transitions", "Exam days"], "Regular days"), index=df.index)


def run(data_source=config.SYNTHETIC_ORDERS_CSV, months: int = 12, step_days: int = 28,
        reports_dir=config.REPORTS_DIR) -> pd.DataFrame:
    _, daily, _ = preprocess(data_source)
    frame = training_frame(daily)
    end = frame["date"].max()
    origins = pd.date_range(end - pd.Timedelta(days=30 * months), end, freq=f"{step_days}D")
    origins = origins.append(pd.DatetimeIndex([end + pd.Timedelta(days=1)]))  # include the final partial block
    parts = []
    for start, stop in zip(origins[:-1], origins[1:]):
        tr, te = frame[frame["date"] < start], frame[(frame["date"] >= start) & (frame["date"] < stop)]
        if te.empty or tr.empty:
            continue
        out = te[["date", "quantity", "is_semester_break", "is_exam_period", "break_share_last_7"]].copy()
        out["Baseline"] = te["roll_mean_7"]
        for key, make in (("lr", models.make_linear_regression), ("rf", models.make_random_forest)):
            for tag, feats in (("without", WITHOUT), ("with", WITH)):
                kw = RF_PARAMS if key == "rf" else {}
                m = make(numeric_features=feats, **kw).fit(tr[feats + CATEGORICAL_FEATURES], tr["quantity"])
                out[f"{key}_{tag}"] = np.clip(m.predict(te[feats + CATEGORICAL_FEATURES]), 0, None)
        parts.append(out)
    res = pd.concat(parts)
    res["segment"] = _segment(res)

    def mae(g):
        return pd.Series({COLUMNS[c]: (g["quantity"] - g[c]).abs().mean() for c in COLUMNS} | {"rows": len(g)})

    table = pd.concat([mae(res).rename("All days")] + [mae(g).rename(k) for k, g in res.groupby("segment")], axis=1).T
    table = table.round(2).rename_axis("segment").reset_index()
    reports_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(reports_dir / "calendar_feature_impact.csv", index=False)
    period = f"{res['date'].min():%Y-%m-%d} to {res['date'].max():%Y-%m-%d}"
    (reports_dir / "calendar_feature_impact.md").write_text(
        "# Academic calendar feature impact (MAE, lower is better)\n\n"
        f"Rolling-origin backtest {period}: refit every {step_days} days, predict the next {step_days}.\n\n"
        + markdown_table(table) + "\n")
    print(f"Rolling-origin backtest {period} (MAE, lower is better)")
    print(table.to_string(index=False))
    return table


if __name__ == "__main__":
    run()

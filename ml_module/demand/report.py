"""Prediction report generation (JSON + CSV + Markdown).

Historical observations and future predictions are written in clearly
separated sections so nobody mistakes a forecast for recorded sales.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from demand import config


def markdown_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r.values) + " |")
    return "\n".join(lines)


def write_prediction_report(prediction: dict, daily: pd.DataFrame,
                            reports_dir: Path = config.REPORTS_DIR) -> list[Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    date = prediction["prediction_date"]
    hist = daily.copy()
    hist["date"] = pd.to_datetime(hist["date"])
    hist = hist[hist["date"] < date].dropna(subset=["quantity"])
    last_day = hist["date"].max()
    last4w = hist[hist["date"] > last_day - pd.Timedelta(days=28)]
    hist_tbl = (last4w.groupby("item_name")["quantity"]
                      .agg(last_4wk_total="sum", last_4wk_daily_avg="mean").round(1).reset_index())
    hist_tbl = hist_tbl.merge(
        hist[hist["date"] == last_day][["item_name", "quantity"]].rename(columns={"quantity": "last_day_qty"}),
        on="item_name", how="left")

    pred_df = pd.DataFrame(prediction["predictions"])
    cols = ["menu_item_id", "item_name", "category", "predicted_next_day_quantity",
            "same_weekday_avg", "recent_7day_avg", "trend", "model_name"]
    pred_df = pred_df[cols].sort_values("predicted_next_day_quantity", ascending=False, na_position="last")

    json_path = reports_dir / "latest_prediction.json"
    json_path.write_text(json.dumps(prediction, indent=2))
    csv_path = reports_dir / "prediction_report.csv"
    out = pred_df.assign(prediction_date=date, record_type="PREDICTED")
    out.to_csv(csv_path, index=False)

    s = prediction["summary"]
    synthetic = ("> **Note:** built from **SYNTHETIC** development data, not real canteen sales.\n\n"
                 if prediction["data_is_synthetic"] else "")
    md = [
        f"# Next-day demand prediction report\n",
        synthetic,
        f"- Prediction date: **{date}** "
        f"(academic period: {prediction.get('academic_period', 'regular')}"
        f"{' - ' + prediction['academic_event'] if prediction.get('academic_event') else ''})",
        f"- Model: **{prediction['model_name']}** (trained {prediction['model_info'].get('trained_at')})",
        f"- Validation MAE: {(prediction['model_info'].get('validation_metrics') or {}).get('CV_MAE_mean')}"
        f" | {prediction['model_info'].get('metrics_note') or ''}",
        f"- History used up to: {prediction['history_end_date']}",
        f"- Generated: {prediction['generated_at']}\n",
        f"## Part A - Historical observations (recorded sales, last 4 weeks to {last_day:%Y-%m-%d})\n",
        markdown_table(hist_tbl.sort_values("last_4wk_total", ascending=False)),
        f"\n## Part B - Predicted demand for {date} (FORECAST, not actual sales)\n",
        markdown_table(pred_df),
        "\n### Prediction summary\n",
        f"- Most demanded item: **{s['most_demanded']}**",
        f"- Least demanded item: **{s['least_demanded']}**",
        f"- Total predicted quantity: **{s['total_predicted_quantity']}**",
        f"- Increasing demand: {', '.join(s['increasing']) or 'none'}",
        f"- Decreasing demand: {', '.join(s['decreasing']) or 'none'}",
        f"- Trend basis: {s['trend_basis']}",
    ]
    if prediction["warnings"]:
        md += ["\n### Warnings\n"] + [f"- {w}" for w in prediction["warnings"]]
    md_path = reports_dir / "prediction_report.md"
    md_path.write_text("\n".join(md) + "\n")
    return [json_path, csv_path, md_path]

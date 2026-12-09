"""Exploratory data analysis: summary statistics + EDA figures."""
from __future__ import annotations

import pandas as pd

from demand import config, visualize as viz


def compute_eda(clean: pd.DataFrame, daily: pd.DataFrame) -> dict:
    """Key statistics of the cleaned (fulfilled) order history."""
    d = daily.dropna(subset=["quantity"]).copy()
    d["date"] = pd.to_datetime(d["date"])
    per_day_total = d.groupby("date")["quantity"].sum()
    item_tot = d.groupby("item_name")["quantity"].sum().sort_values(ascending=False)
    item_avg = d.groupby("item_name")["quantity"].mean().sort_values(ascending=False)
    cat = d.groupby("category")["quantity"].sum().sort_values(ascending=False)
    is_weekend = per_day_total.index.dayofweek >= 5
    monthly = per_day_total.resample("MS").sum()
    weekday_avg = per_day_total.groupby(per_day_total.index.dayofweek).mean()

    return {
        "date_range": [d["date"].min().strftime("%Y-%m-%d"), d["date"].max().strftime("%Y-%m-%d")],
        "operating_days": int(per_day_total.size),
        "total_orders": int(clean["order_id"].nunique()),
        "total_order_lines": int(len(clean)),
        "total_quantity_sold": int(d["quantity"].sum()),
        "total_revenue": float(clean["line_total"].sum()) if "line_total" in clean.columns else None,
        "average_daily_demand": round(float(per_day_total.mean()), 2),
        "most_popular_items": item_tot.head(3).astype(int).to_dict(),
        "least_popular_items": item_tot.tail(3).astype(int).to_dict(),
        "item_total_quantity": item_tot.astype(int).to_dict(),
        "item_average_daily_demand": item_avg.round(2).to_dict(),
        "category_quantity": cat.astype(int).to_dict(),
        "category_share_pct": (cat / cat.sum() * 100).round(2).to_dict(),
        "weekday_avg_daily_demand": {viz.WEEKDAYS[k]: round(float(v), 2) for k, v in weekday_avg.items()},
        "weekday_vs_weekend_avg": {
            "weekday": round(float(per_day_total[~is_weekend].mean()), 2),
            "weekend": round(float(per_day_total[is_weekend].mean()), 2) if is_weekend.any() else None,
        },
        "monthly_total_quantity": {k.strftime("%Y-%m"): int(v) for k, v in monthly.items()},
    }


def make_eda_figures(daily: pd.DataFrame, out_dir=config.FIGURES_DIR) -> list[str]:
    d = daily.dropna(subset=["quantity"]).copy()
    d["date"] = pd.to_datetime(d["date"])
    paths = [viz.plot_daily_trend(d, out_dir)]
    paths += viz.plot_weekly_monthly(d, out_dir)
    paths += viz.plot_weekday_profile(d, out_dir)
    paths += viz.plot_item_popularity(d, out_dir)
    paths.append(viz.plot_category_share(d, out_dir))
    paths.append(viz.plot_item_weekday_heatmap(d, out_dir))
    paths.append(viz.plot_item_small_multiples(d, out_dir))
    return paths

"""Static Matplotlib/Seaborn charts for EDA, model evaluation and forecasts.

Style rules: one y-axis per chart, a single neutral hue when bars are already
labelled on the axis, fixed colours per model (never by rank), and forecasts
always drawn differently from history (orange + dashed/hatched + "Predicted").
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402

from demand import config  # noqa: E402

BLUE, ORANGE, AQUA, YELLOW = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
GRID, INK, MUTED = "#e4e3dd", "#2b2b29", "#6b6a63"
HISTORY_COLOR, FORECAST_COLOR = BLUE, ORANGE
MODEL_COLORS = {"Baseline (7-day avg)": AQUA, "Linear Regression": BLUE, "Random Forest": ORANGE}
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

sns.set_theme(style="whitegrid", rc={
    "axes.edgecolor": GRID, "grid.color": GRID, "axes.labelcolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.titleweight": "bold",
    "axes.titlesize": 12, "font.size": 10, "lines.linewidth": 2,
    "axes.spines.top": False, "axes.spines.right": False,
})


def save(fig, name: str, out_dir: Path = config.FIGURES_DIR) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{name}.png"
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return str(path)


def _hbar(ax, labels, values, color=BLUE, fmt="{:,.0f}"):
    ax.barh(labels, values, color=color, height=0.6)
    for y, v in enumerate(values):
        ax.text(v, y, " " + fmt.format(v), va="center", color=INK, fontsize=9)
    ax.grid(axis="y", visible=False)


# ----------------------------------------------------------------------- EDA
def plot_daily_trend(daily: pd.DataFrame, out_dir=config.FIGURES_DIR) -> str:
    total = daily.groupby("date")["quantity"].sum()
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(total.index, total.values, color="#9ec5f4", linewidth=1, label="Daily total")
    ax.plot(total.index, total.rolling(7).mean(), color=BLUE, label="7-day moving average")
    ax.set(title="Historical daily demand (all items)", xlabel="Date", ylabel="Quantity sold")
    ax.legend(frameon=False)
    return save(fig, "01_daily_demand_trend", out_dir)


def plot_weekly_monthly(daily: pd.DataFrame, out_dir=config.FIGURES_DIR) -> list[str]:
    s = daily.groupby("date")["quantity"].sum()
    weekly = s.resample("W-SAT").sum()
    monthly = s.resample("MS").sum()
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(weekly.index, weekly.values, color=BLUE, marker="o", markersize=3)
    ax.set(title="Weekly demand (total quantity per week)", xlabel="Week ending", ylabel="Quantity")
    p1 = save(fig, "02_weekly_trend", out_dir)
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.bar(monthly.index.strftime("%b %y"), monthly.values, color=BLUE, width=0.7)
    ax.set(title="Monthly demand (total quantity per month)", xlabel="Month", ylabel="Quantity")
    ax.tick_params(axis="x", rotation=45)
    p2 = save(fig, "03_monthly_trend", out_dir)
    return [p1, p2]


def plot_weekday_profile(daily: pd.DataFrame, out_dir=config.FIGURES_DIR) -> list[str]:
    s = daily.groupby("date")["quantity"].sum().to_frame()
    s["dow"] = s.index.dayofweek
    prof = s.groupby("dow")["quantity"].mean()
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar([WEEKDAYS[i] for i in prof.index], prof.values, color=BLUE, width=0.6)
    ax.set(title="Average daily demand by weekday", ylabel="Avg quantity / day")
    p1 = save(fig, "04_weekday_profile", out_dir)

    s["type"] = np.where(s["dow"] >= 5, "Weekend (Sat)", "Weekday (Mon-Fri)")
    ww = s.groupby("type")["quantity"].mean()
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(ww.index, ww.values, color=[BLUE, AQUA], width=0.5)
    for x, v in enumerate(ww.values):
        ax.text(x, v, f"{v:,.0f}", ha="center", va="bottom", color=INK)
    ax.set(title="Weekday vs weekend average demand", ylabel="Avg quantity / day")
    p2 = save(fig, "05_weekday_vs_weekend", out_dir)
    return [p1, p2]


def plot_item_popularity(daily: pd.DataFrame, out_dir=config.FIGURES_DIR) -> list[str]:
    tot = daily.groupby("food_item_name")["quantity"].sum().sort_values()
    fig, ax = plt.subplots(figsize=(8, 5))
    _hbar(ax, tot.index, tot.values)
    ax.set(title="Food-item-wise total demand (most popular at top)", xlabel="Total quantity sold")
    p1 = save(fig, "06_item_popularity", out_dir)

    top, bottom = tot.tail(3)[::-1], tot.head(3)
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.5))
    _hbar(axes[0], top.index[::-1], top.values[::-1], color=BLUE)
    axes[0].set(title="Most popular items", xlabel="Total quantity")
    _hbar(axes[1], bottom.index[::-1], bottom.values[::-1], color=MUTED)
    axes[1].set(title="Least popular items", xlabel="Total quantity")
    p2 = save(fig, "07_most_least_popular", out_dir)
    return [p1, p2]


def plot_category_share(daily: pd.DataFrame, out_dir=config.FIGURES_DIR) -> str:
    cat = daily.groupby("food_category")["quantity"].sum().sort_values()
    share = cat / cat.sum() * 100
    fig, ax = plt.subplots(figsize=(7, 3.5))
    _hbar(ax, share.index, share.values, fmt="{:.1f}%")
    ax.set(title="Food category distribution (share of quantity)", xlabel="% of total quantity")
    return save(fig, "08_category_distribution", out_dir)


def plot_item_weekday_heatmap(daily: pd.DataFrame, out_dir=config.FIGURES_DIR) -> str:
    d = daily.assign(dow=pd.to_datetime(daily["date"]).dt.dayofweek)
    piv = d.pivot_table(index="food_item_name", columns="dow", values="quantity", aggfunc="mean")
    piv.columns = [WEEKDAYS[c] for c in piv.columns]
    piv = piv.loc[piv.mean(axis=1).sort_values(ascending=False).index]
    fig, ax = plt.subplots(figsize=(8, 5))
    sns.heatmap(piv, annot=True, fmt=".0f", cmap="Blues", cbar_kws={"label": "Avg quantity"},
                linewidths=2, linecolor="white", ax=ax)
    ax.set(title="Item-wise ordering pattern by weekday", xlabel="", ylabel="")
    return save(fig, "09_item_weekday_heatmap", out_dir)


def plot_item_small_multiples(daily: pd.DataFrame, out_dir=config.FIGURES_DIR) -> str:
    items = daily.groupby("food_item_name")["quantity"].sum().sort_values(ascending=False).index
    fig, axes = plt.subplots(3, 3, figsize=(13, 8), sharex=True)
    for ax, item in zip(axes.flat, items):
        s = daily[daily["food_item_name"] == item].set_index("date")["quantity"]
        ax.plot(s.index, s.rolling(7).mean(), color=BLUE, linewidth=1.5)
        ax.set_title(item, fontsize=10)
        ax.tick_params(axis="x", rotation=45, labelsize=8)
    fig.suptitle("Item-wise demand trends (7-day moving average)", fontweight="bold")
    return save(fig, "10_item_trends_small_multiples", out_dir)


# ------------------------------------------------------------------ modelling
def plot_model_comparison(comparison: pd.DataFrame, out_dir=config.FIGURES_DIR) -> str:
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8))
    for ax, metric in zip(axes, ["MAE", "RMSE", "R2"]):
        vals = comparison.set_index("model")[metric]
        ax.bar(range(len(vals)), vals.values, color=[MODEL_COLORS.get(m, BLUE) for m in vals.index], width=0.6)
        ax.set_xticks(range(len(vals)))
        ax.set_xticklabels([m.replace(" (", "\n(") for m in vals.index], fontsize=9)
        for x, v in enumerate(vals.values):
            ax.text(x, v, f"{v:.2f}", ha="center", va="bottom", color=INK, fontsize=9)
        better = "higher is better" if metric == "R2" else "lower is better"
        ax.set_title(f"{metric} ({better})")
    fig.suptitle("Model performance on chronological test set", fontweight="bold")
    return save(fig, "11_model_comparison", out_dir)


def plot_actual_vs_predicted(test: pd.DataFrame, model_name: str, out_dir=config.FIGURES_DIR) -> list[str]:
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(test["quantity"], test["predicted"], s=14, alpha=0.5, color=BLUE, edgecolor="white", linewidth=0.5)
    lim = [0, max(test["quantity"].max(), test["predicted"].max()) * 1.05]
    ax.plot(lim, lim, color=MUTED, linestyle="--", linewidth=1, label="Perfect prediction")
    ax.set(xlim=lim, ylim=lim, title=f"Actual vs predicted - {model_name}",
           xlabel="Actual quantity", ylabel="Predicted quantity")
    ax.legend(frameon=False)
    p1 = save(fig, "12_actual_vs_predicted_scatter", out_dir)

    items = test.groupby("food_item_name")["quantity"].sum().sort_values(ascending=False).index
    fig, axes = plt.subplots(3, 3, figsize=(13, 8), sharex=True)
    for ax, item in zip(axes.flat, items):
        g = test[test["food_item_name"] == item].sort_values("date")
        ax.plot(g["date"], g["quantity"], color=BLUE, linewidth=1.5, label="Actual")
        ax.plot(g["date"], g["predicted"], color=ORANGE, linewidth=1.5, linestyle="--", label="Predicted")
        ax.set_title(item, fontsize=10)
        ax.tick_params(axis="x", rotation=45, labelsize=8)
    axes.flat[0].legend(frameon=False, fontsize=8)
    fig.suptitle(f"Test period: actual vs predicted per item ({model_name})", fontweight="bold")
    p2 = save(fig, "13_actual_vs_predicted_by_item", out_dir)
    return [p1, p2]


def plot_feature_importance(importance: pd.DataFrame, title: str, name: str,
                            out_dir=config.FIGURES_DIR) -> str:
    imp = importance.sort_values("importance").tail(15)
    fig, ax = plt.subplots(figsize=(8, 5.5))
    _hbar(ax, imp["feature"], imp["importance"], fmt="{:.3f}")
    ax.set(title=title, xlabel="Importance")
    return save(fig, name, out_dir)


def plot_residuals(test: pd.DataFrame, model_name: str, out_dir=config.FIGURES_DIR) -> str:
    res = test["quantity"] - test["predicted"]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4))
    axes[0].hist(res, bins=40, color=BLUE, edgecolor="white")
    axes[0].axvline(0, color=MUTED, linestyle="--", linewidth=1)
    axes[0].set(title="Residual distribution", xlabel="Actual - predicted", ylabel="Count")
    axes[1].scatter(test["predicted"], res, s=10, alpha=0.5, color=BLUE)
    axes[1].axhline(0, color=MUTED, linestyle="--", linewidth=1)
    axes[1].set(title="Residuals vs predicted", xlabel="Predicted quantity", ylabel="Residual")
    dow = pd.to_datetime(test["date"]).dt.dayofweek.map(lambda i: WEEKDAYS[i])
    order = [d for d in WEEKDAYS if d in set(dow)]
    sns.boxplot(x=dow, y=res, order=order, color="#b7d3f6", ax=axes[2], fliersize=2)
    axes[2].axhline(0, color=MUTED, linestyle="--", linewidth=1)
    axes[2].set(title="Residuals by weekday", xlabel="", ylabel="Residual")
    fig.suptitle(f"Residual analysis - {model_name}", fontweight="bold")
    return save(fig, "15_residual_analysis", out_dir)


# ------------------------------------------------------------------ forecasts
def plot_history_vs_forecast(daily: pd.DataFrame, prediction: dict, days: int = 42,
                             out_dir=config.FIGURES_DIR) -> str:
    total = daily.groupby("date")["quantity"].sum().tail(days)
    pdate = pd.Timestamp(prediction["prediction_date"])
    ptotal = prediction["summary"]["total_predicted_quantity"]
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(total.index, total.values, color=HISTORY_COLOR, marker="o", markersize=3, label="Historical (observed)")
    ax.plot([total.index[-1], pdate], [total.values[-1], ptotal], color=FORECAST_COLOR, linestyle="--")
    ax.scatter([pdate], [ptotal], s=90, color=FORECAST_COLOR, zorder=5, edgecolor="white", linewidth=2,
               label="Predicted (next day)")
    ax.axvline(total.index[-1] + (pdate - total.index[-1]) / 2, color=MUTED, linewidth=1, linestyle=":")
    ax.annotate(f"Predicted\n{ptotal:,}", (pdate, ptotal), textcoords="offset points", xytext=(8, 0),
                color=INK, va="center")
    ax.set(title=f"Historical demand and next-day forecast ({pdate:%d %b %Y})",
           xlabel="Date", ylabel="Total quantity (all items)")
    ax.legend(frameon=False, loc="upper left")
    return save(fig, "16_history_vs_forecast", out_dir)


def plot_item_forecast_bars(prediction: dict, out_dir=config.FIGURES_DIR) -> str:
    rows = [p for p in prediction["predictions"] if p["predicted_quantity"] is not None]
    df = pd.DataFrame(rows).sort_values("predicted_quantity")
    y = np.arange(len(df))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.barh(y - 0.2, df["same_weekday_avg"], height=0.38, color=HISTORY_COLOR,
            label="Historical: same-weekday avg (last 4 wks)")
    ax.barh(y + 0.2, df["predicted_quantity"], height=0.38, color=FORECAST_COLOR, hatch="//",
            edgecolor="white", label="Predicted (next day)")
    for yi, v in zip(y, df["predicted_quantity"]):
        ax.text(v, yi + 0.2, f" {v}", va="center", color=INK, fontsize=9)
    ax.set_yticks(y)
    ax.set_yticklabels(df["food_item_name"])
    ax.grid(axis="y", visible=False)
    ax.set(title=f"Item-wise historical vs predicted demand - {prediction['prediction_date']}",
           xlabel="Quantity")
    ax.legend(frameon=False, loc="lower right")
    return save(fig, "17_item_historical_vs_predicted", out_dir)

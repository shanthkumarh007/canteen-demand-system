"""Forecast vs actual: how good were the forecasts the app really made?

Training reports accuracy on a held-out slice of history. This module checks the
forecasts the backend stored in the `forecasts` collection against what was
actually sold on those days, once those days are finished.

    from demand import service
    report = service.compare_forecasts_to_actuals(list(db.forecasts.find()), orders_df, menu)

A forecast is compared only when its day is complete (see config.CLOSING_TIME).
Days still to come are counted as ``awaiting_actuals``; forecasts for a day the
canteen was closed, or whose sales are unknown, are counted as ``skipped``.

Demo (SYNTHETIC data), a simulated live run:
    python -m demand.forecast_eval --days 20
It trains a model only on data before the window, then forecasts each day of
the window one day ahead, the way the live app would, and compares.
"""
from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from demand import config
from demand.mongo_input import DataValidationError, id_to_str
from demand.preprocessing import OrdersSource, preprocess

__all__ = ["compare_forecasts_to_actuals", "normalize_forecasts"]

FORECAST_COLUMNS = ["menu_item_id", "prediction_date", "predicted_next_day_quantity"]


def normalize_forecasts(forecasts) -> pd.DataFrame:
    """`forecasts` documents (list of dicts) or a DataFrame -> tidy DataFrame.

    Needs menu_item_id, prediction_date and predicted_next_day_quantity; uses
    item_name, category, model_name and is_fallback when present. If the same
    item has several forecasts for one day (the forecast was re-run), the last
    one is kept.
    """
    df = forecasts.copy() if isinstance(forecasts, pd.DataFrame) else pd.DataFrame(list(forecasts))
    missing = [c for c in FORECAST_COLUMNS if c not in df.columns]
    if missing:
        raise DataValidationError(f"Forecast records are missing required fields: {missing}")
    df = df.drop(columns=[c for c in ("_id",) if c in df.columns])
    df["menu_item_id"] = id_to_str(df["menu_item_id"])
    df["prediction_date"] = pd.to_datetime(df["prediction_date"], errors="coerce").dt.normalize()
    df["predicted"] = pd.to_numeric(df["predicted_next_day_quantity"], errors="coerce")
    df = df.dropna(subset=["menu_item_id", "prediction_date", "predicted"])
    for col, default in (("item_name", None), ("category", None), ("model_name", "unknown"),
                         ("is_fallback", False)):
        if col not in df.columns:
            df[col] = default
    df["is_fallback"] = df["is_fallback"].map(lambda v: bool(v) if pd.notna(v) else False).astype(bool)
    df["model_name"] = df["model_name"].fillna("unknown")
    return df.drop_duplicates(["prediction_date", "menu_item_id"], keep="last").reset_index(drop=True)


def _metrics(pred: pd.Series, actual: pd.Series) -> dict:
    p, a = pred.to_numpy(float), actual.to_numpy(float)
    err = p - a
    total_actual = float(a.sum())
    wape = float(np.abs(err).sum() / total_actual) if total_actual else None
    return {
        "n": int(len(p)),
        "MAE": round(float(np.abs(err).mean()), 3),
        "RMSE": round(float(np.sqrt((err ** 2).mean())), 3),
        "WAPE": None if wape is None else round(wape, 4),
        # 100% - WAPE: share of units forecast correctly (0 if the errors exceed total sales)
        "accuracy_pct": None if wape is None else round(max(0.0, 1 - wape) * 100, 1),
        "bias": round(float(err.mean()), 3),               # > 0: over-forecast on average
        "total_predicted": int(round(p.sum())),
        "total_actual": int(round(total_actual)),
        "over_forecast_units": int(round(np.clip(err, 0, None).sum())),   # possible waste
        "under_forecast_units": int(round(np.clip(-err, 0, None).sum())),  # possible shortage
    }


def compare_forecasts_to_actuals(forecasts, orders: OrdersSource, menu=None, as_of=None,
                                 max_rows: int | None = 500) -> dict:
    """Compare stored forecasts with real sales on the same days (JSON-ready).

    ``forecasts``: `forecasts` documents or a DataFrame (see normalize_forecasts).
    ``orders``/``menu``/``as_of``: as for service.predict_next_day.
    ``max_rows``: newest item-day rows returned in ``rows`` (None = all).
    """
    fc = normalize_forecasts(forecasts)
    _, daily, summary = preprocess(orders, menu=menu, as_of=as_of)
    daily = daily.copy()
    daily["date"] = pd.to_datetime(daily["date"])
    complete_through = pd.Timestamp(summary["complete_through_date"])
    known_days = set(daily["date"].unique())

    actual = daily.set_index(["date", "menu_item_id"])["quantity"]
    keys = pd.MultiIndex.from_arrays([fc["prediction_date"], fc["menu_item_id"]])
    fc["actual"] = actual.reindex(keys).to_numpy()

    awaiting = fc["prediction_date"] > complete_through          # that day is not finished yet
    open_day = fc["prediction_date"].isin(known_days)             # a day the canteen was open
    # open, finished day with no sales row for the item: it was on sale and nobody bought it
    no_row = (~awaiting & open_day & ~keys.isin(actual.index)).to_numpy()
    if config.ASSUME_COMPLETE_PERIOD:
        fc.loc[no_row, "actual"] = 0
    comparable = ~awaiting & open_day & fc["actual"].notna()
    skipped = int((~awaiting & ~comparable).sum())

    # names / categories: live menu first, then the order history, then the forecast record itself
    sources = [daily.drop_duplicates("menu_item_id", keep="last").set_index("menu_item_id")]
    menu_df = summary.get("_menu")
    if menu_df is not None and len(menu_df):
        sources.append(menu_df.rename(columns={"name": "item_name"}).set_index("menu_item_id"))
    for src in sources:
        for col in ("item_name", "category"):
            fc[col] = fc["menu_item_id"].map(src[col]).where(lambda v: v.notna(), fc[col])

    cmp = fc[comparable].copy()
    warnings: list[str] = []
    if summary["data_is_synthetic"]:
        warnings.append("DEMO RESULT: actual sales are SYNTHETIC data; not real canteen performance.")
    if skipped:
        warnings.append(f"{skipped} forecast(s) skipped: the canteen was closed that day or sales are unknown.")
    result = {
        "data_is_synthetic": summary["data_is_synthetic"],
        "complete_through_date": summary["complete_through_date"],
        "forecasts_received": int(len(fc)),
        "compared": int(len(cmp)),
        "awaiting_actuals": int(awaiting.sum()),
        "skipped": skipped,
        "warnings": warnings,
    }
    if cmp.empty:
        result.update({"date_range": None, "overall": None, "by_item": [], "by_date": [], "by_method": [],
                       "rows": []})
        result["warnings"].append("No forecast day is complete yet, so nothing could be compared.")
        return result

    cmp["error"] = cmp["predicted"] - cmp["actual"]
    by_item = []
    for (mid, name, cat), g in cmp.groupby(["menu_item_id", "item_name", "category"], dropna=False):
        by_item.append({"menu_item_id": mid, "item_name": name, "category": cat,
                        **_metrics(g["predicted"], g["actual"])})
    by_item.sort(key=lambda r: -r["MAE"])
    by_date = [{"date": d.strftime("%Y-%m-%d"), **_metrics(g["predicted"], g["actual"])}
               for d, g in cmp.groupby("prediction_date")]
    by_method = [{"model_name": m, **_metrics(g["predicted"], g["actual"])}
                 for m, g in cmp.groupby("model_name")]
    rows = cmp.sort_values(["prediction_date", "item_name"], ascending=[False, True])
    if max_rows is not None:
        rows = rows.head(max_rows)
    result.update({
        "date_range": [cmp["prediction_date"].min().strftime("%Y-%m-%d"),
                       cmp["prediction_date"].max().strftime("%Y-%m-%d")],
        "overall": _metrics(cmp["predicted"], cmp["actual"]),
        "by_item": by_item,
        "by_date": by_date,
        "by_method": by_method,
        "rows": [{"prediction_date": r.prediction_date.strftime("%Y-%m-%d"), "menu_item_id": r.menu_item_id,
                  "item_name": r.item_name, "category": r.category, "model_name": r.model_name,
                  "is_fallback": bool(r.is_fallback), "predicted": int(round(r.predicted)),
                  "actual": int(round(r.actual)), "error": int(round(r.error))}
                 for r in rows.itertuples(index=False)],
    })
    return result


# ------------------------------------------------------------------ demo CLI
def simulate_live_forecasts(source: OrdersSource = config.SYNTHETIC_DIR, days: int = 20) -> list[dict]:
    """Forecast records for the last ``days`` operating days, made the way the live app would.

    A temporary model is trained only on data before the window, then each day
    is forecast one day ahead from the history before that day. Nothing in
    models/ or reports/ is touched.

    The demo menu is today's menu, so an item is only forecast on days after its
    first sale (before that it was not on the menu yet). Items that never sold
    are left out, so the category-average fallback is not part of this demo.
    """
    from demand.predict import load_model, predict_from_daily
    from demand.train import run_training

    _, daily, summary = preprocess(source)
    dates = sorted(pd.to_datetime(daily["date"]).unique())
    if len(dates) <= days:
        raise DataValidationError(f"Need more than {days} operating days of data for the demo")
    window = dates[-days:]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        run_training(source, as_of=window[0], make_plots=False, model_path=tmp / "m.joblib",
                     metadata_path=tmp / "meta.json", reports_dir=tmp / "reports", verbose=False, daily_out=None)
        bundle = load_model(tmp / "m.joblib")
    first_sale = daily[daily["quantity"] > 0].groupby("menu_item_id")["date"].min()
    first_sale = pd.to_datetime(first_sale)
    records = []
    for d in window:
        res = predict_from_daily(daily, bundle, target_date=d, data_is_synthetic=summary["data_is_synthetic"],
                                 menu=summary["_menu"])
        on_menu = set(first_sale[first_sale < d].index)
        records.extend(r for r in res["predictions"] if r["menu_item_id"] in on_menu)
    return records


def plot_forecast_vs_actual(result: dict, out_dir: Path = config.FIGURES_DIR) -> str:
    from demand import visualize as viz
    import matplotlib.pyplot as plt

    bd = pd.DataFrame(result["by_date"])
    bd["date"] = pd.to_datetime(bd["date"])
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.plot(bd["date"], bd["total_actual"], color=viz.HISTORY_COLOR, marker="o", ms=4, label="Actual sold")
    ax.plot(bd["date"], bd["total_predicted"], color=viz.FORECAST_COLOR, ls="--", marker="o", ms=4,
            label="Predicted (made the day before)")
    o = result["overall"]
    ax.set_title(f"Forecast vs actual - all items per day (MAE {o['MAE']:.1f} per item-day, "
                 f"accuracy {o['accuracy_pct']:.0f}%)")
    ax.set_ylabel("Total quantity")
    ax.legend(frameon=False)
    fig.autofmt_xdate()
    return viz.save(fig, "18_forecast_vs_actual", out_dir)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Forecast vs actual (demo: simulated live run on SYNTHETIC data)")
    ap.add_argument("--data", default=str(config.SYNTHETIC_DIR),
                    help="collections folder (orders.csv, order_items.csv, menu_items.csv)")
    ap.add_argument("--days", type=int, default=20, help="operating days to simulate (default 20)")
    ap.add_argument("--no-plots", action="store_true")
    args = ap.parse_args(argv)

    print(f"Simulating live forecasts for the last {args.days} operating days ...")
    records = simulate_live_forecasts(args.data, args.days)
    result = compare_forecasts_to_actuals(records, args.data)
    out = config.REPORTS_DIR / "forecast_vs_actual.json"
    out.write_text(json.dumps(result, indent=2))
    o = result["overall"]
    print(f"{result['date_range'][0]} to {result['date_range'][1]}: {result['compared']} item-days compared")
    print(f"MAE {o['MAE']:.2f} | WAPE {o['WAPE']:.1%} | accuracy {o['accuracy_pct']}% | bias {o['bias']:+.2f}")
    print(f"over-forecast {o['over_forecast_units']} units (possible waste), "
          f"under-forecast {o['under_forecast_units']} units (possible shortage)")
    for r in result["by_item"]:
        print(f"  {r['item_name']:<12} MAE {r['MAE']:6.2f}  predicted {r['total_predicted']:5d}  "
              f"actual {r['total_actual']:5d}  [{r.get('category')}]")
    if not args.no_plots:
        print("chart:", plot_forecast_vs_actual(result))
    print("saved:", out)
    for w in result["warnings"]:
        print("WARNING:", w)


if __name__ == "__main__":
    main()

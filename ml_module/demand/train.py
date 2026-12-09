"""End-to-end training: preprocess -> EDA -> features -> compare models ->
select by MAE -> refit on all data -> save model + metadata + reports.

Run:  python -m demand.train [--data path/to/orders.csv] [--no-plots]
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.inspection import permutation_importance
from sklearn.model_selection import GridSearchCV

from demand import config, eda, models, visualize as viz
from demand.evaluation import (chronological_split, date_block_splits, per_item_metrics,
                               regression_metrics, select_best)
from demand.features import FEATURES, TARGET, training_frame
from demand.preprocessing import DataValidationError, preprocess, save_summary
from demand.report import markdown_table

BACKTEST_BLOCKS = 4


def _fit_predict(name, params, train, test):
    m = models.make_model(name, **(params if name == models.FOREST else {}))
    m.fit(train[FEATURES], train[TARGET])
    return m, np.clip(m.predict(test[FEATURES]), 0, None)


def tune_random_forest(train: pd.DataFrame, folds) -> dict:
    search = GridSearchCV(models.make_random_forest(), models.RF_PARAM_GRID, cv=folds,
                          scoring="neg_mean_absolute_error", n_jobs=1)
    search.fit(train[FEATURES], train[TARGET])
    return {k.replace("model__", ""): v for k, v in search.best_params_.items()}


def cross_validate(train: pd.DataFrame, folds, rf_params: dict) -> dict:
    out = {}
    for name in models.MODEL_NAMES:
        maes = []
        for tr, va in folds:
            _, pred = _fit_predict(name, rf_params, train.iloc[tr], train.iloc[va])
            maes.append(regression_metrics(train.iloc[va][TARGET], pred)["MAE"])
        out[name] = (float(np.mean(maes)), float(np.std(maes)))
    return out


def rolling_backtest(frame: pd.DataFrame, test_start, rf_params: dict) -> dict:
    """Expanding-window backtest over the test period in BACKTEST_BLOCKS blocks:
    for each block the model is refit on everything before the block."""
    test_dates = np.sort(frame.loc[frame["date"] >= test_start, "date"].unique())
    blocks = np.array_split(test_dates, BACKTEST_BLOCKS)
    out = {name: [] for name in models.MODEL_NAMES}
    for block in blocks:
        tr = frame[frame["date"] < block[0]]
        te = frame[frame["date"].isin(block)]
        for name in models.MODEL_NAMES:
            _, pred = _fit_predict(name, rf_params, tr, te)
            out[name].append(regression_metrics(te[TARGET], pred)["MAE"])
    return {k: [round(v, 3) for v in vals] for k, vals in out.items()}


def run_training(data_source=config.SYNTHETIC_DIR, menu=None, as_of=None, make_plots: bool = True,
                 model_path=config.MODEL_PATH, metadata_path=config.METADATA_PATH,
                 reports_dir=config.REPORTS_DIR, test_days: int = config.TEST_DAYS,
                 cv_splits: int = config.CV_SPLITS, verbose: bool = True,
                 daily_out=config.DAILY_DEMAND_CSV) -> dict:
    log = print if verbose else (lambda *a, **k: None)
    reports_dir.mkdir(parents=True, exist_ok=True)
    fig_dir = reports_dir / "figures"

    # 1. preprocessing
    clean, daily, prep_summary = preprocess(data_source, menu=menu, as_of=as_of)
    if daily_out is not None:
        daily_out.parent.mkdir(parents=True, exist_ok=True)
        daily.to_csv(daily_out, index=False)
    save_summary(prep_summary, reports_dir / "preprocessing_summary.json")
    tag = "SYNTHETIC" if prep_summary["data_is_synthetic"] else "REAL"
    log(f"[1/6] Preprocessed {prep_summary['rows_in']:,} -> {prep_summary['rows_out']:,} order lines "
        f"({tag} data, {prep_summary['operating_days']} operating days)")

    # 2. EDA
    eda_summary = eda.compute_eda(clean, daily)
    save_summary(eda_summary, reports_dir / "eda_summary.json")
    if make_plots:
        eda.make_eda_figures(daily, fig_dir)
    log(f"[2/6] EDA done: {eda_summary['total_quantity_sold']:,} units sold, "
        f"avg {eda_summary['average_daily_demand']:.0f}/day")

    # 3. features + chronological split
    frame = training_frame(daily)
    needed = test_days + (cv_splits + 1) * 5
    if frame["date"].nunique() < needed:
        raise DataValidationError(
            f"Not enough history to train: {frame['date'].nunique()} usable operating days, need at least "
            f"{needed} (plus {config.MIN_HISTORY_DAYS} days for lag features). Keep the current model "
            "or pass a smaller test_days.")
    train, test = chronological_split(frame, test_days)
    test_start = test["date"].min()
    log(f"[3/6] Features: {len(frame):,} rows | train {train['date'].min():%Y-%m-%d}..{train['date'].max():%Y-%m-%d}"
        f" | test {test_start:%Y-%m-%d}..{test['date'].max():%Y-%m-%d}")

    # 4. tuning + time-series CV on train only
    folds = list(date_block_splits(train["date"], cv_splits))
    rf_params = tune_random_forest(train, folds)
    cv = cross_validate(train, folds, rf_params)
    log(f"[4/6] RF best params {rf_params}; CV done ({cv_splits} expanding-window folds)")

    # 5. hold-out test evaluation
    rows, test_preds, fitted = [], {}, {}
    for name in models.MODEL_NAMES:
        m, pred = _fit_predict(name, rf_params, train, test)
        fitted[name], test_preds[name] = m, pred
        rows.append({"model": name, **regression_metrics(test[TARGET], pred),
                     "CV_MAE_mean": cv[name][0], "CV_MAE_std": cv[name][1]})
    comparison = pd.DataFrame(rows)
    backtest = rolling_backtest(frame, test_start, rf_params)
    comparison["Backtest_MAE_mean"] = comparison["model"].map(lambda n: float(np.mean(backtest[n])))
    # choose on VALIDATION (time-series CV) MAE; the hold-out test is the final check
    best = select_best(comparison, "CV_MAE_mean")
    comparison = comparison.sort_values("CV_MAE_mean").reset_index(drop=True)
    comparison.round(4).to_csv(reports_dir / "model_comparison.csv", index=False)
    (reports_dir / "model_comparison.md").write_text(
        f"# Model comparison ({tag} data)\n\nChronological hold-out: last {test_days} operating days "
        f"({test_start:%Y-%m-%d} to {test['date'].max():%Y-%m-%d}). Selected by lowest validation "
        f"(time-series CV) MAE: "
        f"**{best}**.\n\n" + markdown_table(comparison.round(3)) + "\n")
    log("[5/6] Model comparison (lower MAE/RMSE is better; selected by CV_MAE_mean):")
    log(comparison.round(3).to_string(index=False))
    log(f"      -> selected model: {best}")

    test_eval = test[["date", "menu_item_id", "item_name", "quantity"]].copy()
    test_eval["predicted"] = test_preds[best]
    test_eval.to_csv(reports_dir / "test_predictions.csv", index=False)
    item_metrics = per_item_metrics(test_eval)
    item_metrics.round(3).to_csv(reports_dir / "per_item_metrics.csv", index=False)

    importance = {}
    rf = fitted[models.FOREST]
    importance["random_forest_impurity"] = (
        pd.DataFrame({"feature": models.feature_names_out(rf),
                      "importance": rf.named_steps["model"].feature_importances_})
          .sort_values("importance", ascending=False))
    if best != models.BASELINE:
        perm = permutation_importance(fitted[best], test[FEATURES], test[TARGET], n_repeats=5,
                                      random_state=config.RANDOM_SEED, scoring="neg_mean_absolute_error")
        importance["permutation"] = (pd.DataFrame({"feature": FEATURES, "importance": perm.importances_mean})
                                       .sort_values("importance", ascending=False))
    for key, df in importance.items():
        df.round(5).to_csv(reports_dir / f"feature_importance_{key}.csv", index=False)

    if make_plots:
        viz.plot_model_comparison(comparison, fig_dir)
        viz.plot_actual_vs_predicted(test_eval, best, fig_dir)
        viz.plot_feature_importance(importance["random_forest_impurity"],
                                    "Random Forest feature importance (impurity)", "14a_feature_importance_rf", fig_dir)
        if "permutation" in importance:
            viz.plot_feature_importance(importance["permutation"],
                                        f"Permutation importance on test set - {best}\n(increase in MAE when shuffled)",
                                        "14b_feature_importance_permutation", fig_dir)
        viz.plot_residuals(test_eval, best, fig_dir)

    # 6. refit the selected model on ALL data and save
    final = models.make_model(best, **(rf_params if best == models.FOREST else {}))
    final.fit(frame[FEATURES], frame[TARGET])
    metadata = {
        "model_name": best,
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "data_is_synthetic": prep_summary["data_is_synthetic"],
        "training_data_range": [frame["date"].min().strftime("%Y-%m-%d"), frame["date"].max().strftime("%Y-%m-%d")],
        "training_rows": int(len(frame)),
        "metrics_note": ("Metrics were computed on SYNTHETIC demo data and are NOT real-world accuracy."
                         if prep_summary["data_is_synthetic"] else "Metrics computed on real order history."),
        "items": (daily.drop_duplicates("menu_item_id")[["menu_item_id", "item_name"]]
                       .sort_values("item_name").to_dict(orient="records")),
        "features": FEATURES,
        "random_forest_params": rf_params,
        "selection_metric": "CV_MAE_mean (time-series cross-validation MAE)",
        "validation_metrics": {k: round(float(v), 4) for k, v in
                               comparison.set_index("model").loc[best, ["CV_MAE_mean", "CV_MAE_std"]].items()},
        "test_metrics_selected": {k: round(float(v), 4) for k, v in
                                  comparison.set_index("model").loc[best, ["MAE", "RMSE", "WAPE", "R2"]].items()},
        "test_period": [test_start.strftime("%Y-%m-%d"), test["date"].max().strftime("%Y-%m-%d")],
        "test_metrics": comparison.set_index("model").round(4).to_dict(orient="index"),
        "backtest_block_mae": backtest,
        "min_history_days": config.MIN_HISTORY_DAYS,
        "sklearn_version": sklearn.__version__,
    }
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": final, "metadata": metadata}, model_path)
    metadata_path.write_text(json.dumps(metadata, indent=2, default=str))
    log(f"[6/6] Saved {best} (refit on all {len(frame):,} rows) -> {model_path}")
    return {"metadata": metadata, "comparison": comparison, "per_item_metrics": item_metrics,
            "preprocessing_summary": prep_summary, "eda_summary": eda_summary}


def main(argv=None):
    p = argparse.ArgumentParser(description="Train and compare demand models")
    p.add_argument("--data", default=str(config.SYNTHETIC_DIR),
                   help="folder with orders.csv/order_items.csv/menu_items.csv, or an order-line CSV")
    p.add_argument("--no-plots", action="store_true")
    args = p.parse_args(argv)
    run_training(args.data, make_plots=not args.no_plots)


if __name__ == "__main__":
    main()

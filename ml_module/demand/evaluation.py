"""Metrics, chronological splitting and model-comparison helpers.

Metric notes (also in README):
  MAE   primary selection metric - average error in plates/cups, easy to
        explain to canteen staff; ignores whether we over- or under-predict.
  RMSE  penalises large misses (e.g. Friday Biryani peaks) more; sensitive
        to outliers and to high-volume items dominating.
  R^2   share of variance explained; can look good just because items differ
        in level, and says nothing about error size in units.
  WAPE  sum|err| / sum(actual) - scale-free, comparable across datasets.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def regression_metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    denom = np.abs(y_true).sum()
    return {
        "MAE": float(mean_absolute_error(y_true, y_pred)),
        "RMSE": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "R2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else float("nan"),
        "WAPE": float(np.abs(y_true - y_pred).sum() / denom) if denom else float("nan"),
    }


def per_item_metrics(df: pd.DataFrame, pred_col: str = "predicted") -> pd.DataFrame:
    rows = []
    for name, g in df.groupby("food_item_name"):
        m = regression_metrics(g["quantity"], g[pred_col])
        rows.append({"food_item_name": name, **m, "mean_actual": float(g["quantity"].mean())})
    return pd.DataFrame(rows).sort_values("MAE").reset_index(drop=True)


def chronological_split(df: pd.DataFrame, test_days: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Last ``test_days`` distinct dates form the test set. Never random."""
    dates = np.sort(df["date"].unique())
    if len(dates) <= test_days:
        raise ValueError(f"Need more than {test_days} dates to split, have {len(dates)}")
    cutoff = dates[-test_days]
    return df[df["date"] < cutoff].copy(), df[df["date"] >= cutoff].copy()


def date_block_splits(dates: pd.Series, n_splits: int):
    """Expanding-window CV folds that never cut a single date in two.

    Yields (train_idx, val_idx) positional index arrays; every validation
    date is later than every training date in its fold.
    """
    dates = pd.Series(pd.to_datetime(dates)).reset_index(drop=True)
    uniq = np.sort(dates.unique())
    fold = len(uniq) // (n_splits + 1)
    for k in range(1, n_splits + 1):
        train_end = uniq[fold * k - 1]
        val_end = uniq[min(fold * (k + 1) - 1, len(uniq) - 1)]
        tr = np.where(dates <= train_end)[0]
        va = np.where((dates > train_end) & (dates <= val_end))[0]
        yield tr, va


def select_best(comparison: pd.DataFrame, metric: str = "MAE") -> str:
    """Model with the lowest test ``metric`` (MAE by default)."""
    return str(comparison.sort_values(metric).iloc[0]["model"])

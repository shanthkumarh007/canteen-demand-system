"""Stable public API for the backend (Member 2).

The backend only needs these three functions. They take a pandas DataFrame
of order lines (one row per order line, columns = config.REQUIRED_COLUMNS),
e.g. straight from a MySQL query, and return JSON-serialisable dicts.
There is deliberately no Flask dependency here.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from demand import config, eda
from demand.predict import load_model, predict_from_daily
from demand.preprocessing import preprocess
from demand.train import run_training

__all__ = ["train_from_dataframe", "predict_next_day", "get_analytics", "model_info"]


def train_from_dataframe(orders_df: pd.DataFrame, make_plots: bool = False,
                         model_path: Path = config.MODEL_PATH) -> dict:
    """Retrain on the latest order history; returns model metadata + metrics."""
    result = run_training(orders_df, make_plots=make_plots, model_path=model_path,
                          metadata_path=Path(model_path).with_name("model_metadata.json"),
                          verbose=False)
    return result["metadata"]


def predict_next_day(orders_df: pd.DataFrame, target_date=None,
                     model_path: Path = config.MODEL_PATH) -> dict:
    """Predicted quantity per food item for the next operating day (or target_date)."""
    bundle = load_model(model_path)
    _, daily, summary = preprocess(orders_df)
    return predict_from_daily(daily, bundle, target_date, summary["data_is_synthetic"])


def get_analytics(orders_df: pd.DataFrame) -> dict:
    """Historical demand analytics for the admin dashboard."""
    clean, daily, summary = preprocess(orders_df)
    out = eda.compute_eda(clean, daily)
    out["data_is_synthetic"] = summary["data_is_synthetic"]
    recent = daily.copy()
    recent["date"] = pd.to_datetime(recent["date"])
    recent = recent[recent["date"] > recent["date"].max() - pd.Timedelta(days=30)]
    out["last_30_days_daily_total"] = {
        d.strftime("%Y-%m-%d"): int(v) for d, v in recent.groupby("date")["quantity"].sum().items()}
    return out


def model_info(model_path: Path = config.MODEL_PATH) -> dict:
    """Metadata of the currently saved model (name, metrics, training range)."""
    return load_model(model_path)["metadata"]

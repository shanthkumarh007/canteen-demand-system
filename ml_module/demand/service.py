"""Public API for the Flask + MongoDB backend.

The ML module never connects to a database. The backend reads its MongoDB
collections with PyMongo, turns them into DataFrames with the helpers below,
and calls:

    train_from_dataframe(df, menu)   retrain + save the model (e.g. weekly)
    predict_next_day(df, menu)       item-wise next-day forecast (JSON-ready)
    get_analytics(df, menu)          historical demand statistics
    model_info()                     saved model's name, training range, metrics
    compare_forecasts_to_actuals(forecasts, df, menu)
                                     stored forecasts vs what was really sold

``df``   one row per order line, built by build_orders_dataframe(orders, order_items)
``menu`` `menu_items` documents or normalize_menu(...) output (optional but
         recommended: names, categories, which items are available, new items)

Every result is JSON-serialisable (plain str / int / float / bool / list / dict).

Errors the backend should catch and turn into a clear HTTP response:
    DataValidationError  bad / empty input, or too little history to train (-> 400)
    ModelNotFoundError   no trained model yet: run train_from_dataframe first (-> 503)
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from demand import config, eda
from demand.forecast_eval import compare_forecasts_to_actuals
from demand.mongo_input import DataValidationError, build_orders_dataframe, normalize_menu
from demand.predict import ModelNotFoundError, load_model, predict_from_daily
from demand.preprocessing import preprocess
from demand.train import run_training

__all__ = ["train_from_dataframe", "predict_next_day", "get_analytics", "model_info",
           "compare_forecasts_to_actuals",
           "build_orders_dataframe", "normalize_menu", "DataValidationError", "ModelNotFoundError"]


def train_from_dataframe(orders_df: pd.DataFrame, menu=None, as_of=None, make_plots: bool = False,
                         model_path: Path = config.MODEL_PATH, reports_dir: Path | None = None) -> dict:
    """Retrain on the order history and save the best model; returns its metadata + metrics.

    Reports go to ``reports_dir`` (default: a ``reports`` folder next to the model's
    ``models`` folder, i.e. ml_module/reports for the default model path).
    """
    model_path = Path(model_path)
    if reports_dir is None:
        reports_dir = (config.REPORTS_DIR if model_path.parent == config.MODELS_DIR
                       else model_path.parent / "reports")
    result = run_training(orders_df, menu=menu, as_of=as_of, make_plots=make_plots, model_path=model_path,
                          metadata_path=model_path.with_name("model_metadata.json"),
                          reports_dir=Path(reports_dir), verbose=False, daily_out=None)
    return result["metadata"]


def predict_next_day(orders_df: pd.DataFrame, menu=None, target_date=None, as_of=None,
                     model_path: Path = config.MODEL_PATH) -> dict:
    """Predicted quantity per available menu item for the next operating day (or target_date).

    ``result["predictions"]`` is a list of records ready for
    ``db.forecasts.insert_many(...)``.
    """
    bundle = load_model(model_path)
    _, daily, summary = preprocess(orders_df, menu=menu, as_of=as_of)
    return predict_from_daily(daily, bundle, target_date, summary["data_is_synthetic"], summary["_menu"],
                              summary["as_of_date"])


def get_analytics(orders_df: pd.DataFrame, menu=None, as_of=None) -> dict:
    """Historical demand analytics for the admin dashboard."""
    clean, daily, summary = preprocess(orders_df, menu=menu, as_of=as_of)
    out = eda.compute_eda(clean, daily)
    out["data_is_synthetic"] = summary["data_is_synthetic"]
    recent = daily.copy()
    recent["date"] = pd.to_datetime(recent["date"])
    recent = recent[recent["date"] > recent["date"].max() - pd.Timedelta(days=30)]
    out["last_30_days_daily_total"] = {
        d.strftime("%Y-%m-%d"): int(v) for d, v in recent.groupby("date")["quantity"].sum().items()}
    return out


def model_info(model_path: Path = config.MODEL_PATH) -> dict:
    """Metadata of the saved model: name, training range, validation/test metrics."""
    return load_model(model_path)["metadata"]

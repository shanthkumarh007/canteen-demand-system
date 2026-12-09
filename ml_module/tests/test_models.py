import json

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from demand import models
from demand.evaluation import chronological_split, date_block_splits, regression_metrics, select_best


def test_metrics_match_sklearn():
    y, p = np.array([10, 20, 30, 40]), np.array([12, 18, 33, 37])
    m = regression_metrics(y, p)
    assert np.isclose(m["MAE"], mean_absolute_error(y, p))
    assert np.isclose(m["RMSE"], np.sqrt(mean_squared_error(y, p)))
    assert np.isclose(m["R2"], r2_score(y, p))


def test_split_is_chronological():
    df = pd.DataFrame({"date": pd.date_range("2026-01-01", periods=50).repeat(3), "x": 1})
    train, test = chronological_split(df, 10)
    assert train["date"].max() < test["date"].min()
    assert test["date"].nunique() == 10


def test_cv_folds_never_look_back_in_time():
    dates = pd.Series(pd.date_range("2026-01-01", periods=60).repeat(2))
    for tr, va in date_block_splits(dates, 4):
        assert dates.iloc[tr].max() < dates.iloc[va].min()


def test_select_best_uses_mae():
    comp = pd.DataFrame({"model": ["A", "B"], "MAE": [5.0, 4.0], "RMSE": [6.0, 9.0]})
    assert select_best(comp) == "B"


def test_baseline_returns_rolling_mean():
    X = pd.DataFrame({"roll_mean_7": [3.0, 7.5]})
    assert list(models.SevenDayAverageBaseline().fit(X).predict(X)) == [3.0, 7.5]


def test_training_run_compares_all_models(trained):
    out, result = trained
    comp = result["comparison"]
    assert set(comp["model"]) == set(models.MODEL_NAMES)
    assert result["metadata"]["model_name"] == comp.sort_values("CV_MAE_mean").iloc[0]["model"]  # chosen on validation
    assert (out / "model.joblib").exists()
    meta = json.loads((out / "meta.json").read_text())
    assert meta["data_is_synthetic"] is True

"""Candidate models: 7-day average baseline, Linear Regression, Random Forest.

All three are *global* models (one model for every food item); the item and
category are one-hot encoded so the model can learn item-specific levels.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from demand import config
from demand.features import CATEGORICAL_FEATURES, NUMERIC_FEATURES

BASELINE = "Baseline (7-day avg)"
LINEAR = "Linear Regression"
FOREST = "Random Forest"

RF_PARAM_GRID = {
    "model__n_estimators": [200],
    "model__max_depth": [None, 12],
    "model__min_samples_leaf": [1, 5],
}


class SevenDayAverageBaseline(BaseEstimator, RegressorMixin):
    """Predicts the mean demand of the previous 7 operating days."""

    def fit(self, X, y=None):
        self.fitted_ = True
        return self

    def predict(self, X):
        return np.asarray(pd.DataFrame(X)["roll_mean_7"], dtype=float)


def _encoder() -> OneHotEncoder:
    return OneHotEncoder(handle_unknown="ignore")


def make_linear_regression(numeric_features=None) -> Pipeline:
    pre = ColumnTransformer([
        ("cat", _encoder(), CATEGORICAL_FEATURES),
        ("num", StandardScaler(), numeric_features or NUMERIC_FEATURES),
    ])
    return Pipeline([("prep", pre), ("model", LinearRegression())])


def make_random_forest(numeric_features=None, **params) -> Pipeline:
    pre = ColumnTransformer([
        ("cat", _encoder(), CATEGORICAL_FEATURES),
        ("num", "passthrough", numeric_features or NUMERIC_FEATURES),
    ])
    rf = RandomForestRegressor(random_state=config.RANDOM_SEED, n_jobs=-1, **params)
    return Pipeline([("prep", pre), ("model", rf)])


def make_model(name: str, **params):
    if name == BASELINE:
        return SevenDayAverageBaseline()
    if name == LINEAR:
        return make_linear_regression()
    if name == FOREST:
        return make_random_forest(**params)
    raise ValueError(f"Unknown model: {name}")


MODEL_NAMES = [BASELINE, LINEAR, FOREST]


def feature_names_out(pipeline: Pipeline) -> list[str]:
    names = pipeline.named_steps["prep"].get_feature_names_out()
    return [n.split("__", 1)[1] for n in names]

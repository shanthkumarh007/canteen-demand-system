import pandas as pd
import pytest

from demand.data_generator import generate_orders


@pytest.fixture(scope="session")
def small_orders() -> pd.DataFrame:
    """~5 months of SYNTHETIC orders (with dirty rows) for fast tests."""
    return generate_orders(start="2026-02-02", end="2026-06-27", seed=7, dirty=True)


@pytest.fixture(scope="session")
def trained(tmp_path_factory, small_orders):
    from demand.train import run_training
    out = tmp_path_factory.mktemp("run")
    result = run_training(small_orders, make_plots=False, model_path=out / "model.joblib",
                          metadata_path=out / "meta.json", reports_dir=out / "reports",
                          test_days=20, cv_splits=3, verbose=False, daily_out=None)
    return out, result

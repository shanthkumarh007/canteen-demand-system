import pandas as pd
import pytest

from demand.data_generator import generate_collections
from demand.mongo_input import build_orders_dataframe, normalize_menu

AS_OF = "2026-06-28"   # Sunday after the small dataset ends (Sat 2026-06-27)


@pytest.fixture(scope="session")
def collections():
    """~5 months of SYNTHETIC MongoDB-shaped collections (with dirty records)."""
    return generate_collections(start="2026-02-02", end="2026-06-27", seed=7, dirty=True)


@pytest.fixture(scope="session")
def small_orders(collections) -> pd.DataFrame:
    return build_orders_dataframe(collections["orders"], collections["order_items"])


@pytest.fixture(scope="session")
def menu(collections) -> pd.DataFrame:
    return normalize_menu(collections["menu_items"])


@pytest.fixture(scope="session")
def trained(tmp_path_factory, small_orders, menu):
    from demand.train import run_training
    out = tmp_path_factory.mktemp("run")
    result = run_training(small_orders, menu=menu, as_of=AS_OF, make_plots=False,
                          model_path=out / "model.joblib", metadata_path=out / "meta.json",
                          reports_dir=out / "reports", test_days=20, cv_splits=3, verbose=False,
                          daily_out=None)
    return out, result

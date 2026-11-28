"""Central configuration for the demand-estimation module."""
from pathlib import Path

# ---------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
MODELS_DIR = ROOT / "models"
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

SYNTHETIC_ORDERS_CSV = RAW_DIR / "synthetic_orders.csv"
DAILY_DEMAND_CSV = PROCESSED_DIR / "daily_demand.csv"
MODEL_PATH = MODELS_DIR / "demand_model.joblib"
METADATA_PATH = MODELS_DIR / "model_metadata.json"
# Semester breaks, exams and holidays (holidays = canteen closed)
ACADEMIC_CALENDAR_CSV = DATA_DIR / "academic_calendar.csv"

# ---------------------------------------------------------------- data contract
REQUIRED_COLUMNS = [
    "order_id", "order_date", "food_item_id", "food_item_name", "food_category",
    "quantity", "unit_price", "total_price", "order_status",
]
FULFILLED_STATUSES = {"completed", "delivered", "served"}

# Item catalogue (id -> name, category, price in INR). Member 2's DB is the
# source of truth in production; this is used for synthetic data and to fill
# missing name/category values.
ITEM_CATALOGUE = {
    1: {"name": "Dosa", "category": "Breakfast", "price": 40},
    2: {"name": "Idli", "category": "Breakfast", "price": 30},
    3: {"name": "Poori", "category": "Breakfast", "price": 35},
    4: {"name": "Biryani", "category": "Meals", "price": 90},
    5: {"name": "Fried Rice", "category": "Meals", "price": 70},
    6: {"name": "Sandwich", "category": "Snacks", "price": 45},
    7: {"name": "Tea", "category": "Beverages", "price": 12},
    8: {"name": "Coffee", "category": "Beverages", "price": 15},
    9: {"name": "Juice", "category": "Beverages", "price": 35},
}

# ---------------------------------------------------------------- calendar
# Canteen is closed on these weekdays (Mon=0 ... Sun=6). Closed days are
# removed from the time series instead of being counted as zero demand.
CLOSED_WEEKDAYS = {6}
# True when the data collection period is known to be complete, so an
# operating day with no orders for an item really means zero sales.
ASSUME_COMPLETE_PERIOD = True

# ---------------------------------------------------------------- modelling
RANDOM_SEED = 42
MIN_HISTORY_DAYS = 14          # operating days needed for full lag features
TEST_DAYS = 60                 # last N operating days held out (chronological)
CV_SPLITS = 5
TREND_THRESHOLD = 0.10         # +/-10% vs recent 7-day average

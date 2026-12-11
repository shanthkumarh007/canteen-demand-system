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

# SYNTHETIC demo data shaped like the backend's MongoDB collections
SYNTHETIC_DIR = RAW_DIR / "synthetic"
DAILY_DEMAND_CSV = PROCESSED_DIR / "daily_demand.csv"
MODEL_PATH = MODELS_DIR / "demand_model.joblib"
METADATA_PATH = MODELS_DIR / "model_metadata.json"
# Semester breaks, exams and holidays (holidays = canteen closed)
ACADEMIC_CALENDAR_CSV = DATA_DIR / "academic_calendar.csv"

# ---------------------------------------------------------------- data contract
# One row per order line: MongoDB `order_items` joined with its parent `orders`
# document (see demand/mongo_input.py::build_orders_dataframe).
REQUIRED_COLUMNS = ["order_id", "created_at", "status", "menu_item_id", "item_name",
                    "category", "quantity"]
OPTIONAL_COLUMNS = ["order_item_id", "line_total", "total_amount", "data_source"]
# `menu_items` documents (the live catalogue) after normalisation
MENU_COLUMNS = ["menu_item_id", "name", "category", "is_available"]

# Order statuses (backend: pending, in_preparation, ready, delivered, cancelled).
# Every non-cancelled order is real demand: food was asked for, even if it is
# still being prepared. Unknown statuses are excluded and reported.
DEMAND_STATUSES = {"pending", "in_preparation", "ready", "delivered", "completed"}
EXCLUDED_STATUSES = {"cancelled", "canceled", "rejected"}

# MongoDB stores datetimes in UTC and PyMongo returns them as naive UTC values.
# They are converted to the canteen's local time before cutting days.
LOCAL_TIMEZONE = "Asia/Kolkata"
# Timezone to assume for naive `created_at` values. Set to LOCAL_TIMEZONE if the
# backend saved local wall-clock times (datetime.now()) instead of UTC.
NAIVE_DATETIME_TZ = "UTC"

# ---------------------------------------------------------------- calendar
# Canteen is closed on these weekdays (Mon=0 ... Sun=6). Closed days are
# removed from the time series instead of being counted as zero demand.
CLOSED_WEEKDAYS = {6}
# Time the canteen stops taking orders (local time, "HH:MM"). Before it, today's
# orders are an incomplete day and are ignored; from it on, today counts as a
# finished day. So an evening forecast uses today's sales and predicts tomorrow.
CLOSING_TIME = "18:00"
# The default prediction date is the next operating day after "today" (the as_of
# date). If the newest order data is older than this many days, the data is
# treated as stale and the forecast is for the day after the data instead.
MAX_DATA_GAP_DAYS = 7
# True when the data collection period is known to be complete, so an
# operating day with no orders for an item really means zero sales.
ASSUME_COMPLETE_PERIOD = True

# ---------------------------------------------------------------- modelling
RANDOM_SEED = 42
MIN_HISTORY_DAYS = 14          # operating days needed for full lag features
TEST_DAYS = 60                 # last N operating days held out (chronological)
CV_SPLITS = 5
TREND_THRESHOLD = 0.10         # +/-10% vs recent 7-day average

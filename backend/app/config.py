"""Backend settings, read from environment variables (or a .env file)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

DEV_SECRET = "dev-only-secret-change-me"


class Config:
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    MONGO_DB = os.getenv("MONGO_DB", "canteen")
    JWT_SECRET = os.getenv("JWT_SECRET", DEV_SECRET)
    JWT_HOURS = int(os.getenv("JWT_HOURS", "12"))
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    # The ML module lives next to the backend in this repository.
    ML_MODULE_DIR = Path(os.getenv("ML_MODULE_DIR", BACKEND_DIR.parent / "ml_module")).resolve()
    # The backend keeps its own trained model (and training reports) in backend/instance/ml,
    # separate from the ML module's demo model in ml_module/models.
    ML_MODEL_PATH = Path(os.getenv("ML_MODEL_PATH", BACKEND_DIR / "instance" / "ml" / "demand_model.joblib"))
    MAX_QTY_PER_LINE = 20
    TESTING = False


def add_ml_module_to_path(ml_dir: Path) -> None:
    """Make `import demand` work (the ML module is a plain folder, not an installed package)."""
    path = str(ml_dir)
    if path not in sys.path:
        sys.path.insert(0, path)

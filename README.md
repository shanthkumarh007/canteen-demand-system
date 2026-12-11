# Automated Food Ordering and Demand Estimation System

BCI586 Mini Project, Dept. of CSE (AI & ML), Sai Vidya Institute of Technology.

A college-canteen food ordering app with a machine-learning module that predicts next-day demand for each food item. It helps staff plan food preparation and cut waste.

## Repository layout

| Folder | Owner | Contents |
|---|---|---|
| `frontend/` | Member 1 | Student and admin UI (React + Vite), on the **`frontend`** branch. See [frontend/README.md](frontend/README.md) |
| `backend/` | Member 2 | Flask API + MongoDB, on the **`backend`** branch |
| `ml_module/` | Member 3 | Demand-forecasting module: preprocessing, EDA, Linear Regression / Random Forest / baseline, next-day prediction, reports. See [ml_module/README.md](ml_module/README.md) |

## Branches

| Branch | Contains |
|---|---|
| `main` | ML module |
| `backend` | ML module + Flask/MongoDB backend |
| `frontend` | ML module + React frontend (talks to the backend at `/api`) |

To run the whole app, check out `backend` in one folder and `frontend` in another (or merge them), then follow `backend/README.md` and `frontend/README.md`.

## Quick start (ML module)

```bash
cd ml_module
python3 -m venv .venv            # Python 3.9-3.12
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m demand.train           # trains and saves models/demand_model.joblib
python -m demand.predict         # next-day prediction -> reports/
```

> The included demo collections (`ml_module/data/raw/synthetic/`) are **SYNTHETIC**, for development only.
> The trained model file is not committed, so run `python -m demand.train` once after cloning.

## Integration

The ML module never connects to a database. The Flask backend reads `orders`, `order_items` and `menu_items` from MongoDB, builds DataFrames with `build_orders_dataframe` and `normalize_menu`, then calls `demand.service.predict_next_day`, `get_analytics`, `train_from_dataframe` or `model_info`. It stores the predictions in the `forecasts` collection. The exact schema and example Flask routes are in [ml_module/README.md](ml_module/README.md).

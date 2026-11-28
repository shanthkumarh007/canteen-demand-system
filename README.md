# Automated Food Ordering and Demand Estimation System

BCI586 Mini Project, Dept. of CSE (AI & ML), Sai Vidya Institute of Technology.

A college-canteen food ordering app with a machine-learning module that predicts next-day demand for each food item. It helps staff plan food preparation and cut waste.

## Repository layout

| Folder | Owner | Contents |
|---|---|---|
| `frontend/` | Member 1 | Student and admin UI (HTML/CSS/JS), *to be added* |
| `backend/` | Member 2 | Flask API + MySQL, *to be added* |
| `ml_module/` | Member 3 | Demand-forecasting module: preprocessing, EDA, Linear Regression / Random Forest / baseline, next-day prediction, reports. See [ml_module/README.md](ml_module/README.md) |

## Quick start (ML module)

```bash
cd ml_module
python3 -m venv .venv            # Python 3.9-3.12
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m demand.train           # trains and saves models/demand_model.joblib
python -m demand.predict         # next-day prediction -> reports/
```

> The included order data is **SYNTHETIC**, for development only.
> The trained model file is not committed, so run `python -m demand.train` once after cloning.

## Integration

The backend calls `demand.service.predict_next_day(df)`, `get_analytics(df)` and `train_from_dataframe(df)` with order rows from MySQL. The column contract and example Flask routes are in [ml_module/README.md](ml_module/README.md).

# Automated Food Ordering and Demand Estimation System

BCI586 Mini Project, Dept. of CSE (AI & ML), Sai Vidya Institute of Technology.

A college-canteen food ordering app with a machine-learning module that predicts next-day demand for each food item. It helps staff plan food preparation and cut waste.

## Repository layout

| Folder | Owner | Contents |
|---|---|---|
| `frontend/` | Member 1 | Student and admin web app (React + Vite). See [frontend/README.md](frontend/README.md) |
| `backend/` | Member 2 | Flask API + MongoDB: accounts, menu, orders, admin, ML endpoints. See [backend/README.md](backend/README.md) |
| `ml_module/` | Member 3 | Demand forecasting: preprocessing, EDA, Linear Regression / Random Forest / baseline, next-day prediction, forecast vs actual. See [ml_module/README.md](ml_module/README.md) |

How the parts fit together:

```
React app (localhost:5173)  --/api-->  Flask API (127.0.0.1:5001)  <-->  MongoDB
                                             |
                                             +--> ml_module (demand.service): train, forecast, analytics
```

## Run the whole app

You need Python 3.9–3.12, Node 18 or newer, and MongoDB running locally (`brew services start mongodb-community` on a Mac).

1. Start the backend in one terminal:
   ```bash
   cd backend
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   cp .env.example .env                 # set JWT_SECRET
   .venv/bin/python scripts/seed.py     # demo menu, accounts, SYNTHETIC history, train + first forecast (~1 min)
   .venv/bin/python run.py              # API on http://127.0.0.1:5001
   ```
2. Start the frontend in a second terminal:
   ```bash
   cd frontend
   npm install
   npm run dev                          # open http://localhost:5173
   ```
3. Log in with a demo account (local development only):
   - Admin: `admin@canteen.local` / `admin123`
   - Student: `student@canteen.local` / `student123`

Tests:
- **Backend:** `cd backend && .venv/bin/python -m pytest -q`
- **Frontend:** `cd frontend && npm test`
- **ML module:** `cd ml_module && python -m pytest -q`

> **Demo data:** the seeded order history and the ML module's demo collections are **SYNTHETIC**. Forecasts and metrics based on them are labelled "DEMO RESULT" / "Demo data", not real canteen accuracy.
> For a real launch, run `seed.py --reset --no-history` and retrain once there are about 4 months of real orders.

## ML module on its own

```bash
cd ml_module
python3 -m venv .venv            # Python 3.9-3.12
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m demand.train           # trains and saves models/demand_model.joblib
python -m demand.predict         # next-day prediction -> reports/
```

The trained model file is not committed, so run `python -m demand.train` once after cloning. The backend trains and keeps its own model in `backend/instance/ml/`.

## Integration

The ML module never connects to a database. The Flask backend (`backend/app/services/forecast_service.py`) works like this:
1. It reads `orders`, `order_items` and `menu_items` from MongoDB.
2. It builds DataFrames with `build_orders_dataframe` and `normalize_menu`.
3. It calls `demand.service.predict_next_day`, `get_analytics`, `train_from_dataframe`, `model_info` or `compare_forecasts_to_actuals`.
4. It stores the predictions in the `forecasts` collection.

The exact schema is in [ml_module/README.md](ml_module/README.md), and the API routes are in [backend/README.md](backend/README.md).

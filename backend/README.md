# Backend: Flask + MongoDB API

This is the REST API for the *Automated Food Ordering and Demand Estimation System*. It covers:
- **Accounts:** sign-up and log-in (JWT)
- **Ordering:** the menu, placing orders and tracking their status
- **Admin tools:** menu management, order management and a dashboard
- **Demand forecasting:** next-day forecasts from the ML module in `../ml_module`

> The ML forecast replaces the old weighted-moving-average `forecast_service`.
> `app/services/forecast_service.py` now reads MongoDB, calls `demand.service`, and stores the result in the `forecasts` collection.

## Setup

You need Python 3.9–3.12 and MongoDB running locally (`brew services start mongodb-community` on a Mac).

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt     # also installs ../ml_module/requirements.txt
cp .env.example .env                           # then set JWT_SECRET
.venv/bin/python scripts/seed.py               # demo menu, 2 accounts, SYNTHETIC history, train + forecast (~1 min)
.venv/bin/python run.py                        # API on http://127.0.0.1:5001
.venv/bin/python -m pytest -q                  # 12 tests, in-memory MongoDB, no server needed
```

- **Port:** the API uses **5001** because macOS uses port 5000 for AirPlay. To change it, set `PORT`.
- **Seed options:**
  - `scripts/seed.py --reset` wipes the canteen collections first.
  - `--no-history` creates only the menu and accounts, with no demo orders.
- **Demo accounts** (local development only; change them in `.env`):

| Role | Email | Password |
|---|---|---|
| Admin | `admin@canteen.local` | `admin123` |
| Student | `student@canteen.local` | `student123` |

> **Demo data:** the seeded order history (about 18 months, ending yesterday) is **SYNTHETIC**. Each of those orders has `data_source: "SYNTHETIC"`, and forecasts based on it carry a "DEMO RESULT" warning.
> Orders placed through the app are real and have no `data_source`.
> For a real launch, run `seed.py --reset --no-history` and retrain once there are about 4 months of real orders.

## Collections

| Collection | Fields |
|---|---|
| `users` | `_id`, `name`, `email` (unique), `password_hash`, `role` (`student` / `admin`), `created_at` |
| `menu_items` | `_id`, `name`, `category`, `price`, `description`, `is_available`, `created_at` |
| `orders` | `_id`, `user_id`, `status`, `created_at`, `updated_at`, `total_amount`, `note` |
| `order_items` | `_id`, `order_id`, `menu_item_id`, `item_name`, `category`, `quantity`, `unit_price`, `line_total` |
| `forecasts` | One record per menu item per `prediction_date`: `predicted_next_day_quantity`, `model_name`, `is_fallback`, …, `generated_at` |
| `forecast_runs` | One summary per forecast run: model info, warnings, academic period |

- **Datetimes** are stored in **UTC**. The ML module expects this: `NAIVE_DATETIME_TZ = "UTC"`.
- **Prices** always come from `menu_items`. Prices sent by the client are ignored.
- **Duplicate lines:** if one item appears twice in an order, the lines are merged into one.
- **Deleting menu items:** an item that has been ordered is *hidden* (`is_available: false`) instead of deleted, so the sales history the model learns from stays intact.

## Order status flow

```
pending → in_preparation → ready → delivered
pending / in_preparation → cancelled
```

- **Admins** move orders one step at a time. Skipping a step returns `409`.
- **Students** can cancel their own order only while it is `pending`.

## API

All routes are under `/api`. Send `Authorization: Bearer <token>` (from login or register) to the routes that need it.

| Method | Route | Who | What |
|---|---|---|---|
| POST | `/auth/register` | anyone | Student sign-up: `{name, email, password}` → `{token, user}` |
| POST | `/auth/login` | anyone | `{email, password}` → `{token, user}` |
| GET | `/auth/me` | logged in | The current user |
| GET | `/menu` | anyone | Available items |
| POST | `/orders` | logged in | `{items: [{menu_item_id, quantity}], note?}` |
| GET | `/orders/mine` | logged in | My last 50 orders, with their items |
| GET | `/orders/<id>` | owner / admin | One order |
| POST | `/orders/<id>/cancel` | owner | Cancel while `pending` |
| GET | `/admin/menu` | admin | All items, including hidden ones |
| POST / PUT / DELETE | `/admin/menu[/<id>]` | admin | Create, update or delete (hide) an item |
| GET | `/admin/orders?status=pending,ready` | admin | Orders, newest first |
| PATCH | `/admin/orders/<id>/status` | admin | `{status}` |
| GET | `/admin/dashboard` | admin | Today's orders, revenue and items sold, plus the latest stored forecast |
| POST | `/admin/forecast` | admin | Run the ML forecast (default: tomorrow; `{target_date}` optional) and store it |
| GET | `/admin/forecasts?date=` | admin | Stored forecast (default: the newest) |
| GET | `/admin/demand-analytics` | admin | Historical demand statistics |
| POST | `/admin/retrain` | admin | Retrain the model on all orders in MongoDB (about 30–60 s) |
| GET | `/admin/model-info` | admin | Model name, training range, validation and test metrics |
| GET | `/admin/forecast-accuracy` | admin | Stored forecasts compared with real sales |
| GET | `/health` | anyone | Checks the database connection |

- **Errors** come back as `{"error": "message"}` with status 400, 401, 403, 404 or 409.
- **ML errors** get clear messages:
  - no orders yet, or too little history → 400
  - no trained model → 503 ("Retrain model first")

## Where things live

```
backend/
  run.py                       start the server
  app/__init__.py              app factory, error handlers, CORS
  app/config.py                settings from .env
  app/db.py                    MongoDB connection + indexes
  app/auth.py                  JWT, login_required / admin_required
  app/routes/                  auth, menu, orders, admin (+ ML) endpoints
  app/services/forecast_service.py   MongoDB <-> ML module
  scripts/seed.py              demo data
  instance/ml/                 the backend's trained model + training reports (git-ignored)
  tests/                       pytest + mongomock
```

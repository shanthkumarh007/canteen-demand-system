# Frontend: React + Vite

This is the web app for the *Automated Food Ordering and Demand Estimation System*. It talks to the Flask API on the `backend` branch through `/api`.

## Pages

| Who | Page | What it does |
|---|---|---|
| Everyone | Log in / Create account | Students sign up themselves. The admin account comes from the backend seed script |
| Student | **Menu** | Browse by category, search, add to cart (at most 20 of an item) |
| Student | **Cart** | Change quantities, add a note for the kitchen, place the order |
| Student | **My orders** | Live status (Placed → Preparing → Ready → Collected), refreshes every 10 s; cancel while pending |
| Admin | **Dashboard** | Today's orders, revenue, open orders and top item, plus **tomorrow's ML demand forecast**: generate or refresh it, a chart of predicted vs recent history, and an item-wise table. Fallback estimates are marked "Estimate" |
| Admin | **Orders** | Kitchen board (Pending / Preparing / Ready) with one-click status moves; refreshes every 8 s; completed orders tab |
| Admin | **Menu** | Add or edit items, show or hide them, delete. Items with order history are hidden instead of deleted |
| Admin | **Analytics** | Totals; items sold per day, by weekday, by item, by category and by month |
| Admin | **ML model** | Selected model, validation and test errors, the model comparison table, the **Retrain** button, and **forecast vs actual** accuracy (with a "forecast a past day" check) |

How the charts work:
- **Colours:** blue is history or actual sales; orange is **Predicted**, always labelled and drawn dashed or striped.
- **Details:** every chart has a hover tooltip and a **Table** button that shows the same numbers.
- **Demo data:** anything based on synthetic data shows a "Demo data" banner.

## Run it

You need Node 18 or newer, and the backend running on `http://127.0.0.1:5001` (see `backend/README.md` on the `backend` branch).

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173  (/api is proxied to the backend)
npm test           # 8 tests (Vitest)
npm run build      # production build in dist/
```

- **Backend at another address:** start with `VITE_API_PROXY=http://host:port npm run dev`.
- **Demo logins:** these come from the backend seed script. In development (`npm run dev`), the login page has **Demo admin** and **Demo student** buttons that fill them in. A production build (`npm run build`) leaves them out unless you build with `VITE_SHOW_DEMO_LOGINS=true`, for example for a viva demo.

| Role | Email | Password |
|---|---|---|
| Admin | `admin@canteen.local` | `admin123` |
| Student | `student@canteen.local` | `student123` |

## Code map

```
src/
  main.jsx, App.jsx          routes + login guards (students vs admin)
  lib/api.js                 fetch wrapper (JWT from localStorage, clear error messages)
  lib/auth.jsx, lib/cart.jsx login state, cart (saved in localStorage)
  lib/useApi.js              load data (+ auto-refresh) hook
  lib/format.js              ₹, dates in India time, status labels
  components/                layout/nav, shared UI, charts (Recharts)
  pages/                     Login, Register, Menu, Cart, MyOrders
  pages/admin/               Dashboard (+ ForecastPanel), Orders, MenuManager, Analytics, Model
```

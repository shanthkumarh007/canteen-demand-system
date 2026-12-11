"""Test setup: an in-memory MongoDB (mongomock), so no database server is needed."""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import mongomock
import pytest
from bson import ObjectId
from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402

ADMIN = ("admin@test.local", "adminpass")
STUDENT = ("student@test.local", "studentpass")


@pytest.fixture()
def app(tmp_path):
    client = mongomock.MongoClient(tz_aware=False)
    app = create_app({"TESTING": True, "JWT_SECRET": "test-secret-0123456789abcdef0123456789abcdef", "MONGO_DB": "canteen_test",
                      "ML_MODEL_PATH": tmp_path / "ml" / "demand_model.joblib"}, mongo_client=client)
    db = client["canteen_test"]
    for (email, pw), role in ((ADMIN, "admin"), (STUDENT, "student")):
        db.users.insert_one({"name": role.title(), "email": email, "password_hash": generate_password_hash(pw),
                             "role": role, "created_at": datetime(2026, 1, 1)})
    app.db = db
    return app


@pytest.fixture()
def client(app):
    return app.test_client()


def _login(client, creds):
    r = client.post("/api/auth/login", json={"email": creds[0], "password": creds[1]})
    assert r.status_code == 200, r.get_json()
    return {"Authorization": f"Bearer {r.get_json()['token']}"}


@pytest.fixture()
def admin_h(client):
    return _login(client, ADMIN)


@pytest.fixture()
def student_h(client):
    return _login(client, STUDENT)


@pytest.fixture()
def menu(client, admin_h):
    items = {}
    for name, cat, price in (("Dosa", "Breakfast", 40), ("Tea", "Beverages", 12), ("Biryani", "Meals", 90)):
        r = client.post("/api/admin/menu", headers=admin_h, json={"name": name, "category": cat, "price": price})
        assert r.status_code == 201
        items[name] = r.get_json()["item"]
    return items


@pytest.fixture(scope="session")
def history():
    """~7 months of SYNTHETIC orders ending yesterday, as MongoDB documents."""
    from demand.data_generator import DEMO_MENU, generate_collections, menu_item_id
    end = date.today() - timedelta(days=1)
    col = generate_collections(str(end - timedelta(days=210)), str(end), seed=3, dirty=False)
    orders = [{"_id": ObjectId(r["_id"]), "user_id": None, "status": r["status"],
               "created_at": datetime.fromisoformat(r["created_at"]), "total_amount": r["total_amount"],
               "data_source": "SYNTHETIC"} for r in col["orders"].to_dict("records")]
    items = [{"_id": ObjectId(r["_id"]), "order_id": ObjectId(r["order_id"]),
              "menu_item_id": ObjectId(r["menu_item_id"]), "item_name": r["item_name"], "category": r["category"],
              "quantity": int(r["quantity"]), "line_total": r["line_total"]} for r in col["order_items"].to_dict("records")]
    menu = [{"_id": ObjectId(menu_item_id(k)), "name": n, "category": c, "price": float(p), "is_available": True}
            for k, n, c, p, _ in DEMO_MENU]
    return orders, items, menu


@pytest.fixture()
def with_history(app, history):
    orders, items, menu = history
    app.db.orders.insert_many([dict(o) for o in orders])
    app.db.order_items.insert_many([dict(i) for i in items])
    app.db.menu_items.insert_many([dict(m) for m in menu])
    return app

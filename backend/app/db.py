"""MongoDB access. Collections follow the agreed schema:

users        _id, name, email, password_hash, role ("student" | "admin"), created_at
menu_items   _id, name, category, price, description, is_available, created_at
orders       _id, user_id, status, created_at, updated_at, total_amount
order_items  _id, order_id, menu_item_id, item_name, category, quantity, unit_price, line_total
forecasts    prediction_date, menu_item_id, item_name, category, predicted_next_day_quantity,
             model_name, is_fallback, ..., generated_at

All datetimes are stored in UTC (PyMongo returns them as naive UTC values,
which is what the ML module expects: config.NAIVE_DATETIME_TZ = "UTC").
"""
from __future__ import annotations

from flask import current_app, g
from pymongo import ASCENDING, DESCENDING, MongoClient


def get_db():
    if "db" not in g:
        client = current_app.extensions.get("mongo_client")
        if client is None:
            client = MongoClient(current_app.config["MONGO_URI"], tz_aware=False, serverSelectionTimeoutMS=5000)
            current_app.extensions["mongo_client"] = client
        g.db = client[current_app.config["MONGO_DB"]]
    return g.db


def ensure_indexes(db) -> None:
    db.users.create_index([("email", ASCENDING)], unique=True)
    db.menu_items.create_index([("name", ASCENDING)])
    db.orders.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    db.orders.create_index([("status", ASCENDING), ("created_at", DESCENDING)])
    db.order_items.create_index([("order_id", ASCENDING)])
    db.forecasts.create_index([("prediction_date", ASCENDING), ("menu_item_id", ASCENDING)])

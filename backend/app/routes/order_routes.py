"""Student ordering and admin order management.

Order lifecycle:  pending -> in_preparation -> ready -> delivered
                  pending / in_preparation -> cancelled
Students may cancel their own order only while it is still pending.
"""
from flask import Blueprint, current_app, g, jsonify, request

from app.auth import admin_required, login_required
from app.db import get_db
from app.utils import ApiError, oid, require_json, to_json, utcnow

bp = Blueprint("orders", __name__)

STATUSES = ["pending", "in_preparation", "ready", "delivered", "cancelled"]
NEXT_STATUS = {
    "pending": {"in_preparation", "cancelled"},
    "in_preparation": {"ready", "cancelled"},
    "ready": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


def _with_items(db, orders: list[dict]) -> list[dict]:
    ids = [o["_id"] for o in orders]
    by_order: dict = {}
    for line in db.order_items.find({"order_id": {"$in": ids}}):
        by_order.setdefault(line["order_id"], []).append(line)
    users = {u["_id"]: u for u in db.users.find({"_id": {"$in": list({o.get("user_id") for o in orders})}},
                                                {"name": 1, "email": 1})}
    out = []
    for o in orders:
        doc = to_json(o)
        doc["items"] = to_json(by_order.get(o["_id"], []))
        u = users.get(o.get("user_id"))
        doc["customer"] = None if u is None else {"name": u.get("name"), "email": u.get("email")}
        out.append(doc)
    return out


@bp.post("/api/orders")
@login_required
def place_order():
    data = require_json("items")
    lines = data["items"]
    if not isinstance(lines, list) or not lines:
        raise ApiError("Add at least one item to the order")
    db = get_db()
    qty_by_item: dict = {}
    for line in lines:
        if not isinstance(line, dict):
            raise ApiError("Each item needs menu_item_id and quantity")
        q = line.get("quantity")
        if not isinstance(q, int) or isinstance(q, bool) or q < 1:
            raise ApiError("Quantity must be a whole number of at least 1")
        _id = oid(line.get("menu_item_id"), "menu item id")
        qty_by_item[_id] = qty_by_item.get(_id, 0) + q          # same item twice -> one line
    menu = {m["_id"]: m for m in db.menu_items.find({"_id": {"$in": list(qty_by_item)}})}
    order_lines, total = [], 0.0
    for _id, q in qty_by_item.items():
        item = menu.get(_id)
        if item is None or not item.get("is_available", True):
            raise ApiError(f"{item['name'] if item else 'An item'} is not available right now", 409)
        if q > current_app.config["MAX_QTY_PER_LINE"]:
            raise ApiError(f"At most {current_app.config['MAX_QTY_PER_LINE']} of one item per order")
        price = float(item.get("price", 0))
        order_lines.append({"menu_item_id": _id, "item_name": item["name"], "category": item.get("category"),
                            "quantity": q, "unit_price": price, "line_total": round(price * q, 2)})
        total += price * q
    now = utcnow()
    order = {"user_id": g.user["_id"], "status": "pending", "created_at": now, "updated_at": now,
             "total_amount": round(total, 2), "note": str(data.get("note") or "")[:200]}
    order["_id"] = db.orders.insert_one(order).inserted_id
    for line in order_lines:
        line["order_id"] = order["_id"]
    db.order_items.insert_many(order_lines)
    return jsonify({"order": _with_items(db, [order])[0]}), 201


@bp.get("/api/orders/mine")
@login_required
def my_orders():
    db = get_db()
    orders = list(db.orders.find({"user_id": g.user["_id"]}).sort("created_at", -1).limit(50))
    return jsonify({"orders": _with_items(db, orders)})


@bp.get("/api/orders/<order_id>")
@login_required
def get_order(order_id):
    db = get_db()
    order = db.orders.find_one({"_id": oid(order_id, "order id")})
    if order is None or (g.user["role"] != "admin" and order.get("user_id") != g.user["_id"]):
        raise ApiError("Order not found", 404)
    return jsonify({"order": _with_items(db, [order])[0]})


@bp.post("/api/orders/<order_id>/cancel")
@login_required
def cancel_my_order(order_id):
    db = get_db()
    res = db.orders.update_one({"_id": oid(order_id, "order id"), "user_id": g.user["_id"], "status": "pending"},
                               {"$set": {"status": "cancelled", "updated_at": utcnow()}})
    if res.matched_count == 0:
        raise ApiError("Only your own pending orders can be cancelled", 409)
    return jsonify({"order": _with_items(db, [db.orders.find_one({"_id": oid(order_id)})])[0]})


@bp.get("/api/admin/orders")
@admin_required
def admin_orders():
    """?status=pending,in_preparation  &limit=100 (newest first)."""
    db = get_db()
    query = {}
    status = request.args.get("status")
    if status:
        wanted = [s for s in status.split(",") if s in STATUSES]
        query["status"] = {"$in": wanted}
    limit = min(int(request.args.get("limit", 100)), 500)
    orders = list(db.orders.find(query).sort("created_at", -1).limit(limit))
    return jsonify({"orders": _with_items(db, orders)})


@bp.patch("/api/admin/orders/<order_id>/status")
@admin_required
def set_status(order_id):
    new = require_json("status")["status"]
    if new not in STATUSES:
        raise ApiError(f"Status must be one of: {', '.join(STATUSES)}")
    db = get_db()
    order = db.orders.find_one({"_id": oid(order_id, "order id")})
    if order is None:
        raise ApiError("Order not found", 404)
    if new not in NEXT_STATUS[order["status"]]:
        raise ApiError(f"Cannot change an order from {order['status']} to {new}", 409)
    # only move it if nobody else changed it in the meantime
    res = db.orders.update_one({"_id": order["_id"], "status": order["status"]},
                               {"$set": {"status": new, "updated_at": utcnow()}})
    if res.matched_count == 0:
        raise ApiError("The order was just updated by someone else; refresh and try again", 409)
    return jsonify({"order": _with_items(db, [db.orders.find_one({"_id": order["_id"]})])[0]})

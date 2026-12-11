from flask import Blueprint, jsonify, request

from app.auth import admin_required
from app.db import get_db
from app.utils import ApiError, oid, require_json, to_json, utcnow

bp = Blueprint("menu", __name__)
CATEGORIES = ["Breakfast", "Meals", "Snacks", "Beverages"]


def _clean_item(data: dict, partial: bool = False) -> dict:
    item = {}
    if "name" in data or not partial:
        name = str(data.get("name", "")).strip()
        if not name:
            raise ApiError("Name is required")
        item["name"] = name[:60]
    if "category" in data or not partial:
        cat = str(data.get("category", "")).strip()
        if not cat:
            raise ApiError("Category is required")
        item["category"] = cat[:30]
    if "price" in data or not partial:
        try:
            price = float(data.get("price"))
        except (TypeError, ValueError):
            raise ApiError("Price must be a number")
        if not 0 < price <= 10000:
            raise ApiError("Price must be between 1 and 10000")
        item["price"] = round(price, 2)
    if "description" in data:
        item["description"] = str(data.get("description") or "")[:200]
    if "is_available" in data:
        item["is_available"] = bool(data["is_available"])
    return item


@bp.get("/api/menu")
def public_menu():
    """Items students can order right now."""
    items = get_db().menu_items.find({"is_available": True}).sort([("category", 1), ("name", 1)])
    return jsonify({"items": to_json(list(items)), "categories": CATEGORIES})


@bp.get("/api/admin/menu")
@admin_required
def admin_menu():
    items = get_db().menu_items.find().sort([("category", 1), ("name", 1)])
    return jsonify({"items": to_json(list(items)), "categories": CATEGORIES})


@bp.post("/api/admin/menu")
@admin_required
def create_item():
    item = _clean_item(require_json())
    item.setdefault("description", "")
    item.setdefault("is_available", True)
    item["created_at"] = utcnow()
    item["_id"] = get_db().menu_items.insert_one(item).inserted_id
    return jsonify({"item": to_json(item)}), 201


@bp.put("/api/admin/menu/<item_id>")
@admin_required
def update_item(item_id):
    changes = _clean_item(require_json(), partial=True)
    if not changes:
        raise ApiError("Nothing to update")
    db = get_db()
    res = db.menu_items.update_one({"_id": oid(item_id, "menu item id")}, {"$set": changes})
    if res.matched_count == 0:
        raise ApiError("Menu item not found", 404)
    return jsonify({"item": to_json(db.menu_items.find_one({"_id": oid(item_id)}))})


@bp.delete("/api/admin/menu/<item_id>")
@admin_required
def delete_item(item_id):
    """Items that were ever ordered are only hidden (is_available = False), so the
    sales history the ML model learns from keeps pointing at a real item."""
    db = get_db()
    _id = oid(item_id, "menu item id")
    if db.menu_items.find_one({"_id": _id}) is None:
        raise ApiError("Menu item not found", 404)
    if db.order_items.find_one({"menu_item_id": _id}) is not None:
        db.menu_items.update_one({"_id": _id}, {"$set": {"is_available": False}})
        return jsonify({"deleted": False, "hidden": True,
                        "message": "Item has order history, so it was hidden instead of deleted"})
    db.menu_items.delete_one({"_id": _id})
    return jsonify({"deleted": True})

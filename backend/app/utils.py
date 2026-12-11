"""Small helpers: JSON conversion, ObjectId parsing, API errors."""
from __future__ import annotations

from datetime import date, datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def utcnow() -> datetime:
    """Naive UTC 'now' (how PyMongo stores and returns datetimes)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def oid(value, what: str = "id") -> ObjectId:
    try:
        return ObjectId(str(value))
    except (InvalidId, TypeError):
        raise ApiError(f"Invalid {what}", 400)


def to_json(value):
    """Mongo document(s) -> JSON-safe values: ObjectId -> str, datetime -> ISO-8601 UTC."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k == "password_hash":
                continue
            out["id" if k == "_id" else k] = to_json(v)
        return out
    if isinstance(value, (list, tuple)):
        return [to_json(v) for v in value]
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value.isoformat(timespec="seconds") + "Z"
    if isinstance(value, date):
        return value.isoformat()
    return value


def require_json(*fields):
    from flask import request
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object")
    missing = [f for f in fields if data.get(f) in (None, "")]
    if missing:
        raise ApiError(f"Missing field(s): {', '.join(missing)}")
    return data

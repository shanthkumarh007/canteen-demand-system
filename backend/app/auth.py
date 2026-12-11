"""JWT authentication and role checks."""
from __future__ import annotations

from datetime import timedelta
from functools import wraps

import jwt
from flask import current_app, g, request

from app.db import get_db
from app.utils import ApiError, oid, utcnow


def make_token(user: dict) -> str:
    payload = {"sub": str(user["_id"]), "role": user["role"],
               "exp": utcnow() + timedelta(hours=current_app.config["JWT_HOURS"])}
    return jwt.encode(payload, current_app.config["JWT_SECRET"], algorithm="HS256")


def _current_user() -> dict:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise ApiError("Please log in", 401)
    try:
        payload = jwt.decode(header[7:], current_app.config["JWT_SECRET"], algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise ApiError("Session expired, please log in again", 401)
    except jwt.InvalidTokenError:
        raise ApiError("Invalid token, please log in again", 401)
    user = get_db().users.find_one({"_id": oid(payload.get("sub"), "token")})
    if user is None:
        raise ApiError("Account not found", 401)
    return user


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        g.user = _current_user()
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        g.user = _current_user()
        if g.user.get("role") != "admin":
            raise ApiError("Admin access only", 403)
        return view(*args, **kwargs)
    return wrapper

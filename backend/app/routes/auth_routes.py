import re

from flask import Blueprint, g, jsonify
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth import login_required, make_token
from app.db import get_db
from app.utils import ApiError, require_json, to_json, utcnow

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@bp.post("/register")
def register():
    """Students sign up themselves. Admin accounts are created by scripts/seed.py."""
    data = require_json("name", "email", "password")
    name, email = str(data["name"]).strip(), str(data["email"]).strip().lower()
    password = str(data["password"])
    if not EMAIL_RE.match(email):
        raise ApiError("Enter a valid email address")
    if len(password) < 6:
        raise ApiError("Password must be at least 6 characters")
    user = {"name": name[:80], "email": email, "password_hash": generate_password_hash(password),
            "role": "student", "created_at": utcnow()}
    try:
        user["_id"] = get_db().users.insert_one(user).inserted_id
    except DuplicateKeyError:
        raise ApiError("An account with this email already exists", 409)
    return jsonify({"token": make_token(user), "user": to_json(user)}), 201


@bp.post("/login")
def login():
    data = require_json("email", "password")
    user = get_db().users.find_one({"email": str(data["email"]).strip().lower()})
    if user is None or not check_password_hash(user["password_hash"], str(data["password"])):
        raise ApiError("Wrong email or password", 401)
    return jsonify({"token": make_token(user), "user": to_json(user)})


@bp.get("/me")
@login_required
def me():
    return jsonify({"user": to_json(g.user)})

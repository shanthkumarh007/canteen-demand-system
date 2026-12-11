"""Flask application factory for the canteen food-ordering backend."""
from __future__ import annotations

import logging

from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from app.config import DEV_SECRET, Config, add_ml_module_to_path
from app.utils import ApiError

log = logging.getLogger(__name__)


def create_app(overrides: dict | None = None, mongo_client=None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    if app.config["JWT_SECRET"] == DEV_SECRET and not app.config.get("TESTING"):
        log.warning("JWT_SECRET is the development default. Set JWT_SECRET in backend/.env.")
    add_ml_module_to_path(app.config["ML_MODULE_DIR"])
    if mongo_client is not None:
        app.extensions["mongo_client"] = mongo_client
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    from app.routes import admin_routes, auth_routes, menu_routes, order_routes
    for module in (auth_routes, menu_routes, order_routes, admin_routes):
        app.register_blueprint(module.bp)

    from demand.mongo_input import DataValidationError
    from demand.predict import ModelNotFoundError

    @app.errorhandler(ApiError)
    def _api_error(e):
        return jsonify({"error": e.message}), e.status

    @app.errorhandler(DataValidationError)
    def _bad_data(e):
        return jsonify({"error": str(e)}), 400

    @app.errorhandler(ModelNotFoundError)
    def _no_model(e):
        return jsonify({"error": "No trained model yet. Click 'Retrain model' on the ML page first.",
                        "detail": str(e)}), 503

    @app.errorhandler(HTTPException)
    def _http(e):
        return jsonify({"error": e.description}), e.code

    @app.errorhandler(Exception)
    def _unexpected(e):
        log.exception("Unhandled error")
        return jsonify({"error": "Something went wrong on the server"}), 500

    @app.get("/api/health")
    def health():
        from app.db import get_db
        get_db().command("ping")
        return jsonify({"status": "ok"})

    with app.app_context():
        from app.db import ensure_indexes, get_db
        try:
            ensure_indexes(get_db())
        except Exception as e:  # database not running yet: the app still starts
            log.warning("Could not create MongoDB indexes (%s). Is MongoDB running?", e)
    return app

from flask import Blueprint, jsonify

health_blueprint = Blueprint("health", __name__)


@health_blueprint.get("/health")
def health():
    """Return liveness status; this endpoint does not check database readiness."""
    return jsonify({"status": "ok"}), 200

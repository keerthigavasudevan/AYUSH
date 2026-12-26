from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models import StaffUser

auth_blueprint = Blueprint("auth", __name__)


@auth_blueprint.post("/auth/login")
def login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_request"}), 400

    username = payload.get("username")
    password = payload.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "invalid_request"}), 400

    staff_user = StaffUser.query.filter_by(username=username.strip().lower()).first()
    if (
        staff_user is None
        or not staff_user.is_active
        or not check_password_hash(staff_user.password_hash, password)
    ):
        return jsonify({"error": "invalid_credentials"}), 401

    token = create_access_token(identity=staff_user.id)
    return jsonify({"access_token": token, "token_type": "Bearer"}), 200

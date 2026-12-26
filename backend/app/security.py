from functools import wraps

from flask import g, jsonify
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from app.extensions import db
from app.models import StaffUser


def roles_required(*roles: str):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            verify_jwt_in_request()
            staff_user = db.session.get(StaffUser, get_jwt_identity())
            if staff_user is None or not staff_user.is_active:
                return jsonify({"error": "unauthorized"}), 401
            if staff_user.role not in roles:
                return jsonify({"error": "forbidden"}), 403

            g.current_staff_user = staff_user
            return view(*args, **kwargs)

        return wrapped

    return decorator

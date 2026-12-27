from functools import wraps

from flask import g, jsonify
from flask_jwt_extended import get_jwt, get_jwt_identity, verify_jwt_in_request

from app.extensions import db
from app.models import Patient, PatientGuardian, StaffUser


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


def guardian_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        verify_jwt_in_request()
        claims = get_jwt()
        if claims.get("principal_type") != "guardian":
            return jsonify({"error": "unauthorized"}), 401
        guardian = db.session.get(PatientGuardian, get_jwt_identity())
        if guardian is None or not guardian.portal_active or not guardian.is_authorized:
            return jsonify({"error": "unauthorized"}), 401
        g.current_guardian = guardian
        return view(*args, **kwargs)

    return wrapped


def patient_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        verify_jwt_in_request()
        claims = get_jwt()
        if claims.get("principal_type") != "patient":
            return jsonify({"error": "unauthorized"}), 401
        patient = db.session.get(Patient, get_jwt_identity())
        if patient is None or not patient.portal_active:
            return jsonify({"error": "unauthorized"}), 401
        g.current_patient = patient
        return view(*args, **kwargs)

    return wrapped

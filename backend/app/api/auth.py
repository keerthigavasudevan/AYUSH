from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models import Patient, PatientGuardian, StaffUser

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
    return jsonify(
        {
            "access_token": token,
            "token_type": "Bearer",
            "role": staff_user.role,
        }
    ), 200


@auth_blueprint.post("/auth/guardian/login")
def guardian_login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_request"}), 400

    username = payload.get("username")
    password = payload.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "invalid_request"}), 400

    guardian = PatientGuardian.query.filter_by(
        portal_username=username.strip().lower()
    ).first()
    if (
        guardian is None
        or not guardian.portal_active
        or not guardian.is_authorized
        or guardian.portal_password_hash is None
        or not check_password_hash(guardian.portal_password_hash, password)
    ):
        return jsonify({"error": "invalid_credentials"}), 401

    token = create_access_token(
        identity=guardian.id,
        additional_claims={"principal_type": "guardian"},
    )
    return jsonify(
        {
            "access_token": token,
            "token_type": "Bearer",
            "patient_id": guardian.patient_id,
        }
    ), 200


@auth_blueprint.post("/auth/patient/login")
def patient_login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_request"}), 400
    username = payload.get("username")
    password = payload.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "invalid_request"}), 400

    patient = Patient.query.filter_by(portal_username=username.strip().lower()).first()
    if (
        patient is None
        or not patient.portal_active
        or patient.portal_password_hash is None
        or not check_password_hash(patient.portal_password_hash, password)
    ):
        return jsonify({"error": "invalid_credentials"}), 401
    token = create_access_token(
        identity=patient.id,
        additional_claims={"principal_type": "patient"},
    )
    return jsonify(
        {
            "access_token": token,
            "token_type": "Bearer",
            "patient_id": patient.id,
        }
    ), 200

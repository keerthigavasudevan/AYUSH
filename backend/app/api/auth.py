import hashlib
import re
import secrets
from datetime import date

from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models import Patient, PatientGuardian, StaffUser

auth_blueprint = Blueprint("auth", __name__)

ALLOWED_GENDERS = {
    "Male",
    "Female",
    "Other",
    "Prefer not to say",
}
BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-", "Unknown"}
MOBILE_PATTERN = re.compile(r"^\+?[1-9][0-9]{9,14}$")
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,79}$")

REGISTRATION_FIELDS = {
    "full_name",
    "date_of_birth",
    "gender",
    "mobile",
    "blood_group",
    "address",
    "existing_conditions",
    "allergies",
    "previous_surgeries",
    "current_medications",
    "emergency_contact_name",
    "emergency_contact_mobile",
    "username",
    "password",
}


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _optional_text(payload, field, max_length):
    value = payload.get(field)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value.strip()) > max_length:
        raise ValueError(field)
    return value.strip()


def _valid_mobile(value):
    return isinstance(value, str) and MOBILE_PATTERN.fullmatch(value.strip()) is not None


@auth_blueprint.post("/auth/patient/register")
def patient_register():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - REGISTRATION_FIELDS:
        return jsonify({"error": "invalid_request"}), 400

    full_name = payload.get("full_name")
    date_of_birth = payload.get("date_of_birth")
    gender = payload.get("gender")
    mobile = payload.get("mobile")
    username = payload.get("username")
    password = payload.get("password")

    if not isinstance(full_name, str) or not full_name.strip() or len(full_name.strip()) > 160:
        return jsonify({"error": "invalid_full_name"}), 400
    if not isinstance(date_of_birth, str):
        return jsonify({"error": "invalid_date_of_birth"}), 400
    try:
        parsed_date_of_birth = date.fromisoformat(date_of_birth)
    except ValueError:
        return jsonify({"error": "invalid_date_of_birth"}), 400
    if parsed_date_of_birth.isoformat() != date_of_birth or parsed_date_of_birth > date.today():
        return jsonify({"error": "invalid_date_of_birth"}), 400
    if gender not in ALLOWED_GENDERS:
        return jsonify({"error": "invalid_gender"}), 400
    if not _valid_mobile(mobile):
        return jsonify({"error": "invalid_mobile"}), 400
    mobile = mobile.strip()
    if not isinstance(username, str) or not USERNAME_PATTERN.fullmatch(username.strip()):
        return jsonify({"error": "invalid_username"}), 400
    username = username.strip().lower()
    if not isinstance(password, str) or len(password) < 12 or len(password) > 128:
        return jsonify({"error": "invalid_password"}), 400

    blood_group = payload.get("blood_group")
    if blood_group not in BLOOD_GROUPS:
        return jsonify({"error": "invalid_blood_group"}), 400

    try:
        address = _optional_text(payload, "address", 500)
        existing_conditions = _optional_text(payload, "existing_conditions", 2000)
        allergies = _optional_text(payload, "allergies", 2000)
        previous_surgeries = _optional_text(payload, "previous_surgeries", 2000)
        current_medications = _optional_text(payload, "current_medications", 2000)
        emergency_contact_name = _optional_text(payload, "emergency_contact_name", 160)
        emergency_contact_mobile = _optional_text(payload, "emergency_contact_mobile", 20)
    except ValueError:
        return jsonify({"error": "invalid_registration_field"}), 400

    if emergency_contact_mobile and not _valid_mobile(emergency_contact_mobile):
        return jsonify({"error": "invalid_emergency_contact_mobile"}), 400

    if Patient.query.filter_by(portal_username=username).first():
        return jsonify({"error": "username_exists"}), 409
    if Patient.query.filter_by(mobile=mobile).first():
        return jsonify({"error": "mobile_exists"}), 409

    qr_token = secrets.token_urlsafe(32)
    patient = Patient(
        full_name=full_name.strip(),
        date_of_birth=parsed_date_of_birth,
        gender=gender,
        mobile=mobile,
        blood_group=blood_group,
        address=address,
        existing_conditions=existing_conditions,
        allergies=allergies,
        previous_surgeries=previous_surgeries,
        current_medications=current_medications,
        emergency_contact_name=emergency_contact_name,
        emergency_contact_mobile=emergency_contact_mobile,
        portal_username=username,
        portal_password_hash=generate_password_hash(password),
        portal_active=True,
        qr_token_hash=_token_digest(qr_token),
        created_by=None,
    )
    db.session.add(patient)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if Patient.query.filter_by(portal_username=username).first():
            return jsonify({"error": "username_exists"}), 409
        if Patient.query.filter_by(mobile=mobile).first():
            return jsonify({"error": "mobile_exists"}), 409
        return jsonify({"error": "registration_failed"}), 500

    return jsonify({
        "patient_id": patient.id,
        "username": patient.portal_username,
        "full_name": patient.full_name,
        "qr_token": qr_token,
        "message": "Patient account created successfully.",
    }), 201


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

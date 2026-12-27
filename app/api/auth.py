import hashlib
import re
import secrets
from datetime import date

from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models import Patient, PatientGuardian, StaffUser

auth_blueprint = Blueprint("auth", __name__)

PROFILE_TEXT_FIELDS = {
    "address": ("address", 500),
    "conditions": ("existing_conditions", 2000),
    "allergies": ("allergies", 2000),
    "surgeries": ("previous_surgeries", 2000),
    "medications": ("current_medications", 2000),
    "emergency_name": ("emergency_contact_name", 160),
}
PROFILE_ALLOWED_FIELDS = {
    "username",
    "password",
    "full_name",
    "date_of_birth",
    "gender",
    "mobile",
    "blood_group",
    "address",
    "conditions",
    "allergies",
    "surgeries",
    "medications",
    "emergency_name",
    "emergency_mobile",
}
GENDER_VALUES = {"Male", "Female", "Other", "Prefer not to say"}
BLOOD_GROUP_VALUES = {"A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-", "Unknown"}


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _validate_patient_profile_payload(payload, require_registration):
    if not isinstance(payload, dict) or set(payload) - PROFILE_ALLOWED_FIELDS:
        return None, "invalid_request"

    required = {
        "username",
        "password",
        "full_name",
        "date_of_birth",
        "gender",
        "mobile",
    }
    if require_registration and required - set(payload):
        return None, "invalid_request"

    cleaned = {}

    if "username" in payload:
        username = payload["username"]
        if (
            not isinstance(username, str)
            or not username.strip()
            or len(username.strip()) > 80
        ):
            return None, "invalid_username"
        cleaned["username"] = username.strip().lower()

    if "password" in payload:
        password = payload["password"]
        if not isinstance(password, str) or len(password) < 12:
            return None, "invalid_password"
        cleaned["password"] = password

    if "full_name" in payload:
        full_name = payload["full_name"]
        if (
            not isinstance(full_name, str)
            or not full_name.strip()
            or len(full_name.strip()) > 160
        ):
            return None, "invalid_full_name"
        cleaned["full_name"] = full_name.strip()

    if "date_of_birth" in payload:
        date_of_birth = payload["date_of_birth"]
        if not isinstance(date_of_birth, str):
            return None, "invalid_date_of_birth"
        try:
            parsed_date = date.fromisoformat(date_of_birth)
        except ValueError:
            return None, "invalid_date_of_birth"
        if parsed_date.isoformat() != date_of_birth or parsed_date > date.today():
            return None, "invalid_date_of_birth"
        cleaned["date_of_birth"] = parsed_date

    if "gender" in payload:
        gender = payload["gender"]
        if gender not in GENDER_VALUES:
            return None, "invalid_gender"
        cleaned["gender"] = gender

    if "mobile" in payload:
        mobile = payload["mobile"]
        if (
            not isinstance(mobile, str)
            or re.fullmatch(r"[0-9+() -]{7,20}", mobile.strip()) is None
        ):
            return None, "invalid_mobile"
        cleaned["mobile"] = mobile.strip()

    if "blood_group" in payload:
        blood_group = payload["blood_group"]
        if blood_group not in BLOOD_GROUP_VALUES and blood_group != "":
            return None, "invalid_blood_group"
        cleaned["blood_group"] = blood_group or None

    for payload_key, (model_key, max_length) in PROFILE_TEXT_FIELDS.items():
        if payload_key not in payload:
            continue
        value = payload[payload_key]
        if value is None or value == "":
            cleaned[model_key] = None
            continue
        if not isinstance(value, str) or len(value.strip()) > max_length:
            return None, "invalid_" + payload_key
        cleaned[model_key] = value.strip()

    if "emergency_mobile" in payload:
        emergency_mobile = payload["emergency_mobile"]
        if emergency_mobile is None or emergency_mobile == "":
            cleaned["emergency_contact_mobile"] = None
        elif (
            not isinstance(emergency_mobile, str)
            or re.fullmatch(r"[0-9+() -]{7,20}", emergency_mobile.strip()) is None
        ):
            return None, "invalid_emergency_mobile"
        else:
            cleaned["emergency_contact_mobile"] = emergency_mobile.strip()

    return cleaned, None


@auth_blueprint.post("/auth/patient/register")
def register_patient():
    payload = request.get_json(silent=True)
    cleaned, error = _validate_patient_profile_payload(payload, True)
    if error:
        return jsonify({"error": error}), 400

    username = cleaned["username"]
    if Patient.query.filter_by(portal_username=username).first():
        return jsonify({"error": "username_exists"}), 409

    qr_token = secrets.token_urlsafe(32)
    patient = Patient(
        full_name=cleaned["full_name"],
        date_of_birth=cleaned["date_of_birth"],
        qr_token_hash=_token_digest(qr_token),
        portal_username=username,
        portal_password_hash=generate_password_hash(cleaned["password"]),
        portal_active=True,
        gender=cleaned["gender"],
        mobile=cleaned["mobile"],
        blood_group=cleaned.get("blood_group"),
        address=cleaned.get("address"),
        existing_conditions=cleaned.get("existing_conditions"),
        allergies=cleaned.get("allergies"),
        previous_surgeries=cleaned.get("previous_surgeries"),
        current_medications=cleaned.get("current_medications"),
        emergency_contact_name=cleaned.get("emergency_contact_name"),
        emergency_contact_mobile=cleaned.get("emergency_contact_mobile"),
    )
    db.session.add(patient)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "username_exists"}), 409

    return jsonify(
        {
            "patient_id": patient.id,
            "portal_username": patient.portal_username,
            "full_name": patient.full_name,
            "date_of_birth": patient.date_of_birth.isoformat(),
            "qr_token": qr_token,
        }
    ), 201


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
    full_name = payload.get("full_name")
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "invalid_request"}), 400

    patient = Patient.query.filter_by(portal_username=username.strip().lower()).first()
    if (
        patient is None
        or not patient.portal_active
        or patient.portal_password_hash is None
        or not check_password_hash(patient.portal_password_hash, password)
        or (
            full_name is not None
            and (
                not isinstance(full_name, str)
                or full_name.strip().casefold() != patient.full_name.casefold()
            )
        )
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

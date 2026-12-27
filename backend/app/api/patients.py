import hashlib
import secrets
from datetime import date

from flask import Blueprint, g, jsonify, request
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models import Patient, PatientConsent
from app.security import roles_required

patients_blueprint = Blueprint("patients", __name__)
STAFF_ROLES = ("admin", "doctor", "receptionist")
REGISTRATION_ROLES = ("admin", "receptionist")


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _patient_or_404(patient_id: str):
    patient = db.session.get(Patient, patient_id)
    if patient is None:
        return None, (jsonify({"error": "patient_not_found"}), 404)
    return patient, None


@patients_blueprint.post("/patients")
@roles_required(*REGISTRATION_ROLES)
def register_patient():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_request"}), 400

    full_name = payload.get("full_name")
    date_of_birth = payload.get("date_of_birth")
    if (
        not isinstance(full_name, str)
        or not full_name.strip()
        or len(full_name.strip()) > 160
    ):
        return jsonify({"error": "invalid_full_name"}), 400
    if not isinstance(date_of_birth, str):
        return jsonify({"error": "invalid_date_of_birth"}), 400

    try:
        parsed_date_of_birth = date.fromisoformat(date_of_birth)
    except ValueError:
        return jsonify({"error": "invalid_date_of_birth"}), 400
    if (
        parsed_date_of_birth.isoformat() != date_of_birth
        or parsed_date_of_birth > date.today()
    ):
        return jsonify({"error": "invalid_date_of_birth"}), 400

    qr_token = secrets.token_urlsafe(32)
    patient = Patient(
        full_name=full_name.strip(),
        date_of_birth=parsed_date_of_birth,
        qr_token_hash=_token_digest(qr_token),
        created_by=g.current_staff_user.id,
    )
    db.session.add(patient)
    db.session.commit()

    return (
        jsonify(
            {
                "patient_id": patient.id,
                "full_name": patient.full_name,
                "date_of_birth": patient.date_of_birth.isoformat(),
                "qr_token": qr_token,
            }
        ),
        201,
    )


@patients_blueprint.put("/patients/<string:patient_id>/portal")
@roles_required("admin", "receptionist")
def configure_patient_portal(patient_id):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - {"username", "password", "portal_active"}:
        return jsonify({"error": "invalid_request"}), 400

    portal_active = payload.get("portal_active", True)
    if type(portal_active) is not bool:
        return jsonify({"error": "invalid_portal_status"}), 400

    username = payload.get("username")
    password = payload.get("password")
    if not isinstance(username, str) or not username.strip() or len(username.strip()) > 80:
        return jsonify({"error": "invalid_portal_username"}), 400
    username = username.strip().lower()
    existing = Patient.query.filter(
        Patient.portal_username == username,
        Patient.id != patient.id,
    ).first()
    if existing:
        return jsonify({"error": "portal_username_exists"}), 409
    if not isinstance(password, str) or len(password) < 12:
        return jsonify({"error": "invalid_portal_password"}), 400

    patient.portal_username = username
    patient.portal_password_hash = generate_password_hash(password)
    patient.portal_active = portal_active
    db.session.commit()
    return jsonify(
        {
            "patient_id": patient.id,
            "portal_username": patient.portal_username,
            "portal_active": patient.portal_active,
        }
    ), 200


@patients_blueprint.post("/patients/lookup-by-qr")
@roles_required(*STAFF_ROLES)
def lookup_patient_by_qr():
    payload = request.get_json(silent=True)
    token = payload.get("qr_token") if isinstance(payload, dict) else None
    if not isinstance(token, str) or not 32 <= len(token) <= 128:
        return jsonify({"error": "invalid_qr_token"}), 400

    patient = Patient.query.filter_by(qr_token_hash=_token_digest(token)).first()
    if patient is None:
        return jsonify({"error": "patient_not_found"}), 404

    return (
        jsonify(
            {
                "patient_id": patient.id,
                "full_name": patient.full_name,
            }
        ),
        200,
    )


@patients_blueprint.post("/patients/<string:patient_id>/qr-token")
@roles_required(*REGISTRATION_ROLES)
def rotate_patient_qr_token(patient_id: str):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response

    qr_token = secrets.token_urlsafe(32)
    patient.qr_token_hash = _token_digest(qr_token)
    db.session.commit()
    return jsonify({"patient_id": patient.id, "qr_token": qr_token}), 200


@patients_blueprint.post("/patients/<string:patient_id>/consent")
@roles_required(*STAFF_ROLES)
def record_patient_consent(patient_id: str):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_request"}), 400

    status = payload.get("status")
    method = payload.get("method")
    if status == "granted" and method not in ("written", "verbal"):
        return jsonify({"error": "invalid_consent_method"}), 400
    if status == "revoked" and method != "patient_request":
        return jsonify({"error": "invalid_consent_method"}), 400
    if status not in ("granted", "revoked"):
        return jsonify({"error": "invalid_consent_status"}), 400

    consent = PatientConsent(
        patient_id=patient.id,
        status=status,
        method=method,
        recorded_by=g.current_staff_user.id,
    )
    db.session.add(consent)
    db.session.commit()
    return (
        jsonify(
            {
                "consent_id": consent.id,
                "patient_id": patient.id,
                "purpose": consent.purpose,
                "status": consent.status,
                "method": consent.method,
                "recorded_at": consent.created_at.isoformat(),
            }
        ),
        201,
    )


@patients_blueprint.get("/patients/<string:patient_id>/consent")
@roles_required(*STAFF_ROLES)
def get_patient_consent(patient_id: str):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response

    consent = (
        PatientConsent.query.filter_by(
            patient_id=patient.id, purpose="previous_history"
        )
        .order_by(PatientConsent.created_at.desc(), PatientConsent.id.desc())
        .first()
    )
    if consent is None:
        return (
            jsonify(
                {
                    "patient_id": patient.id,
                    "purpose": "previous_history",
                    "status": "not_recorded",
                    "granted": False,
                }
            ),
            200,
        )

    return (
        jsonify(
            {
                "patient_id": patient.id,
                "purpose": consent.purpose,
                "status": consent.status,
                "granted": consent.status == "granted",
                "method": consent.method,
                "recorded_at": consent.created_at.isoformat(),
            }
        ),
        200,
    )


@patients_blueprint.get("/patients/<string:patient_id>/consents")
@roles_required(*STAFF_ROLES)
def list_patient_consent_history(patient_id: str):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response

    consents = (
        PatientConsent.query.filter_by(
            patient_id=patient.id,
            purpose="previous_history",
        )
        .order_by(PatientConsent.created_at.desc(), PatientConsent.id.desc())
        .all()
    )
    return jsonify(
        {
            "patient_id": patient.id,
            "consents": [
                {
                    "consent_id": consent.id,
                    "status": consent.status,
                    "method": consent.method,
                    "recorded_by": consent.recorded_by,
                    "recorded_at": consent.created_at.isoformat(),
                }
                for consent in consents
            ],
        }
    ), 200

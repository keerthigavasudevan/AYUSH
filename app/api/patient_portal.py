from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from app.api.auth import _validate_patient_profile_payload
from app.extensions import db
from app.models import (
    LabReport,
    LabResult,
    Patient,
    PatientConsent,
    PatientDeliveryAddress,
    PatientGuardian,
    Prescription,
    RefillSchedule,
)
from app.security import patient_required

patient_portal_blueprint = Blueprint("patient_portal", __name__)


def _patient_profile_json(patient):
    return {
        "patient_id": patient.id,
        "portal_username": patient.portal_username,
        "full_name": patient.full_name,
        "date_of_birth": patient.date_of_birth.isoformat(),
        "gender": patient.gender,
        "mobile": patient.mobile,
        "blood_group": patient.blood_group,
        "address": patient.address,
        "conditions": patient.existing_conditions,
        "allergies": patient.allergies,
        "surgeries": patient.previous_surgeries,
        "medications": patient.current_medications,
        "emergency_name": patient.emergency_contact_name,
        "emergency_mobile": patient.emergency_contact_mobile,
    }


@patient_portal_blueprint.get("/patient/profile")
@patient_required
def patient_profile():
    return jsonify(_patient_profile_json(g.current_patient)), 200


@patient_portal_blueprint.put("/patient/profile")
@patient_required
def update_patient_profile():
    payload = request.get_json(silent=True)
    cleaned, error = _validate_patient_profile_payload(payload, False)
    if error or not cleaned:
        return jsonify({"error": error or "invalid_request"}), 400

    patient = g.current_patient
    username = cleaned.pop("username", None)
    password = cleaned.pop("password", None)
    if username is not None:
        existing = Patient.query.filter(
            Patient.portal_username == username,
            Patient.id != patient.id,
        ).first()
        if existing:
            return jsonify({"error": "username_exists"}), 409
        patient.portal_username = username
    if password is not None:
        patient.portal_password_hash = generate_password_hash(password)

    for field, value in cleaned.items():
        setattr(patient, field, value)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "username_exists"}), 409

    return jsonify(_patient_profile_json(patient)), 200


@patient_portal_blueprint.delete("/patient/profile")
@patient_required
def delete_patient_profile():
    patient = g.current_patient
    patient.portal_username = None
    patient.portal_password_hash = None
    patient.portal_active = False
    patient.gender = None
    patient.mobile = None
    patient.blood_group = None
    patient.address = None
    patient.existing_conditions = None
    patient.allergies = None
    patient.previous_surgeries = None
    patient.current_medications = None
    patient.emergency_contact_name = None
    patient.emergency_contact_mobile = None
    db.session.commit()
    return jsonify({"deleted": True}), 200


@patient_portal_blueprint.get("/patient/refills")
@patient_required
def patient_refills():
    schedules = (
        RefillSchedule.query.join(Prescription)
        .filter(Prescription.patient_id == g.current_patient.id)
        .order_by(RefillSchedule.scheduled_for.asc())
        .all()
    )
    return jsonify(
        {
            "refills": [
                {
                    "refill_id": schedule.id,
                    "prescription_id": schedule.prescription_id,
                    "cycle_number": schedule.cycle_number,
                    "scheduled_for": schedule.scheduled_for.isoformat(),
                    "predicted_runout_date": schedule.predicted_runout_date.isoformat(),
                    "status": schedule.status,
                    "tracking_number": schedule.tracking_number,
                }
                for schedule in schedules
            ]
        }
    ), 200


@patient_portal_blueprint.get("/patient/consent")
@patient_required
def get_patient_consent():
    consent = (
        PatientConsent.query.filter_by(
            patient_id=g.current_patient.id,
            purpose="previous_history",
        )
        .order_by(PatientConsent.created_at.desc(), PatientConsent.id.desc())
        .first()
    )
    if consent is None:
        return jsonify({"status": "not_recorded", "granted": False}), 200
    return jsonify(
        {
            "consent_id": consent.id,
            "status": consent.status,
            "method": consent.method,
            "granted": consent.status == "granted",
            "recorded_at": consent.created_at.isoformat(),
        }
    ), 200


@patient_portal_blueprint.put("/patient/consent")
@patient_required
def set_patient_consent():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - {"status", "method"}:
        return jsonify({"error": "invalid_request"}), 400
    status = payload.get("status")
    method = payload.get("method")
    if status == "granted" and method not in ("written", "verbal", "patient_request"):
        return jsonify({"error": "invalid_consent_method"}), 400
    if status == "revoked" and method != "patient_request":
        return jsonify({"error": "invalid_consent_method"}), 400
    if status not in ("granted", "revoked"):
        return jsonify({"error": "invalid_consent_status"}), 400

    consent = PatientConsent(
        patient_id=g.current_patient.id,
        status=status,
        method=method,
        recorded_by=None,
    )
    db.session.add(consent)
    db.session.commit()
    return jsonify(
        {
            "consent_id": consent.id,
            "status": consent.status,
            "method": consent.method,
            "granted": consent.status == "granted",
        }
    ), 201

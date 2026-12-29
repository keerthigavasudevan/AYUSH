import hashlib
import secrets
from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request

from app.extensions import db
from app.models import (
    LabReport,
    LabResult,
    PatientConsent,
    PatientDeliveryAddress,
    PatientGuardian,
    Prescription,
    RefillSchedule,
)
from app.security import patient_required

patient_portal_blueprint = Blueprint("patient_portal", __name__)


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@patient_portal_blueprint.get("/patient/profile")
@patient_required
def patient_profile():
    patient = g.current_patient
    return jsonify(
        {
            "patient_id": patient.id,
            "full_name": patient.full_name,
            "date_of_birth": patient.date_of_birth.isoformat(),
            "gender": patient.gender,
            "mobile": patient.mobile,
            "blood_group": patient.blood_group,
            "address": patient.address,
            "existing_conditions": patient.existing_conditions,
            "allergies": patient.allergies,
            "previous_surgeries": patient.previous_surgeries,
            "current_medications": patient.current_medications,
            "emergency_contact_name": patient.emergency_contact_name,
            "emergency_contact_mobile": patient.emergency_contact_mobile,
        }
    ), 200


@patient_portal_blueprint.post("/patient/qr-token")
@patient_required
def patient_qr_token():
    patient = g.current_patient
    qr_token = secrets.token_urlsafe(32)
    patient.qr_token_hash = _token_digest(qr_token)
    db.session.commit()
    return jsonify({"qr_token": qr_token}), 200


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

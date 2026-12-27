import math
import secrets
from datetime import date, datetime, timedelta, timezone

from flask import Blueprint, g, jsonify, request
from sqlalchemy import func
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models import (
    AdherenceRecord,
    PatientDeliveryAddress,
    PatientGuardian,
    Patient,
    PharmacyInventory,
    Prescription,
    PrescriptionRevision,
    RefillNotification,
    RefillSchedule,
    RefillShipment,
    RefillTrackingEvent,
)
from app.security import guardian_required, roles_required
from app.services.refills import recalculate_prescription

refills_blueprint = Blueprint("refills", __name__)
STAFF_ROLES = ("admin", "doctor", "receptionist", "pharmacy")
CLINICAL_ROLES = ("admin", "doctor")
NOTIFICATION_ROLES = ("admin", "doctor", "receptionist", "pharmacy")


def _positive_number(value, field):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        return None, {"error": "invalid_" + field}
    return float(value), None


def _prescription_or_404(prescription_id):
    prescription = db.session.get(Prescription, prescription_id)
    if prescription is None:
        return None, (jsonify({"error": "prescription_not_found"}), 404)
    return prescription, None


def _schedule_or_404(schedule_id):
    schedule = db.session.get(RefillSchedule, schedule_id)
    if schedule is None:
        return None, (jsonify({"error": "refill_not_found"}), 404)
    return schedule, None


def _serialize_schedule(schedule):
    prescription = db.session.get(Prescription, schedule.prescription_id)
    return {
        "refill_id": schedule.id,
        "prescription_id": schedule.prescription_id,
        "patient_id": prescription.patient_id,
        "medicine_name": prescription.medicine_name,
        "cycle_number": schedule.cycle_number,
        "scheduled_for": schedule.scheduled_for.isoformat(),
        "predicted_runout_date": schedule.predicted_runout_date.isoformat(),
        "estimated_remaining_quantity": schedule.estimated_remaining_quantity,
        "is_estimate": True,
        "status": schedule.status,
        "confirmation_type": schedule.confirmation_type,
        "confirmed_at": schedule.confirmed_at.isoformat()
        if schedule.confirmed_at
        else None,
        "prescription_verified": schedule.prescription_verified_at is not None,
        "tracking_number": schedule.tracking_number,
    }


def _serialize_tracking(events):
    return [
        {
            "status": event.status,
            "note": event.note,
            "recorded_at": event.created_at.isoformat(),
        }
        for event in events
    ]


@refills_blueprint.post("/patients/<string:patient_id>/guardians")
@roles_required(*CLINICAL_ROLES)
def register_patient_guardian(patient_id):
    patient = db.session.get(Patient, patient_id)
    if patient is None:
        return jsonify({"error": "patient_not_found"}), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - {
        "full_name",
        "relationship",
        "portal_username",
        "portal_password",
    }:
        return jsonify({"error": "invalid_request"}), 400
    if "full_name" not in payload or "relationship" not in payload:
        return jsonify({"error": "invalid_request"}), 400
    full_name = payload["full_name"]
    relationship = payload["relationship"]
    if not isinstance(full_name, str) or not full_name.strip() or len(full_name.strip()) > 160:
        return jsonify({"error": "invalid_full_name"}), 400
    if not isinstance(relationship, str) or not relationship.strip() or len(relationship.strip()) > 80:
        return jsonify({"error": "invalid_relationship"}), 400

    portal_username = payload.get("portal_username")
    portal_password = payload.get("portal_password")
    portal_active = False
    if "portal_username" in payload or "portal_password" in payload:
        if (
            not isinstance(portal_username, str)
            or not portal_username.strip()
            or len(portal_username.strip()) > 80
            or not isinstance(portal_password, str)
            or len(portal_password) < 12
        ):
            return jsonify({"error": "invalid_guardian_portal_credentials"}), 400
        portal_username = portal_username.strip().lower()
        if PatientGuardian.query.filter_by(portal_username=portal_username).first():
            return jsonify({"error": "guardian_portal_username_exists"}), 409
        portal_active = True

    guardian = PatientGuardian(
        patient_id=patient.id,
        full_name=full_name.strip(),
        relationship=relationship.strip(),
        portal_username=portal_username,
        portal_password_hash=generate_password_hash(portal_password)
        if portal_active
        else None,
        portal_active=portal_active,
        authorization_verified_by=g.current_staff_user.id,
    )
    db.session.add(guardian)
    db.session.commit()
    return (
        jsonify(
            {
                "guardian_id": guardian.id,
                "patient_id": guardian.patient_id,
                "full_name": guardian.full_name,
                "relationship": guardian.relationship,
                "is_authorized": guardian.is_authorized,
                "portal_active": guardian.portal_active,
            }
        ),
        201,
    )


@refills_blueprint.patch("/guardians/<string:guardian_id>")
@roles_required(*CLINICAL_ROLES)
def update_guardian_authorization(guardian_id):
    guardian = db.session.get(PatientGuardian, guardian_id)
    if guardian is None:
        return jsonify({"error": "guardian_not_found"}), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) != {"is_authorized"}:
        return jsonify({"error": "invalid_request"}), 400
    if type(payload["is_authorized"]) is not bool:
        return jsonify({"error": "invalid_authorization_status"}), 400
    guardian.is_authorized = payload["is_authorized"]
    guardian.authorization_verified_by = g.current_staff_user.id
    if not guardian.is_authorized:
        guardian.portal_active = False
        queued_notifications = RefillNotification.query.filter_by(
            guardian_id=guardian.id, status="queued"
        ).all()
        for notification in queued_notifications:
            notification.guardian_id = None
            notification.recipient_type = "patient"
    db.session.commit()
    return (
        jsonify(
            {
                "guardian_id": guardian.id,
                "patient_id": guardian.patient_id,
                "is_authorized": guardian.is_authorized,
            }
        ),
        200,
    )


@refills_blueprint.post("/patients/<string:patient_id>/prescriptions")
@roles_required("doctor")
def create_prescription(patient_id):
    patient = db.session.get(Patient, patient_id)
    if patient is None:
        return jsonify({"error": "patient_not_found"}), 404

    payload = request.get_json(silent=True)
    required = {
        "medicine_name",
        "dosage_quantity",
        "dosage_unit",
        "frequency_per_day",
        "start_date",
        "duration_days",
        "prescribed_quantity",
        "authorized_refills",
    }
    if not isinstance(payload, dict) or set(payload) != required:
        return jsonify({"error": "invalid_request"}), 400

    medicine_name = payload["medicine_name"]
    dosage_unit = payload["dosage_unit"]
    if (
        not isinstance(medicine_name, str)
        or not medicine_name.strip()
        or len(medicine_name.strip()) > 160
    ):
        return jsonify({"error": "invalid_medicine_name"}), 400
    if (
        not isinstance(dosage_unit, str)
        or not dosage_unit.strip()
        or len(dosage_unit.strip()) > 40
    ):
        return jsonify({"error": "invalid_dosage_unit"}), 400

    dosage_quantity, error = _positive_number(
        payload["dosage_quantity"], "dosage_quantity"
    )
    if error:
        return jsonify(error), 400
    prescribed_quantity, error = _positive_number(
        payload["prescribed_quantity"], "prescribed_quantity"
    )
    if error:
        return jsonify(error), 400
    frequency = payload["frequency_per_day"]
    duration = payload["duration_days"]
    authorized_refills = payload["authorized_refills"]
    if type(frequency) is not int or frequency <= 0:
        return jsonify({"error": "invalid_frequency_per_day"}), 400
    if type(duration) is not int or duration <= 0:
        return jsonify({"error": "invalid_duration_days"}), 400
    if type(authorized_refills) is not int or authorized_refills < 0:
        return jsonify({"error": "invalid_authorized_refills"}), 400
    if not isinstance(payload["start_date"], str):
        return jsonify({"error": "invalid_start_date"}), 400
    try:
        start_date = date.fromisoformat(payload["start_date"])
    except ValueError:
        return jsonify({"error": "invalid_start_date"}), 400
    if start_date.isoformat() != payload["start_date"]:
        return jsonify({"error": "invalid_start_date"}), 400

    prescription = Prescription(
        patient_id=patient.id,
        medicine_name=medicine_name.strip(),
        dosage_quantity=dosage_quantity,
        dosage_unit=dosage_unit.strip(),
        frequency_per_day=frequency,
        start_date=start_date,
        duration_days=duration,
        prescribed_quantity=prescribed_quantity,
        authorized_refills=authorized_refills,
        current_supply_quantity=prescribed_quantity,
        supply_started_at=start_date,
        approved_by=g.current_staff_user.id,
    )
    db.session.add(prescription)
    db.session.flush()
    estimate = recalculate_prescription(prescription)
    db.session.commit()
    return (
        jsonify(
            {
                "prescription_id": prescription.id,
                "patient_id": prescription.patient_id,
                "medicine_name": prescription.medicine_name,
                "approved_by": prescription.approved_by,
                "created_at": prescription.created_at.isoformat(),
                "prediction": _serialize_prediction(estimate),
            }
        ),
        201,
    )


def _serialize_prediction(estimate):
    schedule = estimate.get("schedule")
    return {
        "estimated_remaining_quantity": estimate["estimated_remaining_quantity"],
        "estimated_days_of_supply": estimate["estimated_days_of_supply"],
        "estimated_daily_consumption": estimate["estimated_daily_consumption"],
        "predicted_runout_date": estimate["predicted_runout_date"].isoformat(),
        "is_estimate": estimate["is_estimate"],
        "adherence_records_used": estimate["adherence_records_used"],
        "unreported_days_estimated": estimate["unreported_days_estimated"],
        "refill_id": schedule.id if schedule else None,
        "scheduled_for": estimate["scheduled_for"].isoformat()
        if estimate.get("scheduled_for")
        else None,
    }


@refills_blueprint.get("/patients/<string:patient_id>/prescriptions")
@roles_required("admin", "doctor", "receptionist")
def list_prescriptions(patient_id):
    if db.session.get(Patient, patient_id) is None:
        return jsonify({"error": "patient_not_found"}), 404
    prescriptions = (
        Prescription.query.filter_by(patient_id=patient_id)
        .order_by(Prescription.created_at.desc())
        .all()
    )
    result = []
    for prescription in prescriptions:
        estimate = recalculate_prescription(prescription)
        result.append(
            {
                "prescription_id": prescription.id,
                "medicine_name": prescription.medicine_name,
                "dosage_quantity": prescription.dosage_quantity,
                "dosage_unit": prescription.dosage_unit,
                "frequency_per_day": prescription.frequency_per_day,
                "start_date": prescription.start_date.isoformat(),
                "duration_days": prescription.duration_days,
                "prescribed_quantity": prescription.prescribed_quantity,
                "authorized_refills": prescription.authorized_refills,
                "refills_used": prescription.refills_used,
                "status": prescription.status,
                "prediction": _serialize_prediction(estimate),
            }
        )
    db.session.commit()
    return jsonify({"prescriptions": result}), 200


@refills_blueprint.get("/prescriptions/<string:prescription_id>")
@roles_required("admin", "doctor", "receptionist")
def get_prescription(prescription_id):
    prescription, error_response = _prescription_or_404(prescription_id)
    if error_response:
        return error_response
    revisions = (
        PrescriptionRevision.query.filter_by(prescription_id=prescription.id)
        .order_by(PrescriptionRevision.created_at.asc(), PrescriptionRevision.id.asc())
        .all()
    )
    return (
        jsonify(
            {
                "prescription_id": prescription.id,
                "patient_id": prescription.patient_id,
                "medicine_name": prescription.medicine_name,
                "dosage_quantity": prescription.dosage_quantity,
                "dosage_unit": prescription.dosage_unit,
                "frequency_per_day": prescription.frequency_per_day,
                "start_date": prescription.start_date.isoformat(),
                "duration_days": prescription.duration_days,
                "prescribed_quantity": prescription.prescribed_quantity,
                "current_supply_quantity": prescription.current_supply_quantity,
                "supply_started_at": prescription.supply_started_at.isoformat(),
                "authorized_refills": prescription.authorized_refills,
                "refills_used": prescription.refills_used,
                "status": prescription.status,
                "approved_by": prescription.approved_by,
                "created_at": prescription.created_at.isoformat(),
                "revision_history": [
                    {
                        "changed_by": revision.changed_by,
                        "previous_values": revision.previous_values,
                        "new_values": revision.new_values,
                        "changed_at": revision.created_at.isoformat(),
                    }
                    for revision in revisions
                ],
            }
        ),
        200,
    )


@refills_blueprint.patch("/prescriptions/<string:prescription_id>")
@roles_required("doctor")
def revise_prescription(prescription_id):
    prescription, error_response = _prescription_or_404(prescription_id)
    if error_response:
        return error_response
    payload = request.get_json(silent=True)
    allowed = {
        "medicine_name",
        "dosage_quantity",
        "dosage_unit",
        "frequency_per_day",
        "start_date",
        "duration_days",
        "prescribed_quantity",
        "authorized_refills",
        "status",
    }
    if not isinstance(payload, dict) or not payload or set(payload) - allowed:
        return jsonify({"error": "invalid_request"}), 400
    in_flight = RefillSchedule.query.filter(
        RefillSchedule.prescription_id == prescription.id,
        RefillSchedule.status.in_(("processing", "shipped")),
    ).first()
    if in_flight:
        return jsonify({"error": "refill_already_in_fulfillment"}), 409

    previous_values = {}
    new_values = {}
    for field, value in payload.items():
        if field in ("medicine_name", "dosage_unit"):
            maximum = 160 if field == "medicine_name" else 40
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
                return jsonify({"error": "invalid_" + field}), 400
            value = value.strip()
        elif field in ("dosage_quantity", "prescribed_quantity"):
            value, error = _positive_number(value, field)
            if error:
                return jsonify(error), 400
        elif field in ("frequency_per_day", "duration_days"):
            if type(value) is not int or value <= 0:
                return jsonify({"error": "invalid_" + field}), 400
        elif field == "authorized_refills":
            if type(value) is not int or value < prescription.refills_used:
                return jsonify({"error": "invalid_authorized_refills"}), 400
        elif field == "start_date":
            if not isinstance(value, str):
                return jsonify({"error": "invalid_start_date"}), 400
            try:
                value = date.fromisoformat(value)
            except ValueError:
                return jsonify({"error": "invalid_start_date"}), 400
            if value.isoformat() != payload[field]:
                return jsonify({"error": "invalid_start_date"}), 400
        elif field == "status" and value not in ("active", "discontinued", "completed"):
            return jsonify({"error": "invalid_status"}), 400

        old_value = getattr(prescription, field)
        previous_values[field] = old_value.isoformat() if isinstance(old_value, date) else old_value
        new_values[field] = value.isoformat() if isinstance(value, date) else value
        setattr(prescription, field, value)

    if "prescribed_quantity" in payload and (
        previous_values["prescribed_quantity"] != prescription.prescribed_quantity
    ):
        previous_values["current_supply_quantity"] = (
            prescription.current_supply_quantity
        )
        previous_values["supply_started_at"] = prescription.supply_started_at.isoformat()
        prescription.current_supply_quantity = prescription.prescribed_quantity
        prescription.supply_started_at = date.today()
        new_values["current_supply_quantity"] = prescription.current_supply_quantity
        new_values["supply_started_at"] = prescription.supply_started_at.isoformat()
    elif "start_date" in payload:
        previous_values["supply_started_at"] = prescription.supply_started_at.isoformat()
        prescription.supply_started_at = prescription.start_date
        new_values["supply_started_at"] = prescription.supply_started_at.isoformat()

    confirmed_schedule = RefillSchedule.query.filter_by(
        prescription_id=prescription.id,
        cycle_number=prescription.refills_used + 1,
        status="confirmed",
    ).first()
    if confirmed_schedule:
        confirmed_schedule.status = "pending"
        confirmed_schedule.confirmed_by_name = None
        confirmed_schedule.confirmation_type = None
        confirmed_schedule.guardian_authorization_checked = False
        confirmed_schedule.confirmed_by_guardian_id = None
        confirmed_schedule.confirmed_at = None
        confirmed_schedule.confirmation_recorded_by = None
        confirmed_schedule.prescription_verified_at = None
        confirmed_schedule.verified_by = None
        confirmed_schedule.pharmacy_user_id = None
        db.session.add(
            RefillTrackingEvent(
                schedule_id=confirmed_schedule.id,
                status="pending",
                note="Prescription revised; confirmation and verification required again.",
                recorded_by=g.current_staff_user.id,
            )
        )

    db.session.add(
        PrescriptionRevision(
            prescription_id=prescription.id,
            changed_by=g.current_staff_user.id,
            previous_values=previous_values,
            new_values=new_values,
        )
    )
    estimate = recalculate_prescription(prescription)
    db.session.commit()
    return jsonify({"prescription_id": prescription.id, "prediction": _serialize_prediction(estimate)}), 200


@refills_blueprint.post("/prescriptions/<string:prescription_id>/adherence")
@roles_required("admin", "doctor", "receptionist")
def record_adherence(prescription_id):
    prescription, error_response = _prescription_or_404(prescription_id)
    if error_response:
        return error_response
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) != {"recorded_date", "quantity_taken"}:
        return jsonify({"error": "invalid_request"}), 400
    recorded_date = payload["recorded_date"]
    if not isinstance(recorded_date, str):
        return jsonify({"error": "invalid_recorded_date"}), 400
    try:
        recorded_date = date.fromisoformat(recorded_date)
    except ValueError:
        return jsonify({"error": "invalid_recorded_date"}), 400
    if (
        recorded_date.isoformat() != payload["recorded_date"]
        or recorded_date > date.today()
        or recorded_date < prescription.supply_started_at
        or recorded_date
        > prescription.supply_started_at
        + timedelta(days=prescription.duration_days - 1)
    ):
        return jsonify({"error": "invalid_recorded_date"}), 400
    quantity_taken = payload["quantity_taken"]
    daily_limit = prescription.dosage_quantity * prescription.frequency_per_day
    if (
        isinstance(quantity_taken, bool)
        or not isinstance(quantity_taken, (int, float))
        or not math.isfinite(quantity_taken)
        or quantity_taken < 0
        or quantity_taken > daily_limit
    ):
        return jsonify({"error": "invalid_quantity_taken"}), 400

    record = AdherenceRecord.query.filter_by(
        prescription_id=prescription.id, recorded_date=recorded_date
    ).first()
    if record is None:
        record = AdherenceRecord(
            prescription_id=prescription.id,
            recorded_date=recorded_date,
            quantity_taken=quantity_taken,
            recorded_by=g.current_staff_user.id,
        )
        db.session.add(record)
    else:
        record.quantity_taken = quantity_taken
        record.recorded_by = g.current_staff_user.id
    estimate = recalculate_prescription(prescription)
    db.session.commit()
    return (
        jsonify(
            {
                "prescription_id": prescription.id,
                "recorded_date": recorded_date.isoformat(),
                "quantity_taken": quantity_taken,
                "prediction": _serialize_prediction(estimate),
            }
        ),
        200,
    )


@refills_blueprint.get("/prescriptions/<string:prescription_id>/adherence")
@roles_required("admin", "doctor", "receptionist")
def list_adherence(prescription_id):
    prescription, error_response = _prescription_or_404(prescription_id)
    if error_response:
        return error_response
    records = (
        AdherenceRecord.query.filter_by(prescription_id=prescription.id)
        .order_by(AdherenceRecord.recorded_date.asc())
        .all()
    )
    return (
        jsonify(
            {
                "prescription_id": prescription.id,
                "records": [
                    {
                        "recorded_date": record.recorded_date.isoformat(),
                        "quantity_taken": record.quantity_taken,
                        "recorded_by": record.recorded_by,
                        "updated_at": record.updated_at.isoformat(),
                    }
                    for record in records
                ],
            }
        ),
        200,
    )


@refills_blueprint.get("/prescriptions/<string:prescription_id>/prediction")
@roles_required("admin", "doctor", "receptionist")
def get_prediction(prescription_id):
    prescription, error_response = _prescription_or_404(prescription_id)
    if error_response:
        return error_response
    estimate = recalculate_prescription(prescription)
    db.session.commit()
    return jsonify(_serialize_prediction(estimate)), 200


@refills_blueprint.get("/patients/<string:patient_id>/refills")
@roles_required("admin", "doctor", "receptionist")
def list_patient_refills(patient_id):
    if db.session.get(Patient, patient_id) is None:
        return jsonify({"error": "patient_not_found"}), 404
    schedules = (
        RefillSchedule.query.join(Prescription)
        .filter(Prescription.patient_id == patient_id)
        .order_by(RefillSchedule.scheduled_for.asc())
        .all()
    )
    return jsonify({"refills": [_serialize_schedule(item) for item in schedules]}), 200


@refills_blueprint.get("/refills/<string:schedule_id>")
@roles_required(*STAFF_ROLES)
def get_refill(schedule_id):
    schedule, error_response = _schedule_or_404(schedule_id)
    if error_response:
        return error_response
    if g.current_staff_user.role == "pharmacy" and (
        schedule.status == "pending"
        or (
            schedule.pharmacy_user_id is not None
            and schedule.pharmacy_user_id != g.current_staff_user.id
        )
    ):
        return jsonify({"error": "refill_not_available_to_pharmacy"}), 403
    events = (
        RefillTrackingEvent.query.filter_by(schedule_id=schedule.id)
        .order_by(RefillTrackingEvent.created_at.asc(), RefillTrackingEvent.id.asc())
        .all()
    )
    result = _serialize_schedule(schedule)
    result["tracking_events"] = _serialize_tracking(events)
    return jsonify(result), 200


@refills_blueprint.post("/refills/<string:schedule_id>/confirmation")
@roles_required("admin", "doctor", "receptionist")
def record_refill_confirmation(schedule_id):
    schedule, error_response = _schedule_or_404(schedule_id)
    if error_response:
        return error_response
    if schedule.status != "pending":
        return jsonify({"error": "refill_not_awaiting_confirmation"}), 409
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - {
        "confirmed_by_name",
        "confirmation_type",
        "guardian_id",
    }:
        return jsonify({"error": "invalid_request"}), 400
    name = payload.get("confirmed_by_name")
    confirmation_type = payload.get("confirmation_type")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 160:
        return jsonify({"error": "invalid_confirmed_by_name"}), 400
    if confirmation_type not in ("patient", "guardian"):
        return jsonify({"error": "invalid_confirmation_type"}), 400
    guardian = None
    if confirmation_type == "guardian":
        guardian_id = payload.get("guardian_id")
        guardian = db.session.get(PatientGuardian, guardian_id) if isinstance(guardian_id, str) else None
        prescription = db.session.get(Prescription, schedule.prescription_id)
        if (
            guardian is None
            or not guardian.is_authorized
            or guardian.patient_id != prescription.patient_id
            or guardian.full_name.casefold() != name.strip().casefold()
        ):
            return jsonify({"error": "authorized_guardian_required"}), 403
    elif "guardian_id" in payload:
        return jsonify({"error": "guardian_id_not_allowed"}), 400

    schedule.confirmed_by_name = name.strip()
    schedule.confirmation_type = confirmation_type
    schedule.guardian_authorization_checked = guardian is not None
    schedule.confirmed_by_guardian_id = guardian.id if guardian else None
    schedule.confirmed_at = datetime.now(timezone.utc)
    schedule.confirmation_recorded_by = g.current_staff_user.id
    schedule.status = "confirmed"
    db.session.add(
        RefillTrackingEvent(
            schedule_id=schedule.id,
            status="confirmed",
            note="Patient/guardian authorization recorded by staff.",
            recorded_by=g.current_staff_user.id,
        )
    )
    db.session.commit()
    return jsonify(_serialize_schedule(schedule)), 200


@refills_blueprint.put("/refills/<string:schedule_id>/notification-recipient")
@roles_required("admin", "doctor", "receptionist")
def set_refill_notification_recipient(schedule_id):
    schedule, error_response = _schedule_or_404(schedule_id)
    if error_response:
        return error_response
    if schedule.status != "pending":
        return jsonify({"error": "refill_notification_locked"}), 409
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - {"recipient_type", "guardian_id"}:
        return jsonify({"error": "invalid_request"}), 400
    recipient_type = payload.get("recipient_type")
    if recipient_type not in ("patient", "guardian"):
        return jsonify({"error": "invalid_recipient_type"}), 400
    notification = RefillNotification.query.filter_by(schedule_id=schedule.id).first()
    if notification is None or notification.status != "queued":
        return jsonify({"error": "notification_not_queued"}), 409
    guardian = None
    if recipient_type == "guardian":
        guardian_id = payload.get("guardian_id")
        guardian = db.session.get(PatientGuardian, guardian_id) if isinstance(guardian_id, str) else None
        prescription = db.session.get(Prescription, schedule.prescription_id)
        if guardian is None or not guardian.is_authorized or guardian.patient_id != prescription.patient_id:
            return jsonify({"error": "authorized_guardian_required"}), 403
    elif "guardian_id" in payload:
        return jsonify({"error": "guardian_id_not_allowed"}), 400

    notification.recipient_type = recipient_type
    notification.guardian_id = guardian.id if guardian else None
    db.session.commit()
    return (
        jsonify(
            {
                "notification_id": notification.id,
                "recipient_type": notification.recipient_type,
                "guardian_id": notification.guardian_id,
            }
        ),
        200,
    )


@refills_blueprint.get("/guardian/refills")
@guardian_required
def list_guardian_refills():
    guardian = g.current_guardian
    schedules = (
        RefillSchedule.query.join(Prescription)
        .filter(Prescription.patient_id == guardian.patient_id)
        .order_by(RefillSchedule.scheduled_for.asc())
        .all()
    )
    return jsonify(
        {
            "patient_id": guardian.patient_id,
            "refills": [_serialize_schedule(item) for item in schedules],
        }
    ), 200


@refills_blueprint.post("/guardian/refills/<string:schedule_id>/confirmation")
@guardian_required
def guardian_confirm_refill(schedule_id):
    schedule, error_response = _schedule_or_404(schedule_id)
    if error_response:
        return error_response
    prescription = db.session.get(Prescription, schedule.prescription_id)
    if prescription.patient_id != g.current_guardian.patient_id:
        return jsonify({"error": "refill_not_found"}), 404
    if schedule.status != "pending":
        return jsonify({"error": "refill_not_awaiting_confirmation"}), 409

    schedule.confirmed_by_name = g.current_guardian.full_name
    schedule.confirmation_type = "guardian"
    schedule.guardian_authorization_checked = True
    schedule.confirmed_by_guardian_id = g.current_guardian.id
    schedule.confirmed_at = datetime.now(timezone.utc)
    schedule.confirmation_recorded_by = None
    schedule.status = "confirmed"
    db.session.add(
        RefillTrackingEvent(
            schedule_id=schedule.id,
            status="confirmed",
            note="Guardian confirmed refill through guardian portal.",
            recorded_by=g.current_guardian.authorization_verified_by,
        )
    )
    db.session.commit()
    return jsonify(_serialize_schedule(schedule)), 200


@refills_blueprint.get("/guardian/delivery-address")
@guardian_required
def get_guardian_delivery_address():
    address = (
        PatientDeliveryAddress.query.filter_by(
            patient_id=g.current_guardian.patient_id,
            is_active=True,
        )
        .order_by(PatientDeliveryAddress.updated_at.desc())
        .first()
    )
    if address is None:
        return jsonify({"error": "delivery_address_not_found"}), 404
    return jsonify(
        {
            "address_id": address.id,
            "recipient_name": address.recipient_name,
            "line1": address.line1,
            "line2": address.line2,
            "city": address.city,
            "state": address.state,
            "postal_code": address.postal_code,
            "country": address.country,
            "is_active": address.is_active,
        }
    ), 200


@refills_blueprint.put("/guardian/delivery-address")
@guardian_required
def update_guardian_delivery_address():
    payload = request.get_json(silent=True)
    required = {
        "recipient_name",
        "line1",
        "city",
        "state",
        "postal_code",
        "country",
    }
    if not isinstance(payload, dict) or set(payload) - required - {"line2"}:
        return jsonify({"error": "invalid_request"}), 400
    if not required.issubset(payload):
        return jsonify({"error": "invalid_request"}), 400

    text_fields = {
        "recipient_name": 160,
        "line1": 200,
        "line2": 200,
        "city": 100,
        "state": 100,
        "postal_code": 20,
        "country": 100,
    }
    values = {}
    for field, maximum in text_fields.items():
        value = payload.get(field)
        if field in ("line2",) and value is None:
            values[field] = None
            continue
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
            return jsonify({"error": "invalid_" + field}), 400
        values[field] = value.strip()

    address = (
        PatientDeliveryAddress.query.filter_by(
            patient_id=g.current_guardian.patient_id,
            is_active=True,
        )
        .first()
    )
    if address is None:
        address = PatientDeliveryAddress(
            patient_id=g.current_guardian.patient_id,
            **values,
        )
        db.session.add(address)
    else:
        for field, value in values.items():
            setattr(address, field, value)
    db.session.commit()
    return jsonify(
        {
            "address_id": address.id,
            "recipient_name": address.recipient_name,
            "line1": address.line1,
            "line2": address.line2,
            "city": address.city,
            "state": address.state,
            "postal_code": address.postal_code,
            "country": address.country,
            "is_active": address.is_active,
        }
    ), 200


@refills_blueprint.post("/refills/<string:schedule_id>/shipment")
@roles_required("pharmacy")
def create_simulated_shipment(schedule_id):
    schedule, error_response = _schedule_or_404(schedule_id)
    if error_response:
        return error_response
    if schedule.status not in ("processing", "shipped"):
        return jsonify({"error": "refill_not_ready_for_shipment"}), 409
    prescription = db.session.get(Prescription, schedule.prescription_id)
    address = (
        PatientDeliveryAddress.query.filter_by(
            patient_id=prescription.patient_id,
            is_active=True,
        )
        .order_by(PatientDeliveryAddress.updated_at.desc())
        .first()
    )
    if address is None:
        return jsonify({"error": "delivery_address_required"}), 409

    shipment = RefillShipment.query.filter_by(schedule_id=schedule.id).first()
    if shipment is None:
        shipment = RefillShipment(
            schedule_id=schedule.id,
            address_id=address.id,
            tracking_number="SIM-" + secrets.token_hex(6).upper(),
            carrier="simulated",
            created_by=g.current_staff_user.id,
        )
        db.session.add(shipment)
        db.session.flush()
    return jsonify(
        {
            "shipment_id": shipment.id,
            "refill_id": schedule.id,
            "carrier": shipment.carrier,
            "tracking_number": shipment.tracking_number,
            "status": shipment.status,
        }
    ), 201


@refills_blueprint.patch("/shipments/<int:shipment_id>")
@roles_required("pharmacy")
def update_simulated_shipment(shipment_id):
    shipment = db.session.get(RefillShipment, shipment_id)
    if shipment is None:
        return jsonify({"error": "shipment_not_found"}), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) != {"status"}:
        return jsonify({"error": "invalid_request"}), 400
    next_status = payload["status"]
    if next_status not in ("in_transit", "delivered", "cancelled"):
        return jsonify({"error": "invalid_shipment_status"}), 400

    schedule = db.session.get(RefillSchedule, shipment.schedule_id)
    if schedule.pharmacy_user_id != g.current_staff_user.id:
        return jsonify({"error": "refill_owned_by_another_pharmacy"}), 403
    shipment.status = next_status
    if next_status == "in_transit":
        schedule.status = "shipped"
        schedule.tracking_number = shipment.tracking_number
    elif next_status == "delivered":
        schedule.status = "delivered"
        schedule.tracking_number = shipment.tracking_number
        prescription = db.session.get(Prescription, schedule.prescription_id)
        recalculate_prescription(prescription)
    else:
        schedule.status = "processing"
    db.session.add(
        RefillTrackingEvent(
            schedule_id=schedule.id,
            status="shipment_" + next_status,
            note="Simulated carrier status update.",
            recorded_by=g.current_staff_user.id,
        )
    )
    db.session.commit()
    return jsonify(
        {
            "shipment_id": shipment.id,
            "refill_id": schedule.id,
            "carrier": shipment.carrier,
            "tracking_number": shipment.tracking_number,
            "status": shipment.status,
        }
    ), 200


@refills_blueprint.get("/pharmacy/inventory")
@roles_required(*STAFF_ROLES)
def get_inventory():
    medicine_name = request.args.get("medicine_name")
    query = PharmacyInventory.query
    if g.current_staff_user.role == "pharmacy":
        query = query.filter(
            PharmacyInventory.pharmacy_user_id == g.current_staff_user.id
        )
    if medicine_name:
        query = query.filter(
            func.lower(PharmacyInventory.medicine_name) == medicine_name.strip().lower()
        )
    stock = query.order_by(PharmacyInventory.medicine_name.asc()).all()
    return (
        jsonify(
            {
                "inventory": [
                    {
                        "pharmacy_user_id": item.pharmacy_user_id,
                        "medicine_name": item.medicine_name,
                        "quantity_on_hand": item.quantity_on_hand,
                        "updated_at": item.updated_at.isoformat(),
                    }
                    for item in stock
                ]
            }
        ),
        200,
    )


@refills_blueprint.put("/pharmacy/inventory")
@roles_required("pharmacy")
def update_inventory():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) != {
        "medicine_name",
        "quantity_on_hand",
    }:
        return jsonify({"error": "invalid_request"}), 400
    medicine_name = payload["medicine_name"]
    quantity = payload["quantity_on_hand"]
    if not isinstance(medicine_name, str) or not medicine_name.strip() or len(medicine_name.strip()) > 160:
        return jsonify({"error": "invalid_medicine_name"}), 400
    if (
        isinstance(quantity, bool)
        or not isinstance(quantity, (int, float))
        or not math.isfinite(quantity)
        or quantity < 0
    ):
        return jsonify({"error": "invalid_quantity_on_hand"}), 400
    normalized_name = medicine_name.strip()
    stock = PharmacyInventory.query.filter(
        PharmacyInventory.pharmacy_user_id == g.current_staff_user.id,
        func.lower(PharmacyInventory.medicine_name) == normalized_name.lower(),
    ).first()
    if stock is None:
        stock = PharmacyInventory(
            pharmacy_user_id=g.current_staff_user.id,
            medicine_name=normalized_name,
            quantity_on_hand=float(quantity),
        )
        db.session.add(stock)
    else:
        stock.quantity_on_hand = float(quantity)

    prescriptions = Prescription.query.filter(
        Prescription.status == "active",
        func.lower(Prescription.medicine_name) == normalized_name.lower(),
    ).all()
    for prescription in prescriptions:
        recalculate_prescription(prescription)
    db.session.commit()
    return (
        jsonify(
            {
                "medicine_name": stock.medicine_name,
                "quantity_on_hand": stock.quantity_on_hand,
                "updated_at": stock.updated_at.isoformat(),
            }
        ),
        200,
    )


@refills_blueprint.post("/refills/<string:schedule_id>/verify-prescription")
@roles_required("pharmacy")
def verify_refill_prescription(schedule_id):
    schedule, error_response = _schedule_or_404(schedule_id)
    if error_response:
        return error_response
    prescription = db.session.get(Prescription, schedule.prescription_id)
    if schedule.status != "confirmed":
        return jsonify({"error": "patient_confirmation_required"}), 409
    if (
        prescription is None
        or prescription.status != "active"
        or prescription.refills_used >= prescription.authorized_refills
        or date.today()
        > prescription.supply_started_at
        + timedelta(days=prescription.duration_days - 1)
    ):
        return jsonify({"error": "valid_refill_authorization_required"}), 409
    schedule.prescription_verified_at = datetime.now(timezone.utc)
    schedule.verified_by = g.current_staff_user.id
    schedule.pharmacy_user_id = g.current_staff_user.id
    db.session.add(
        RefillTrackingEvent(
            schedule_id=schedule.id,
            status="prescription_verified",
            note="Prescription and refill authorization verified by pharmacy.",
            recorded_by=g.current_staff_user.id,
        )
    )
    db.session.commit()
    return jsonify({"refill_id": schedule.id, "prescription_verified": True}), 200


@refills_blueprint.post("/refills/<string:schedule_id>/process")
@roles_required("pharmacy")
def process_refill(schedule_id):
    schedule = RefillSchedule.query.filter_by(id=schedule_id).with_for_update().first()
    if schedule is None:
        return jsonify({"error": "refill_not_found"}), 404
    prescription = db.session.get(Prescription, schedule.prescription_id)
    if schedule.status != "confirmed" or schedule.prescription_verified_at is None:
        return jsonify({"error": "confirmation_and_verification_required"}), 409
    if (
        prescription.status != "active"
        or prescription.refills_used >= prescription.authorized_refills
        or date.today()
        > prescription.supply_started_at
        + timedelta(days=prescription.duration_days - 1)
    ):
        return jsonify({"error": "valid_refill_authorization_required"}), 409
    if schedule.pharmacy_user_id != g.current_staff_user.id:
        return jsonify({"error": "refill_verified_by_another_pharmacy"}), 403
    stock = PharmacyInventory.query.filter(
        PharmacyInventory.pharmacy_user_id == g.current_staff_user.id,
        func.lower(PharmacyInventory.medicine_name) == prescription.medicine_name.lower(),
    ).with_for_update().first()
    if stock is None or stock.quantity_on_hand < prescription.prescribed_quantity:
        return jsonify({"error": "insufficient_pharmacy_stock"}), 409

    stock.quantity_on_hand -= prescription.prescribed_quantity
    prescription.current_supply_quantity = prescription.prescribed_quantity
    prescription.supply_started_at = date.today()
    prescription.refills_used += 1
    schedule.status = "processing"
    db.session.add(
        RefillTrackingEvent(
            schedule_id=schedule.id,
            status="processing",
            note="Pharmacy accepted refill for fulfillment.",
            recorded_by=g.current_staff_user.id,
        )
    )
    db.session.commit()
    return jsonify(_serialize_schedule(schedule)), 200


@refills_blueprint.patch("/refills/<string:schedule_id>/delivery")
@roles_required("pharmacy")
def update_delivery_status(schedule_id):
    schedule, error_response = _schedule_or_404(schedule_id)
    if error_response:
        return error_response
    if schedule.pharmacy_user_id != g.current_staff_user.id:
        return jsonify({"error": "refill_owned_by_another_pharmacy"}), 403
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) - {"status", "tracking_number"}:
        return jsonify({"error": "invalid_request"}), 400
    next_status = payload.get("status")
    transitions = {"processing": "shipped", "shipped": "delivered"}
    if transitions.get(schedule.status) != next_status:
        return jsonify({"error": "invalid_delivery_status_transition"}), 409
    tracking_number = payload.get("tracking_number", schedule.tracking_number)
    if next_status == "shipped" and (
        not isinstance(tracking_number, str)
        or not tracking_number.strip()
        or len(tracking_number.strip()) > 120
    ):
        return jsonify({"error": "tracking_number_required"}), 400

    schedule.status = next_status
    schedule.tracking_number = tracking_number.strip() if tracking_number else None
    db.session.add(
        RefillTrackingEvent(
            schedule_id=schedule.id,
            status=next_status,
            note=None,
            recorded_by=g.current_staff_user.id,
        )
    )
    if next_status == "delivered":
        prescription = db.session.get(Prescription, schedule.prescription_id)
        recalculate_prescription(prescription)
    db.session.commit()
    return jsonify(_serialize_schedule(schedule)), 200


@refills_blueprint.get("/refill-notifications")
@roles_required(*NOTIFICATION_ROLES)
def list_refill_notifications():
    notifications = (
        RefillNotification.query.filter_by(status="queued")
        .filter(RefillNotification.deliver_after <= date.today())
        .order_by(RefillNotification.deliver_after.asc(), RefillNotification.id.asc())
        .all()
    )
    return (
        jsonify(
            {
                "notifications": [
                    {
                        "notification_id": item.id,
                        "refill_id": item.schedule_id,
                        "patient_id": item.patient_id,
                        "recipient_type": item.recipient_type,
                        "deliver_after": item.deliver_after.isoformat(),
                    }
                    for item in notifications
                ]
            }
        ),
        200,
    )


@refills_blueprint.post("/refill-notifications/<int:notification_id>/sent")
@roles_required(*NOTIFICATION_ROLES)
def mark_refill_notification_sent(notification_id):
    notification = db.session.get(RefillNotification, notification_id)
    if notification is None:
        return jsonify({"error": "notification_not_found"}), 404
    if notification.status != "queued" or notification.deliver_after > date.today():
        return jsonify({"error": "notification_not_ready"}), 409
    notification.status = "sent"
    db.session.commit()
    return jsonify({"notification_id": notification.id, "status": notification.status}), 200

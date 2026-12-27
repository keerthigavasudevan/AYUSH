from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request

from app.extensions import db
from app.models import (
    HistoryIntake,
    HistorySummary,
    Patient,
    PatientConsent,
    PatientResponse,
    PatientSymptom,
    WarningSign,
)
from app.security import roles_required
from app.services.warnings import evaluate_warning_signs

history_blueprint = Blueprint("history", __name__)
STAFF_ROLES = ("admin", "doctor", "receptionist")
CLINICAL_ROLES = ("doctor",)
RESPONSE_CATEGORIES = {
    "chief_complaint",
    "current_symptom",
    "present_illness",
    "past_medical_history",
    "surgery",
    "medication",
    "allergy",
    "family_history",
    "hospital_visit",
    "lab_report",
}
RESPONSE_CATEGORY_ORDER = (
    "chief_complaint",
    "current_symptom",
    "present_illness",
    "past_medical_history",
    "surgery",
    "medication",
    "allergy",
    "family_history",
    "hospital_visit",
    "lab_report",
)
INPUT_MODES = {"voice", "text", "touch"}
SYMPTOM_FIELDS = {"term", "duration", "onset", "location", "severity"}


def _validate_optional_text(value, field_name):
    if value is None:
        return None, None
    if not isinstance(value, str) or len(value) > 200:
        return None, {"error": "invalid_" + field_name}
    return value.strip() or None, None


def _validate_symptom(payload):
    symptom = payload.get("structured_symptom")
    if not isinstance(symptom, dict) or set(symptom) - SYMPTOM_FIELDS:
        return None, {"error": "invalid_structured_symptom"}

    term = symptom.get("term")
    if not isinstance(term, str) or not term.strip() or len(term.strip()) > 160:
        return None, {"error": "invalid_symptom_term"}

    values = {"patient_term": term.strip()}
    for field in ("duration", "onset", "location"):
        value, error = _validate_optional_text(symptom.get(field), field)
        if error:
            return None, error
        values[field] = value

    severity = symptom.get("severity")
    if severity is not None and (
        type(severity) is not int or not 0 <= severity <= 10
    ):
        return None, {"error": "invalid_severity"}
    values["severity"] = severity
    return values, None


def _latest_history_consent(patient_id):
    return (
        PatientConsent.query.filter_by(
            patient_id=patient_id, purpose="previous_history"
        )
        .order_by(PatientConsent.id.desc())
        .first()
    )


def _serialize_intake(intake):
    responses = (
        PatientResponse.query.filter_by(intake_id=intake.id)
        .order_by(PatientResponse.created_at.asc(), PatientResponse.id.asc())
        .all()
    )
    symptoms_by_response = {}
    response_ids = [response.id for response in responses]
    if response_ids:
        symptoms = PatientSymptom.query.filter(
            PatientSymptom.response_id.in_(response_ids)
        ).all()
        symptoms_by_response = {symptom.response_id: symptom for symptom in symptoms}

    response_items = []
    for response in responses:
        item = {
            "response_id": response.id,
            "category": response.category,
            "input_mode": response.input_mode,
            "original_response": response.original_response,
            "source": response.source,
            "verification_status": response.verification_status,
            "recorded_at": response.created_at.isoformat(),
        }
        symptom = symptoms_by_response.get(response.id)
        if symptom is not None:
            item["structured_symptom"] = {
                "term": symptom.patient_term,
                "duration": symptom.duration,
                "onset": symptom.onset,
                "location": symptom.location,
                "severity": symptom.severity,
                "verification_status": symptom.verification_status,
            }
        response_items.append(item)

    return {
        "intake_id": intake.id,
        "patient_id": intake.patient_id,
        "status": intake.status,
        "created_at": intake.created_at.isoformat(),
        "submitted_at": intake.submitted_at.isoformat()
        if intake.submitted_at
        else None,
        "responses": response_items,
    }


def _intake_access_allowed(intake):
    if intake.status != "submitted":
        return False, (jsonify({"error": "history_intake_not_submitted"}), 409)
    if not intake.is_current:
        consent = _latest_history_consent(intake.patient_id)
        if consent is None or consent.status != "granted":
            return False, (jsonify({"error": "history_consent_required"}), 403)
    return True, None


def _humanize_category(category):
    return category.replace("_", " ").title()


def _build_extractive_summary(intake):
    responses = (
        PatientResponse.query.filter_by(intake_id=intake.id)
        .order_by(PatientResponse.created_at.asc(), PatientResponse.id.asc())
        .all()
    )
    grouped = {}
    source_response_ids = []
    for response in responses:
        source_response_ids.append(response.id)
        excerpt = response.original_response.strip()
        if len(excerpt) > 500:
            excerpt = excerpt[:497].rstrip() + "..."
        grouped.setdefault(response.category, []).append(excerpt)

    lines = [
        "Extractive summary of patient-reported history.",
        "This summary contains no diagnosis or clinical interpretation.",
    ]
    for category in RESPONSE_CATEGORY_ORDER:
        excerpts = grouped.get(category)
        if excerpts:
            lines.append(
                "- {}: {}".format(
                    _humanize_category(category),
                    " | ".join(excerpts),
                )
            )
    if len(lines) == 2:
        lines.append("- No responses were recorded.")
    return "\n".join(lines), source_response_ids


def _serialize_summary(summary):
    return {
        "summary_id": summary.id,
        "intake_id": summary.intake_id,
        "summary_text": summary.summary_text,
        "corrected_summary": summary.corrected_summary,
        "display_summary": summary.corrected_summary or summary.summary_text,
        "source_response_ids": summary.source_response_ids,
        "status": summary.status,
        "verified_by": summary.verified_by,
        "verified_at": summary.verified_at.isoformat() if summary.verified_at else None,
        "created_at": summary.created_at.isoformat(),
        "updated_at": summary.updated_at.isoformat(),
    }


@history_blueprint.post("/patients/<string:patient_id>/history-intakes")
@roles_required(*STAFF_ROLES)
def create_history_intake(patient_id):
    patient = db.session.get(Patient, patient_id)
    if patient is None:
        return jsonify({"error": "patient_not_found"}), 404

    current_intakes = HistoryIntake.query.filter_by(
        patient_id=patient.id, is_current=True
    ).all()
    for current_intake in current_intakes:
        current_intake.is_current = False
        if current_intake.status == "collecting":
            current_intake.status = "superseded"

    intake = HistoryIntake(
        patient_id=patient.id,
        started_by=g.current_staff_user.id,
    )
    db.session.add(intake)
    db.session.commit()
    return (
        jsonify(
            {
                "intake_id": intake.id,
                "patient_id": intake.patient_id,
                "status": intake.status,
                "created_at": intake.created_at.isoformat(),
            }
        ),
        201,
    )


@history_blueprint.post("/history-intakes/<string:intake_id>/responses")
@roles_required(*STAFF_ROLES)
def add_patient_response(intake_id):
    intake = db.session.get(HistoryIntake, intake_id)
    if intake is None:
        return jsonify({"error": "history_intake_not_found"}), 404
    if intake.status != "collecting":
        return jsonify({"error": "history_intake_not_open"}), 409

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_request"}), 400

    category = payload.get("category")
    input_mode = payload.get("input_mode")
    original_response = payload.get("original_response")
    allowed_fields = {
        "category",
        "input_mode",
        "original_response",
        "structured_symptom",
    }
    if set(payload) - allowed_fields:
        return jsonify({"error": "invalid_request"}), 400
    if not isinstance(category, str) or category not in RESPONSE_CATEGORIES:
        return jsonify({"error": "invalid_category"}), 400
    if not isinstance(input_mode, str) or input_mode not in INPUT_MODES:
        return jsonify({"error": "invalid_input_mode"}), 400
    if (
        not isinstance(original_response, str)
        or not original_response.strip()
        or len(original_response) > 20000
    ):
        return jsonify({"error": "invalid_original_response"}), 400

    symptom_values = None
    if category == "current_symptom" and "structured_symptom" in payload:
        symptom_values, error = _validate_symptom(payload)
        if error:
            return jsonify(error), 400
    elif "structured_symptom" in payload:
        return jsonify({"error": "structured_symptom_not_allowed"}), 400

    response = PatientResponse(
        intake_id=intake.id,
        category=category,
        input_mode=input_mode,
        original_response=original_response,
        recorded_by=g.current_staff_user.id,
    )
    db.session.add(response)
    db.session.flush()
    if symptom_values is not None:
        db.session.add(PatientSymptom(response_id=response.id, **symptom_values))
    db.session.commit()

    return (
        jsonify(
            {
                "response_id": response.id,
                "intake_id": intake.id,
                "category": response.category,
                "input_mode": response.input_mode,
                "source": response.source,
                "verification_status": response.verification_status,
                "recorded_at": response.created_at.isoformat(),
            }
        ),
        201,
    )


@history_blueprint.post("/history-intakes/<string:intake_id>/submit")
@roles_required(*STAFF_ROLES)
def submit_history_intake(intake_id):
    intake = db.session.get(HistoryIntake, intake_id)
    if intake is None:
        return jsonify({"error": "history_intake_not_found"}), 404
    if intake.status != "collecting":
        return jsonify({"error": "history_intake_not_open"}), 409

    intake.status = "submitted"
    intake.submitted_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"intake_id": intake.id, "status": intake.status}), 200


@history_blueprint.get("/history-intakes/<string:intake_id>")
@roles_required(*CLINICAL_ROLES)
def get_history_intake(intake_id):
    intake = db.session.get(HistoryIntake, intake_id)
    if intake is None:
        return jsonify({"error": "history_intake_not_found"}), 404

    consent = _latest_history_consent(intake.patient_id)
    if intake.status != "submitted":
        return jsonify({"error": "history_intake_not_submitted"}), 409
    if not intake.is_current and (consent is None or consent.status != "granted"):
        return jsonify({"error": "history_consent_required"}), 403

    return jsonify(_serialize_intake(intake)), 200


@history_blueprint.post("/history-intakes/<string:intake_id>/summary")
@roles_required(*CLINICAL_ROLES)
def generate_history_summary(intake_id):
    intake = db.session.get(HistoryIntake, intake_id)
    if intake is None:
        return jsonify({"error": "history_intake_not_found"}), 404

    allowed, error_response = _intake_access_allowed(intake)
    if not allowed:
        return error_response

    summary = HistorySummary.query.filter_by(intake_id=intake.id).first()
    if summary is None:
        summary_text, source_response_ids = _build_extractive_summary(intake)
        summary = HistorySummary(
            intake_id=intake.id,
            summary_text=summary_text,
            source_response_ids=source_response_ids,
        )
        db.session.add(summary)
        db.session.commit()
        return jsonify(_serialize_summary(summary)), 201

    return jsonify(_serialize_summary(summary)), 200


@history_blueprint.get("/history-intakes/<string:intake_id>/summary")
@roles_required(*CLINICAL_ROLES)
def get_history_summary(intake_id):
    intake = db.session.get(HistoryIntake, intake_id)
    if intake is None:
        return jsonify({"error": "history_intake_not_found"}), 404

    allowed, error_response = _intake_access_allowed(intake)
    if not allowed:
        return error_response

    summary = HistorySummary.query.filter_by(intake_id=intake.id).first()
    if summary is None:
        return jsonify({"error": "history_summary_not_found"}), 404
    return jsonify(_serialize_summary(summary)), 200


@history_blueprint.patch("/history-intakes/<string:intake_id>/summary")
@roles_required(*CLINICAL_ROLES)
def update_history_summary(intake_id):
    intake = db.session.get(HistoryIntake, intake_id)
    if intake is None:
        return jsonify({"error": "history_intake_not_found"}), 404

    allowed, error_response = _intake_access_allowed(intake)
    if not allowed:
        return error_response

    summary = HistorySummary.query.filter_by(intake_id=intake.id).first()
    if summary is None:
        return jsonify({"error": "history_summary_not_found"}), 404

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not payload:
        return jsonify({"error": "invalid_request"}), 400
    if set(payload) - {"corrected_summary", "status"}:
        return jsonify({"error": "invalid_request"}), 400

    if "corrected_summary" in payload:
        corrected_summary = payload["corrected_summary"]
        if (
            not isinstance(corrected_summary, str)
            or not corrected_summary.strip()
            or len(corrected_summary) > 10000
        ):
            return jsonify({"error": "invalid_corrected_summary"}), 400
        summary.corrected_summary = corrected_summary.strip()

    if "status" in payload:
        status = payload["status"]
        if status not in ("draft", "verified"):
            return jsonify({"error": "invalid_summary_status"}), 400
        summary.status = status
        if status == "verified":
            summary.verified_by = g.current_staff_user.id
            summary.verified_at = datetime.now(timezone.utc)
        else:
            summary.verified_by = None
            summary.verified_at = None

    db.session.commit()
    return jsonify(_serialize_summary(summary)), 200


@history_blueprint.post("/history-intakes/<string:intake_id>/warning-signs/evaluate")
@roles_required("doctor")
def evaluate_history_warning_signs(intake_id):
    intake = db.session.get(HistoryIntake, intake_id)
    if intake is None:
        return jsonify({"error": "history_intake_not_found"}), 404
    allowed, error_response = _intake_access_allowed(intake)
    if not allowed:
        return error_response

    responses = (
        PatientResponse.query.filter_by(intake_id=intake.id)
        .order_by(PatientResponse.created_at.asc(), PatientResponse.id.asc())
        .all()
    )
    findings = evaluate_warning_signs(responses)
    created = []
    for finding in findings:
        warning = WarningSign(
            patient_id=intake.patient_id,
            intake_id=intake.id,
            rule_code=finding["rule_code"],
            severity=finding["severity"],
            message=finding["message"],
            evidence=finding["evidence"],
        )
        db.session.add(warning)
        created.append(finding)
    db.session.commit()
    return jsonify(
        {
            "intake_id": intake.id,
            "warning_signs": created,
            "count": len(created),
            "disclaimer": "Rule results are prompts for clinician review, not diagnoses.",
        }
    ), 201


@history_blueprint.get("/patients/<string:patient_id>/warning-signs")
@roles_required("admin", "doctor")
def list_patient_warning_signs(patient_id):
    patient = db.session.get(Patient, patient_id)
    if patient is None:
        return jsonify({"error": "patient_not_found"}), 404
    warnings = (
        WarningSign.query.filter_by(patient_id=patient.id)
        .order_by(WarningSign.created_at.desc(), WarningSign.id.desc())
        .all()
    )
    return jsonify(
        {
            "patient_id": patient.id,
            "warning_signs": [
                {
                    "warning_id": warning.id,
                    "intake_id": warning.intake_id,
                    "rule_code": warning.rule_code,
                    "severity": warning.severity,
                    "message": warning.message,
                    "evidence": warning.evidence,
                    "status": warning.status,
                    "reviewed_by": warning.reviewed_by,
                    "reviewed_at": warning.reviewed_at.isoformat()
                    if warning.reviewed_at
                    else None,
                    "created_at": warning.created_at.isoformat(),
                }
                for warning in warnings
            ],
        }
    ), 200


@history_blueprint.patch("/warning-signs/<int:warning_id>")
@roles_required("doctor")
def update_warning_sign(warning_id):
    warning = db.session.get(WarningSign, warning_id)
    if warning is None:
        return jsonify({"error": "warning_sign_not_found"}), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) != {"status"}:
        return jsonify({"error": "invalid_request"}), 400
    if payload["status"] not in ("open", "reviewed", "resolved"):
        return jsonify({"error": "invalid_warning_status"}), 400
    warning.status = payload["status"]
    if payload["status"] in ("reviewed", "resolved"):
        warning.reviewed_by = g.current_staff_user.id
        warning.reviewed_at = datetime.now(timezone.utc)
    else:
        warning.reviewed_by = None
        warning.reviewed_at = None
    db.session.commit()
    return jsonify(
        {
            "warning_id": warning.id,
            "status": warning.status,
            "reviewed_by": warning.reviewed_by,
            "reviewed_at": warning.reviewed_at.isoformat() if warning.reviewed_at else None,
        }
    ), 200

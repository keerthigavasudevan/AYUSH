from datetime import date, datetime, timezone

from flask import Blueprint, g, jsonify, request

from app.extensions import db
from app.models import (
    LabReport,
    LabResult,
    Patient,
    PatientConsent,
    PreviousMedicalRecord,
    PatientDocument,
)
from app.security import roles_required

records_blueprint = Blueprint("records", __name__)
STAFF_ROLES = ("admin", "doctor", "receptionist")
CLINICAL_ROLES = ("admin", "doctor")
RECORD_TYPES = {
    "consultation",
    "discharge_summary",
    "diagnosis",
    "procedure",
    "surgery",
    "medication",
    "hospital_visit",
    "other",
}
LAB_RESULT_STATUSES = {"unclassified", "low", "normal", "high", "critical"}


def _patient_or_404(patient_id):
    patient = db.session.get(Patient, patient_id)
    if patient is None:
        return None, (jsonify({"error": "patient_not_found"}), 404)
    return patient, None


def _consent_granted(patient_id):
    consent = (
        PatientConsent.query.filter_by(
            patient_id=patient_id,
            purpose="previous_history",
        )
        .order_by(PatientConsent.created_at.desc(), PatientConsent.id.desc())
        .first()
    )
    return consent is not None and consent.status == "granted"


def _optional_text(payload, field, maximum):
    value = payload.get(field)
    if value is None:
        return None, None
    if not isinstance(value, str) or len(value.strip()) > maximum:
        return None, {"error": "invalid_" + field}
    return value.strip() or None, None


@records_blueprint.post("/patients/<string:patient_id>/previous-records")
@roles_required(*STAFF_ROLES)
def create_previous_record(patient_id):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_request"}), 400
    required = {"record_type", "title", "original_text"}
    if set(payload) - required - {"record_date", "source_name"} or not required.issubset(payload):
        return jsonify({"error": "invalid_request"}), 400

    record_type = payload["record_type"]
    title = payload["title"]
    original_text = payload["original_text"]
    if record_type not in RECORD_TYPES:
        return jsonify({"error": "invalid_record_type"}), 400
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
        return jsonify({"error": "invalid_title"}), 400
    if (
        not isinstance(original_text, str)
        or not original_text.strip()
        or len(original_text) > 50000
    ):
        return jsonify({"error": "invalid_original_text"}), 400

    record_date = None
    if "record_date" in payload:
        value = payload["record_date"]
        if not isinstance(value, str):
            return jsonify({"error": "invalid_record_date"}), 400
        try:
            record_date = date.fromisoformat(value)
        except ValueError:
            return jsonify({"error": "invalid_record_date"}), 400
        if record_date.isoformat() != value:
            return jsonify({"error": "invalid_record_date"}), 400

    source_name, error = _optional_text(payload, "source_name", 160)
    if error:
        return jsonify(error), 400

    record = PreviousMedicalRecord(
        patient_id=patient.id,
        record_type=record_type,
        title=title.strip(),
        record_date=record_date,
        source_name=source_name,
        original_text=original_text.strip(),
        recorded_by=g.current_staff_user.id,
    )
    db.session.add(record)
    db.session.commit()
    return jsonify(
        {
            "record_id": record.id,
            "patient_id": record.patient_id,
            "record_type": record.record_type,
            "title": record.title,
            "record_date": record.record_date.isoformat() if record.record_date else None,
            "source_name": record.source_name,
            "verification_status": record.verification_status,
        }
    ), 201


@records_blueprint.get("/patients/<string:patient_id>/previous-records")
@roles_required(*CLINICAL_ROLES)
def list_previous_records(patient_id):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response
    if not _consent_granted(patient.id):
        return jsonify({"error": "previous_history_consent_required"}), 403

    records = (
        PreviousMedicalRecord.query.filter_by(patient_id=patient.id)
        .order_by(PreviousMedicalRecord.record_date.desc(), PreviousMedicalRecord.created_at.desc())
        .all()
    )
    return jsonify(
        {
            "patient_id": patient.id,
            "records": [
                {
                    "record_id": record.id,
                    "record_type": record.record_type,
                    "title": record.title,
                    "record_date": record.record_date.isoformat() if record.record_date else None,
                    "source_name": record.source_name,
                    "original_text": record.original_text,
                    "verification_status": record.verification_status,
                    "verified_by": record.verified_by,
                    "verified_at": record.verified_at.isoformat() if record.verified_at else None,
                }
                for record in records
            ],
        }
    ), 200


@records_blueprint.patch("/previous-records/<string:record_id>/verification")
@roles_required("doctor")
def verify_previous_record(record_id):
    record = db.session.get(PreviousMedicalRecord, record_id)
    if record is None:
        return jsonify({"error": "previous_record_not_found"}), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) != {"verification_status"}:
        return jsonify({"error": "invalid_request"}), 400
    status = payload["verification_status"]
    if status not in ("unverified", "verified"):
        return jsonify({"error": "invalid_verification_status"}), 400

    record.verification_status = status
    if status == "verified":
        record.verified_by = g.current_staff_user.id
        record.verified_at = datetime.now(timezone.utc)
    else:
        record.verified_by = None
        record.verified_at = None
    db.session.commit()
    return jsonify(
        {
            "record_id": record.id,
            "verification_status": record.verification_status,
            "verified_by": record.verified_by,
            "verified_at": record.verified_at.isoformat() if record.verified_at else None,
        }
    ), 200


@records_blueprint.post("/patients/<string:patient_id>/lab-reports")
@roles_required(*STAFF_ROLES)
def create_lab_report(patient_id):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_request"}), 400
    if set(payload) - {"lab_name", "specimen_type", "report_date", "original_text", "results"}:
        return jsonify({"error": "invalid_request"}), 400

    report_date_value = payload.get("report_date")
    if not isinstance(report_date_value, str):
        return jsonify({"error": "invalid_report_date"}), 400
    try:
        report_date = date.fromisoformat(report_date_value)
    except ValueError:
        return jsonify({"error": "invalid_report_date"}), 400
    if report_date.isoformat() != report_date_value:
        return jsonify({"error": "invalid_report_date"}), 400

    lab_name, error = _optional_text(payload, "lab_name", 160)
    if error:
        return jsonify(error), 400
    specimen_type, error = _optional_text(payload, "specimen_type", 80)
    if error:
        return jsonify(error), 400
    original_text, error = _optional_text(payload, "original_text", 50000)
    if error:
        return jsonify(error), 400

    results = payload.get("results")
    if not isinstance(results, list) or not 1 <= len(results) <= 500:
        return jsonify({"error": "invalid_lab_results"}), 400

    parsed_results = []
    for item in results:
        if not isinstance(item, dict) or set(item) - {
            "test_name",
            "value",
            "unit",
            "reference_range",
            "result_status",
        }:
            return jsonify({"error": "invalid_lab_result"}), 400
        test_name = item.get("test_name")
        value = item.get("value")
        if not isinstance(test_name, str) or not test_name.strip() or len(test_name.strip()) > 160:
            return jsonify({"error": "invalid_lab_test_name"}), 400
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 80:
            return jsonify({"error": "invalid_lab_value"}), 400
        unit, error = _optional_text(item, "unit", 40)
        if error:
            return jsonify(error), 400
        reference_range, error = _optional_text(item, "reference_range", 160)
        if error:
            return jsonify(error), 400
        result_status = item.get("result_status", "unclassified")
        if result_status not in LAB_RESULT_STATUSES:
            return jsonify({"error": "invalid_lab_result_status"}), 400
        parsed_results.append(
            {
                "test_name": test_name.strip(),
                "value": value.strip(),
                "unit": unit,
                "reference_range": reference_range,
                "result_status": result_status,
            }
        )

    report = LabReport(
        patient_id=patient.id,
        lab_name=lab_name,
        specimen_type=specimen_type,
        report_date=report_date,
        original_text=original_text,
        recorded_by=g.current_staff_user.id,
    )
    db.session.add(report)
    db.session.flush()
    for parsed_result in parsed_results:
        db.session.add(LabResult(report_id=report.id, **parsed_result))
    db.session.commit()
    return jsonify(
        {
            "report_id": report.id,
            "patient_id": report.patient_id,
            "lab_name": report.lab_name,
            "report_date": report.report_date.isoformat(),
            "verification_status": report.verification_status,
            "result_count": len(parsed_results),
        }
    ), 201


@records_blueprint.get("/patients/<string:patient_id>/lab-reports")
@roles_required(*CLINICAL_ROLES)
def list_lab_reports(patient_id):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response
    if not _consent_granted(patient.id):
        return jsonify({"error": "previous_history_consent_required"}), 403

    reports = (
        LabReport.query.filter_by(patient_id=patient.id)
        .order_by(LabReport.report_date.desc(), LabReport.created_at.desc())
        .all()
    )
    result = []
    for report in reports:
        results = (
            LabResult.query.filter_by(report_id=report.id)
            .order_by(LabResult.created_at.asc(), LabResult.id.asc())
            .all()
        )
        result.append(
            {
                "report_id": report.id,
                "lab_name": report.lab_name,
                "specimen_type": report.specimen_type,
                "report_date": report.report_date.isoformat(),
                "original_text": report.original_text,
                "verification_status": report.verification_status,
                "verified_by": report.verified_by,
                "verified_at": report.verified_at.isoformat() if report.verified_at else None,
                "results": [
                    {
                        "test_name": item.test_name,
                        "value": item.value,
                        "unit": item.unit,
                        "reference_range": item.reference_range,
                        "result_status": item.result_status,
                    }
                    for item in results
                ],
            }
        )
    return jsonify({"patient_id": patient.id, "lab_reports": result}), 200


@records_blueprint.patch("/lab-reports/<string:report_id>/verification")
@roles_required("doctor")
def verify_lab_report(report_id):
    report = db.session.get(LabReport, report_id)
    if report is None:
        return jsonify({"error": "lab_report_not_found"}), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or set(payload) != {"verification_status"}:
        return jsonify({"error": "invalid_request"}), 400
    status = payload["verification_status"]
    if status not in ("unverified", "verified"):
        return jsonify({"error": "invalid_verification_status"}), 400

    report.verification_status = status
    if status == "verified":
        report.verified_by = g.current_staff_user.id
        report.verified_at = datetime.now(timezone.utc)
    else:
        report.verified_by = None
        report.verified_at = None
    db.session.commit()
    return jsonify(
        {
            "report_id": report.id,
            "verification_status": report.verification_status,
            "verified_by": report.verified_by,
            "verified_at": report.verified_at.isoformat() if report.verified_at else None,
        }
    ), 200


@records_blueprint.post("/patients/<string:patient_id>/documents")
@roles_required(*STAFF_ROLES)
def ingest_patient_document(patient_id):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_request"}), 400
    required = {"document_type", "title", "extracted_text", "source_format"}
    if set(payload) != required:
        return jsonify({"error": "invalid_request"}), 400
    document_type = payload["document_type"]
    title = payload["title"]
    extracted_text = payload["extracted_text"]
    source_format = payload["source_format"]
    if document_type not in ("previous_record", "lab_report", "other"):
        return jsonify({"error": "invalid_document_type"}), 400
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
        return jsonify({"error": "invalid_title"}), 400
    if not isinstance(extracted_text, str) or not extracted_text.strip() or len(extracted_text) > 100000:
        return jsonify({"error": "invalid_extracted_text"}), 400
    if not isinstance(source_format, str) or not source_format.strip() or len(source_format.strip()) > 20:
        return jsonify({"error": "invalid_source_format"}), 400

    document = PatientDocument(
        patient_id=patient.id,
        document_type=document_type,
        title=title.strip(),
        extracted_text=extracted_text.strip(),
        source_format=source_format.strip().lower(),
        recorded_by=g.current_staff_user.id,
    )
    db.session.add(document)
    db.session.commit()
    return jsonify(
        {
            "document_id": document.id,
            "patient_id": document.patient_id,
            "document_type": document.document_type,
            "title": document.title,
            "source_format": document.source_format,
            "verification_status": document.verification_status,
        }
    ), 201


@records_blueprint.get("/patients/<string:patient_id>/documents")
@roles_required(*CLINICAL_ROLES)
def list_patient_documents(patient_id):
    patient, error_response = _patient_or_404(patient_id)
    if error_response:
        return error_response
    if not _consent_granted(patient.id):
        return jsonify({"error": "previous_history_consent_required"}), 403
    documents = (
        PatientDocument.query.filter_by(patient_id=patient.id)
        .order_by(PatientDocument.created_at.desc())
        .all()
    )
    return jsonify(
        {
            "patient_id": patient.id,
            "documents": [
                {
                    "document_id": document.id,
                    "document_type": document.document_type,
                    "title": document.title,
                    "extracted_text": document.extracted_text,
                    "source_format": document.source_format,
                    "verification_status": document.verification_status,
                    "created_at": document.created_at.isoformat(),
                }
                for document in documents
            ],
        }
    ), 200

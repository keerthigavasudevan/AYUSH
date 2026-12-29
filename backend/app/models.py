import uuid
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint

from app.extensions import db


class StaffUser(db.Model):
    __tablename__ = "staff_users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'doctor', 'receptionist', 'pharmacy')",
            name="ck_staff_users_role",
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = db.Column(db.String(80), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class Patient(db.Model):
    __tablename__ = "patients"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    full_name = db.Column(db.String(160), nullable=False)
    date_of_birth = db.Column(db.Date, nullable=False)
    qr_token_hash = db.Column(db.String(64), nullable=False, unique=True)
    portal_username = db.Column(db.String(80), nullable=True, unique=True)
    portal_password_hash = db.Column(db.String(255), nullable=True)
    portal_active = db.Column(db.Boolean, nullable=False, default=False)
    gender = db.Column(db.String(30), nullable=True)
    mobile = db.Column(db.String(20), nullable=True, unique=True)
    blood_group = db.Column(db.String(10), nullable=True)
    address = db.Column(db.Text, nullable=True)
    existing_conditions = db.Column(db.Text, nullable=True)
    allergies = db.Column(db.Text, nullable=True)
    previous_surgeries = db.Column(db.Text, nullable=True)
    current_medications = db.Column(db.Text, nullable=True)
    emergency_contact_name = db.Column(db.String(160), nullable=True)
    emergency_contact_mobile = db.Column(db.String(20), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    created_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )


class PreviousMedicalRecord(db.Model):
    __tablename__ = "previous_medical_records"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('unverified', 'verified')",
            name="ck_previous_medical_records_verification",
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    record_type = db.Column(db.String(60), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    record_date = db.Column(db.Date, nullable=True)
    source_name = db.Column(db.String(160), nullable=True)
    original_text = db.Column(db.Text, nullable=False)
    verification_status = db.Column(
        db.String(20), nullable=False, default="unverified"
    )
    recorded_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    verified_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )
    verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class LabReport(db.Model):
    __tablename__ = "lab_reports"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('unverified', 'verified')",
            name="ck_lab_reports_verification",
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    lab_name = db.Column(db.String(160), nullable=True)
    specimen_type = db.Column(db.String(80), nullable=True)
    report_date = db.Column(db.Date, nullable=False)
    original_text = db.Column(db.Text, nullable=True)
    verification_status = db.Column(
        db.String(20), nullable=False, default="unverified"
    )
    recorded_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    verified_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )
    verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class LabResult(db.Model):
    __tablename__ = "lab_results"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    report_id = db.Column(
        db.String(36), db.ForeignKey("lab_reports.id"), nullable=False, index=True
    )
    test_name = db.Column(db.String(160), nullable=False)
    value = db.Column(db.String(80), nullable=False)
    unit = db.Column(db.String(40), nullable=True)
    reference_range = db.Column(db.String(160), nullable=True)
    result_status = db.Column(db.String(20), nullable=False, default="unclassified")
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class PatientConsent(db.Model):
    __tablename__ = "patient_consents"
    __table_args__ = (
        CheckConstraint(
            "purpose = 'previous_history'",
            name="ck_patient_consents_purpose",
        ),
        CheckConstraint(
            "status IN ('granted', 'revoked')",
            name="ck_patient_consents_status",
        ),
        CheckConstraint(
            "method IN ('written', 'verbal', 'patient_request')",
            name="ck_patient_consents_method",
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    purpose = db.Column(db.String(40), nullable=False, default="previous_history")
    status = db.Column(db.String(10), nullable=False)
    method = db.Column(db.String(20), nullable=False)
    recorded_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class HistoryIntake(db.Model):
    __tablename__ = "history_intakes"
    __table_args__ = (
        CheckConstraint(
            "status IN ('collecting', 'submitted', 'superseded')",
            name="ck_history_intakes_status",
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    status = db.Column(db.String(12), nullable=False, default="collecting")
    is_current = db.Column(db.Boolean, nullable=False, default=True)
    started_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=True)


class PatientResponse(db.Model):
    __tablename__ = "patient_responses"
    __table_args__ = (
        CheckConstraint(
            "category IN ('chief_complaint', 'current_symptom', "
            "'present_illness', 'past_medical_history', 'surgery', "
            "'medication', 'allergy', 'family_history', 'hospital_visit', "
            "'lab_report')",
            name="ck_patient_responses_category",
        ),
        CheckConstraint(
            "input_mode IN ('voice', 'text', 'touch')",
            name="ck_patient_responses_input_mode",
        ),
        CheckConstraint(
            "verification_status IN ('unverified', 'verified')",
            name="ck_patient_responses_verification_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    intake_id = db.Column(
        db.String(36), db.ForeignKey("history_intakes.id"), nullable=False, index=True
    )
    category = db.Column(db.String(32), nullable=False)
    input_mode = db.Column(db.String(10), nullable=False)
    original_response = db.Column(db.Text, nullable=False)
    source = db.Column(db.String(20), nullable=False, default="patient_reported")
    verification_status = db.Column(
        db.String(20), nullable=False, default="unverified"
    )
    recorded_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class PatientSymptom(db.Model):
    __tablename__ = "patient_symptoms"
    __table_args__ = (
        CheckConstraint(
            "severity IS NULL OR severity BETWEEN 0 AND 10",
            name="ck_patient_symptoms_severity",
        ),
        CheckConstraint(
            "verification_status IN ('unverified', 'verified')",
            name="ck_patient_symptoms_verification_status",
        ),
    )

    response_id = db.Column(
        db.Integer,
        db.ForeignKey("patient_responses.id"),
        primary_key=True,
    )
    patient_term = db.Column(db.String(160), nullable=False)
    duration = db.Column(db.String(200), nullable=True)
    onset = db.Column(db.String(200), nullable=True)
    location = db.Column(db.String(200), nullable=True)
    severity = db.Column(db.Integer, nullable=True)
    verification_status = db.Column(
        db.String(20), nullable=False, default="unverified"
    )


class Prescription(db.Model):
    __tablename__ = "prescriptions"
    __table_args__ = (
        CheckConstraint(
            "dosage_quantity > 0 AND frequency_per_day > 0 "
            "AND duration_days > 0 AND prescribed_quantity > 0 "
            "AND authorized_refills >= 0 AND refills_used >= 0 "
            "AND current_supply_quantity >= 0",
            name="ck_prescriptions_positive_dosage",
        ),
        CheckConstraint(
            "status IN ('active', 'discontinued', 'completed')",
            name="ck_prescriptions_status",
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    medicine_name = db.Column(db.String(160), nullable=False, index=True)
    dosage_quantity = db.Column(db.Float, nullable=False)
    dosage_unit = db.Column(db.String(40), nullable=False)
    frequency_per_day = db.Column(db.Integer, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    duration_days = db.Column(db.Integer, nullable=False)
    prescribed_quantity = db.Column(db.Float, nullable=False)
    authorized_refills = db.Column(db.Integer, nullable=False, default=0)
    refills_used = db.Column(db.Integer, nullable=False, default=0)
    current_supply_quantity = db.Column(db.Float, nullable=False)
    supply_started_at = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="active")
    approved_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class PrescriptionRevision(db.Model):
    __tablename__ = "prescription_revisions"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    prescription_id = db.Column(
        db.String(36), db.ForeignKey("prescriptions.id"), nullable=False, index=True
    )
    changed_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    previous_values = db.Column(db.JSON, nullable=False)
    new_values = db.Column(db.JSON, nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class PatientGuardian(db.Model):
    __tablename__ = "patient_guardians"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    full_name = db.Column(db.String(160), nullable=False)
    relationship = db.Column(db.String(80), nullable=False)
    is_authorized = db.Column(db.Boolean, nullable=False, default=True)
    portal_username = db.Column(db.String(80), nullable=True, unique=True)
    portal_password_hash = db.Column(db.String(255), nullable=True)
    portal_active = db.Column(db.Boolean, nullable=False, default=False)
    authorization_verified_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class PatientDeliveryAddress(db.Model):
    __tablename__ = "patient_delivery_addresses"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    recipient_name = db.Column(db.String(160), nullable=False)
    line1 = db.Column(db.String(200), nullable=False)
    line2 = db.Column(db.String(200), nullable=True)
    city = db.Column(db.String(100), nullable=False)
    state = db.Column(db.String(100), nullable=False)
    postal_code = db.Column(db.String(20), nullable=False)
    country = db.Column(db.String(100), nullable=False, default="India")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    verified_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class AdherenceRecord(db.Model):
    __tablename__ = "adherence_records"
    __table_args__ = (
        CheckConstraint("quantity_taken >= 0", name="ck_adherence_quantity_taken"),
        db.UniqueConstraint(
            "prescription_id", "recorded_date", name="uq_adherence_daily_record"
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    prescription_id = db.Column(
        db.String(36), db.ForeignKey("prescriptions.id"), nullable=False, index=True
    )
    recorded_date = db.Column(db.Date, nullable=False)
    quantity_taken = db.Column(db.Float, nullable=False)
    recorded_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class PharmacyInventory(db.Model):
    __tablename__ = "pharmacy_inventory"
    __table_args__ = (
        CheckConstraint("quantity_on_hand >= 0", name="ck_inventory_nonnegative"),
        db.UniqueConstraint(
            "pharmacy_user_id", "medicine_name", name="uq_pharmacy_medicine"
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    pharmacy_user_id = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False, index=True
    )
    medicine_name = db.Column(db.String(160), nullable=False, index=True)
    quantity_on_hand = db.Column(db.Float, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class RefillSchedule(db.Model):
    __tablename__ = "refill_schedules"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'processing', 'shipped', "
            "'delivered', 'cancelled')",
            name="ck_refill_schedules_status",
        ),
        CheckConstraint(
            "cycle_number > 0 AND estimated_remaining_quantity >= 0",
            name="ck_refill_schedules_estimates",
        ),
        db.UniqueConstraint(
            "prescription_id", "cycle_number", name="uq_refill_prescription_cycle"
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    prescription_id = db.Column(
        db.String(36), db.ForeignKey("prescriptions.id"), nullable=False, index=True
    )
    cycle_number = db.Column(db.Integer, nullable=False)
    scheduled_for = db.Column(db.Date, nullable=False)
    predicted_runout_date = db.Column(db.Date, nullable=False)
    estimated_remaining_quantity = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    confirmed_by_name = db.Column(db.String(160), nullable=True)
    confirmation_type = db.Column(db.String(20), nullable=True)
    guardian_authorization_checked = db.Column(db.Boolean, nullable=False, default=False)
    confirmed_by_guardian_id = db.Column(
        db.String(36), db.ForeignKey("patient_guardians.id"), nullable=True
    )
    confirmed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    confirmation_recorded_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )
    prescription_verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    verified_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )
    pharmacy_user_id = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )
    tracking_number = db.Column(db.String(120), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class RefillShipment(db.Model):
    __tablename__ = "refill_shipments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('label_created', 'in_transit', 'delivered', 'cancelled')",
            name="ck_refill_shipments_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    schedule_id = db.Column(
        db.String(36),
        db.ForeignKey("refill_schedules.id"),
        nullable=False,
        unique=True,
        index=True,
    )
    address_id = db.Column(
        db.Integer,
        db.ForeignKey("patient_delivery_addresses.id"),
        nullable=False,
    )
    tracking_number = db.Column(db.String(120), nullable=True)
    carrier = db.Column(db.String(40), nullable=False, default="simulated")
    status = db.Column(db.String(20), nullable=False, default="label_created")
    created_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class RefillNotification(db.Model):
    __tablename__ = "refill_notifications"
    __table_args__ = (
        CheckConstraint(
            "recipient_type IN ('patient', 'guardian')",
            name="ck_refill_notifications_recipient_type",
        ),
        CheckConstraint(
            "status IN ('queued', 'sent', 'failed', 'cancelled')",
            name="ck_refill_notifications_status",
        ),
        db.UniqueConstraint("schedule_id", name="uq_refill_notification_schedule"),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    schedule_id = db.Column(
        db.String(36), db.ForeignKey("refill_schedules.id"), nullable=False, index=True
    )
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    guardian_id = db.Column(
        db.String(36), db.ForeignKey("patient_guardians.id"), nullable=True
    )
    recipient_type = db.Column(db.String(20), nullable=False, default="patient")
    deliver_after = db.Column(db.Date, nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="queued")
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class RefillTrackingEvent(db.Model):
    __tablename__ = "refill_tracking_events"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    schedule_id = db.Column(
        db.String(36), db.ForeignKey("refill_schedules.id"), nullable=False, index=True
    )
    status = db.Column(db.String(20), nullable=False)
    note = db.Column(db.String(240), nullable=True)
    recorded_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class HistorySummary(db.Model):
    __tablename__ = "history_summaries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'verified')",
            name="ck_history_summaries_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    intake_id = db.Column(
        db.String(36),
        db.ForeignKey("history_intakes.id"),
        nullable=False,
        unique=True,
        index=True,
    )
    summary_text = db.Column(db.Text, nullable=False)
    corrected_summary = db.Column(db.Text, nullable=True)
    source_response_ids = db.Column(db.JSON, nullable=False)
    status = db.Column(db.String(10), nullable=False, default="draft")
    verified_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )
    verified_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class WarningSign(db.Model):
    __tablename__ = "warning_signs"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('info', 'amber', 'red')",
            name="ck_warning_signs_severity",
        ),
        CheckConstraint(
            "status IN ('open', 'reviewed', 'resolved')",
            name="ck_warning_signs_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    intake_id = db.Column(
        db.String(36), db.ForeignKey("history_intakes.id"), nullable=True, index=True
    )
    rule_code = db.Column(db.String(80), nullable=False)
    severity = db.Column(db.String(10), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    evidence = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="open")
    reviewed_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=True
    )
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class PatientDocument(db.Model):
    __tablename__ = "patient_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('previous_record', 'lab_report', 'other')",
            name="ck_patient_documents_type",
        ),
    )

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_id = db.Column(
        db.String(36), db.ForeignKey("patients.id"), nullable=False, index=True
    )
    document_type = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    extracted_text = db.Column(db.Text, nullable=False)
    source_format = db.Column(db.String(20), nullable=False)
    verification_status = db.Column(db.String(20), nullable=False, default="unverified")
    recorded_by = db.Column(
        db.String(36), db.ForeignKey("staff_users.id"), nullable=False
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

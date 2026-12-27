import math
from datetime import date, timedelta

from app.extensions import db
from app.models import (
    AdherenceRecord,
    Prescription,
    RefillNotification,
    RefillSchedule,
)

REFILL_LEAD_DAYS = 7


def estimate_supply(prescription: Prescription, as_of: date | None = None) -> dict:
    as_of = as_of or date.today()
    supply_start = prescription.supply_started_at
    expected_daily_quantity = (
        prescription.dosage_quantity * prescription.frequency_per_day
    )
    supply_end = supply_start + timedelta(days=prescription.duration_days - 1)
    observed_through = min(as_of, supply_end)
    past_days = max(0, (observed_through - supply_start).days)
    records = (
        AdherenceRecord.query.filter(
            AdherenceRecord.prescription_id == prescription.id,
            AdherenceRecord.recorded_date >= supply_start,
            AdherenceRecord.recorded_date <= observed_through,
        )
        .order_by(AdherenceRecord.recorded_date.asc())
        .all()
    )
    records_by_date = {record.recorded_date: record for record in records}
    past_recorded_days = sum(
        1 for recorded_date in records_by_date if recorded_date < as_of
    )
    known_consumption = sum(record.quantity_taken for record in records)
    unreported_past_days = max(0, past_days - past_recorded_days)
    estimated_consumption = (
        known_consumption + unreported_past_days * expected_daily_quantity
    )
    remaining = max(
        0.0, prescription.current_supply_quantity - estimated_consumption
    )
    observed_days = past_days + int(as_of <= supply_end and as_of in records_by_date)
    average_daily_quantity = (
        estimated_consumption / observed_days
        if observed_days > 0 and estimated_consumption > 0
        else expected_daily_quantity
    )
    days_of_supply = (
        remaining / average_daily_quantity
        if average_daily_quantity > 0
        else 0.0
    )
    if as_of < supply_start:
        runout_date = supply_start + timedelta(
            days=math.ceil(remaining / average_daily_quantity)
        )
    else:
        runout_date = as_of + timedelta(days=math.ceil(days_of_supply))

    return {
        "estimated_remaining_quantity": round(remaining, 3),
        "estimated_days_of_supply": round(days_of_supply, 2),
        "estimated_daily_consumption": round(average_daily_quantity, 3),
        "predicted_runout_date": runout_date,
        "prescription_valid_until": supply_end,
        "is_estimate": True,
        "adherence_records_used": len(records),
        "unreported_days_estimated": unreported_past_days,
    }


def recalculate_prescription(
    prescription: Prescription, as_of: date | None = None
) -> dict:
    estimate = estimate_supply(prescription, as_of)
    schedule_date = max(
        as_of or date.today(),
        estimate["predicted_runout_date"] - timedelta(days=REFILL_LEAD_DAYS),
    )
    cycle_number = prescription.refills_used + 1
    schedule = RefillSchedule.query.filter_by(
        prescription_id=prescription.id, cycle_number=cycle_number
    ).first()
    order_in_progress = RefillSchedule.query.filter(
        RefillSchedule.prescription_id == prescription.id,
        RefillSchedule.status.in_(("confirmed", "processing", "shipped")),
    ).first()

    if (
        prescription.status != "active"
        or prescription.refills_used >= prescription.authorized_refills
        or (as_of or date.today()) > estimate["prescription_valid_until"]
        or schedule_date > estimate["prescription_valid_until"]
    ):
        if schedule and schedule.status in ("pending", "confirmed"):
            schedule.status = "cancelled"
            notification = RefillNotification.query.filter_by(
                schedule_id=schedule.id
            ).first()
            if notification and notification.status == "queued":
                notification.status = "cancelled"
        estimate["schedule"] = schedule
        return estimate

    if schedule is None and order_in_progress:
        estimate["schedule"] = order_in_progress
        return estimate

    if schedule is None:
        schedule = RefillSchedule(
            prescription_id=prescription.id,
            cycle_number=cycle_number,
            scheduled_for=schedule_date,
            predicted_runout_date=estimate["predicted_runout_date"],
            estimated_remaining_quantity=estimate["estimated_remaining_quantity"],
        )
        db.session.add(schedule)
        db.session.flush()
        db.session.add(
            RefillNotification(
                schedule_id=schedule.id,
                patient_id=prescription.patient_id,
                deliver_after=schedule_date,
            )
        )
    elif schedule.status == "pending":
        schedule.scheduled_for = schedule_date
        schedule.predicted_runout_date = estimate["predicted_runout_date"]
        schedule.estimated_remaining_quantity = estimate[
            "estimated_remaining_quantity"
        ]
        notification = RefillNotification.query.filter_by(
            schedule_id=schedule.id
        ).first()
        if notification and notification.status == "queued":
            notification.deliver_after = schedule_date
    elif schedule.status == "cancelled":
        schedule.status = "pending"
        schedule.scheduled_for = schedule_date
        schedule.predicted_runout_date = estimate["predicted_runout_date"]
        schedule.estimated_remaining_quantity = estimate[
            "estimated_remaining_quantity"
        ]
        notification = RefillNotification.query.filter_by(
            schedule_id=schedule.id
        ).first()
        if notification and notification.status == "cancelled":
            notification.status = "queued"
            notification.deliver_after = schedule_date

    estimate["scheduled_for"] = schedule.scheduled_for
    estimate["schedule"] = schedule
    return estimate

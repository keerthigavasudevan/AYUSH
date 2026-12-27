import click
from datetime import date
import json
from urllib.request import Request, urlopen
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models import StaffUser


def register_cli_commands(app):
    @app.cli.command("create-staff")
    def create_staff():
        """Create a staff account without exposing credentials over an API."""
        username = click.prompt("Username").strip().lower()
        role = click.prompt(
            "Role",
            type=click.Choice(
                ("admin", "doctor", "receptionist", "pharmacy"),
                case_sensitive=True,
            ),
        )
        password = click.prompt(
            "Password", hide_input=True, confirmation_prompt=True
        )

        if not username or len(username) > 80:
            raise click.ClickException("Username must contain 1 to 80 characters.")
        if len(password) < 12:
            raise click.ClickException("Password must contain at least 12 characters.")
        if StaffUser.query.filter_by(username=username).first():
            raise click.ClickException("That username already exists.")

        staff_user = StaffUser(
            username=username,
            password_hash=generate_password_hash(password),
            role=role,
        )
        db.session.add(staff_user)
        db.session.commit()
        click.echo("Staff account created.")

    @app.cli.command("refresh-refill-predictions")
    def refresh_refill_predictions():
        """Refresh active refill predictions; schedule this command to run daily."""
        from app.models import Prescription
        from app.services.refills import recalculate_prescription

        prescriptions = Prescription.query.filter_by(status="active").all()
        for prescription in prescriptions:
            recalculate_prescription(prescription)
        db.session.commit()
        click.echo("Refill predictions refreshed: {}.".format(len(prescriptions)))

    @app.cli.command("deliver-refill-notifications")
    def deliver_refill_notifications():
        """Deliver due refill notifications through the configured local adapter."""
        from app.models import RefillNotification

        notifications = (
            RefillNotification.query.filter_by(status="queued")
            .filter(RefillNotification.deliver_after <= date.today())
            .all()
        )
        adapter = app.config.get("NOTIFICATION_ADAPTER", "console").lower()
        webhook_url = app.config.get("NOTIFICATION_WEBHOOK_URL")
        if adapter not in ("console", "webhook"):
            raise click.ClickException(
                "NOTIFICATION_ADAPTER is not configured for a local delivery provider."
            )
        if adapter == "webhook" and not webhook_url:
            raise click.ClickException(
                "NOTIFICATION_WEBHOOK_URL is required for the webhook notification adapter."
            )

        for notification in notifications:
            if adapter == "console":
                click.echo(
                    "REFILL_NOTIFICATION notification_id={} refill_id={} recipient_type={} patient_id={}".format(
                        notification.id,
                        notification.schedule_id,
                        notification.recipient_type,
                        notification.patient_id,
                    )
                )
            else:
                payload = json.dumps(
                    {
                        "notification_id": notification.id,
                        "refill_id": notification.schedule_id,
                        "recipient_type": notification.recipient_type,
                        "patient_id": notification.patient_id,
                        "deliver_after": notification.deliver_after.isoformat(),
                    }
                ).encode("utf-8")
                request = Request(
                    webhook_url,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request, timeout=10) as response:
                    if response.status >= 300:
                        notification.status = "failed"
                        continue
            notification.status = "sent"
        db.session.commit()
        click.echo("Refill notifications delivered: {}.".format(len(notifications)))

    @app.cli.command("run-daily-refills")
    def run_daily_refills():
        """Refresh predictions and dispatch due console notifications."""
        from app.models import Prescription, RefillNotification
        from app.services.refills import recalculate_prescription

        prescriptions = Prescription.query.filter_by(status="active").all()
        for prescription in prescriptions:
            recalculate_prescription(prescription)
        db.session.flush()

        notifications = (
            RefillNotification.query.filter_by(status="queued")
            .filter(RefillNotification.deliver_after <= date.today())
            .all()
        )
        for notification in notifications:
            click.echo(
                "REFILL_NOTIFICATION notification_id={} refill_id={} recipient_type={} patient_id={}".format(
                    notification.id,
                    notification.schedule_id,
                    notification.recipient_type,
                    notification.patient_id,
                )
            )
            notification.status = "sent"
        db.session.commit()
        click.echo(
            "Daily refill run complete: {} prescriptions refreshed, {} notifications delivered.".format(
                len(prescriptions),
                len(notifications),
            )
        )


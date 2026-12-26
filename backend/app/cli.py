import click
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


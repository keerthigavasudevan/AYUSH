# AYUSH backend

The workspace originally contained no project files. This is a backend-only
implementation; no frontend files have been created or changed.

## Architecture

- `app/__init__.py`: Flask application factory, extension setup, and API
  registration.
- `app/config.py`: reads the MySQL URL and JWT signing secret from environment
  variables.
- `app/extensions.py`: shared SQLAlchemy, Flask-Migrate, and JWT extensions.
- `app/models.py`: staff accounts, patients, and append-only consent events.
- `app/api/auth.py`: staff login and short-lived access tokens.
- `app/security.py`: database-backed role checks for protected routes.
- `app/api/patients.py`: registration, QR lookup/rotation, and history-access
  consent.
- `app/api/history.py`: grouped history intakes, immutable original responses,
  and patient-reported symptom fields.
- `app/cli.py`: interactive staff account provisioning; there is no public
  staff signup endpoint.
- `tests/`: focused API tests.

## Registration and consent API

All routes are prefixed with `/api/v1`.

- `POST /auth/login` — authenticate staff with username/password; returns a
  15-minute bearer token.
- `POST /patients` — admin/receptionist only. Requires `full_name` and ISO
  `date_of_birth`; returns the generated patient ID and a new QR token.
- `POST /patients/lookup-by-qr` — authenticated staff lookup; returns only the
  patient ID and name.
- `POST /patients/{patient_id}/qr-token` — admin/receptionist only; rotates the
  token and invalidates the previously issued QR token.
- `POST /patients/{patient_id}/consent` — records a `granted` consent with
  `written` or `verbal` method, or a `revoked` consent with
  `patient_request` method.
- `GET /patients/{patient_id}/consent` — returns the latest consent event.
- `POST /patients/{patient_id}/history-intakes` — receptionist/doctor starts
  the current visit's history intake.
- `POST /history-intakes/{intake_id}/responses` — records one original answer
  under a defined history category, with `voice`, `text`, or `touch` as input
  mode. Voice input is stored as supplied transcript text; raw audio is not
  stored.
- `POST /history-intakes/{intake_id}/submit` — closes the current intake.
- `GET /history-intakes/{intake_id}` — doctor only. Returns the current
  submitted intake; access to a superseded intake additionally requires active
  `previous_history` consent.
- `GET /health` — liveness check; it does not query the database.

The QR token is returned only when first issued or rotated; only its SHA-256
digest is stored. The QR token identifies a patient but does not authorize
access to medical history. Patient responses are preserved verbatim and marked
`patient_reported` / `unverified`; no diagnosis or AI extraction is performed
in this stage. Submitted responses cannot be edited through the API. A new
intake supersedes the prior current intake.

## Run locally in VS Code (PowerShell)

Use Python 3.10 or newer. Create/use a MySQL database and user, then from the
`backend` folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
$env:DATABASE_URL = "mysql+pymysql://ayush_user:your-password@localhost:3306/ayush"
$env:JWT_SECRET_KEY = (([guid]::NewGuid().ToString("N")) + ([guid]::NewGuid().ToString("N")))
flask --app run:app db init
flask --app run:app db migrate -m "Initial AYUSH backend schema"
flask --app run:app db upgrade
flask --app run:app create-staff
py run.py
```

`db init` is a one-time command for a new workspace. For later model changes,
run only `flask --app run:app db migrate -m "Describe schema change"` and
`flask --app run:app db upgrade`.

Review and commit the generated migration files before deploying. Keep the
signing key private and stable across backend instances; use HTTPS and a
production-grade secret manager for real patient data. Do not use real patient
data in development.

Check `http://127.0.0.1:5000/api/v1/health`. Run the available tests from this
folder with:

```powershell
py -m unittest discover -s tests
```

## Implemented stage and next stage

Implemented stages provide patient registration, QR-based identification,
staff authentication/roles, consent recording, structured history intake,
extractive history summarization with doctor correction/verification, and
predictive refill and pharmacy APIs, guardian and patient portal workflows,
notification outbox and webhook delivery, simulated carrier shipment
workflows, previous-record/lab/document ingestion, and reviewable warning-sign
rules. Real SMS, email, OCR, and carrier credentials require separate production
providers.

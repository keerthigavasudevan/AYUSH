<<<<<<< HEAD
# AYUSH backend

The backend is integrated with the existing frontend in the repository root.
The Flask application serves the existing static pages and persists application
data in SQLite.

## Architecture

- `app/__init__.py`: Flask application factory, extension setup, and API
  registration.
- `app/config.py`: reads the SQLite URL and JWT signing secret from environment
  variables.
- `app/extensions.py`: shared SQLAlchemy, Flask-Migrate, and JWT extensions.
- `app/models.py`: staff accounts, patients, and append-only consent events.
- `app/api/auth.py`: staff login and short-lived access tokens.
- `app/security.py`: database-backed role checks for protected routes.
- `app/api/patients.py`: registration, QR lookup/rotation, and history-access
  consent.
- `app/api/history.py`: grouped history intakes, immutable original responses,
  and patient-reported symptom fields.
- `app/api/refills.py` and `app/services/refills.py`: doctor-approved
  prescriptions, adherence-based supply estimates, refill authorization,
  pharmacy inventory, notification outbox, and delivery tracking.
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
- `POST /history-intakes/{intake_id}/summary` — doctor only. Generates an
  idempotent extractive summary of the submitted patient-reported responses.
- `GET /history-intakes/{intake_id}/summary` — doctor only. Returns the
  extractive summary, any doctor correction, source response IDs, and
  verification status.
- `PATCH /history-intakes/{intake_id}/summary` — doctor only. Adds or replaces
  a corrected summary and/or changes its status to `draft` or `verified`.
- `POST /patients/{patient_id}/previous-records` — authenticated staff ingests
  a text-based previous medical record.
- `GET /patients/{patient_id}/previous-records` — admin/doctor reads
  previous records only when active previous-history consent exists.
- `PATCH /previous-records/{record_id}/verification` — doctor verifies or
  unverifies a previous record.
- `POST /patients/{patient_id}/lab-reports` — authenticated staff ingests
  structured lab report results and optional source text.
- `GET /patients/{patient_id}/lab-reports` — admin/doctor reads lab reports
  only when active previous-history consent exists.
- `PATCH /lab-reports/{report_id}/verification` — doctor verifies or unverifies
  a lab report.
- `GET /health` — liveness check; it does not query the database.

The QR token is returned only when first issued or rotated; only its SHA-256
digest is stored. The QR token identifies a patient but does not authorize
access to medical history. Patient responses are preserved verbatim and marked
`patient_reported` / `unverified`; no diagnosis or AI extraction is performed
in this stage. Submitted responses cannot be edited through the API. A new
intake supersedes the prior current intake.

## Predictive refills and delivery

All routes below are prefixed with `/api/v1` and require staff JWT access unless
otherwise noted. Provision pharmacy staff using `create-staff` and the
`pharmacy` role. Only doctors/admins can create or revise prescriptions.
Prescription revisions are audited; dosage and frequency are never changed by
the prediction service.

- `POST /patients/{patient_id}/prescriptions` — record medicine name, dosage
  quantity/unit, frequency per day, start date, duration, supply quantity, and
  doctor-authorized refill count; doctor role only. Returns an estimated supply prediction and
  creates an initial pending schedule when refills are authorized.
- `GET /prescriptions/{prescription_id}` — prescription details and revision
  audit history; care staff only.
- `PATCH /prescriptions/{prescription_id}` — doctor-only revision; changes to
  a confirmed refill invalidate its prior confirmation and pharmacy
  verification.
- `GET /patients/{patient_id}/prescriptions` and
  `GET /prescriptions/{prescription_id}/prediction` — return supply estimates.
- `POST /prescriptions/{prescription_id}/adherence` — staff-recorded patient
  adherence for a date (`quantity_taken: 0` records a missed dose). Reposting a
  date replaces that day's record and recalculates estimates.
- `GET /prescriptions/{prescription_id}/adherence` — authorized care staff can
  review recorded consumption entries.
- `GET /patients/{patient_id}/refills` and `GET /refills/{refill_id}` — view
  refill schedule and tracking events.
- `POST /patients/{patient_id}/guardians` and
  `PATCH /guardians/{guardian_id}` — clinician-verified guardian registry.
- `POST /refills/{refill_id}/confirmation` — staff records patient
  confirmation, or confirmation from a registered authorized guardian
  (`guardian_id` and matching `confirmed_by_name` required).
- `PUT /refills/{refill_id}/notification-recipient` — route a queued reminder
  to the patient or a registered guardian.
- `GET /pharmacy/inventory` and `PUT /pharmacy/inventory` — pharmacy inventory
  lookup and stock correction. Corrections trigger a prediction refresh.
- `POST /refills/{refill_id}/verify-prescription` — pharmacist verification
  after patient/guardian confirmation.
- `POST /refills/{refill_id}/process` — pharmacy may reserve stock and start
  fulfillment only after both required checks. It does not mark the shipment
  dispatched.
- `PATCH /refills/{refill_id}/delivery` — pharmacist advances `processing` to
  `shipped` (tracking number required) and then to `delivered`.
- `GET /refill-notifications` — list due, queued reminder events;
  `POST /refill-notifications/{notification_id}/sent` acknowledges successful
  delivery by the configured notification worker.
- `POST /auth/guardian/login` — guardian portal login; requires a
  clinician-created and authorized guardian portal account.
- `GET /guardian/refills` — guardian can view refills for their assigned patient.
- `POST /guardian/refills/{refill_id}/confirmation` — guardian portal refill
  confirmation.
- `GET|PUT /guardian/delivery-address` — guardian portal address management.
- `POST /refills/{refill_id}/shipment` — pharmacy creates a simulated local
  shipment and tracking number.
- `PATCH /shipments/{shipment_id}` — pharmacy advances a simulated shipment to
  `in_transit`, `delivered`, or `cancelled`.
- `GET /patients/{patient_id}/consents` — append-only consent event history.
- `POST /auth/patient/login` — patient portal login.
- `GET /patient/profile` — authenticated patient profile.
- `GET /patient/refills` — authenticated patient refill list.
- `GET|PUT /patient/consent` — patient reads or grants/revokes previous-history consent.
- `POST /history-intakes/{intake_id}/warning-signs/evaluate` — doctor runs
  keyword-based warning-sign rules and stores reviewable alerts.
- `GET /patients/{patient_id}/warning-signs` — admin/doctor reviews alerts.
- `PATCH /warning-signs/{warning_id}` — doctor marks an alert open, reviewed,
  or resolved.
- `POST /patients/{patient_id}/documents` — staff ingests extracted text from
  a PDF, image, or other document source.
- `flask --app run:app refresh-refill-predictions` — refresh all active
  prescriptions. Configure this command as a daily task/scheduled job so
  predictions and due reminders advance even when no API write occurs.

Consumption on unreported days is estimated from the prescribed daily
frequency; reported records override that estimate. Remaining quantity,
days-of-supply, run-out date, and schedule dates are explicitly returned as
estimates. Pending schedules are idempotent and created ahead of the predicted
run-out date; a schedule does not place or dispatch an order. Each authorized
refill cycle gets its own schedule, created after the previous delivery.

The notification table is a durable outbox, not an SMS/push/email provider.
With `NOTIFICATION_ADAPTER=console`, run
`flask --app run:app deliver-refill-notifications` or
`flask --app run:app run-daily-refills` to print and acknowledge due refill
notifications locally. Replace the console adapter before production use.
`CARRIER_ADAPTER=simulated` enables local shipment IDs and status transitions;
replace it with a protected carrier integration before real deliveries.
The existing project has no patient login, contact directory, notification
transport, delivery-address store, or carrier integration. Patient/guardian
confirmation is therefore recorded by authenticated staff after checking it;
guardian authorization is restricted to the clinician-verified registry.
Connect a protected notification worker and carrier/address workflow before
using this for real patient delivery. Do not treat outbox acknowledgement as
proof that a patient received a message. Keep database access restricted and
use HTTPS, encrypted database/storage, backups, and a production secret
manager for real patient data.

## Run locally in VS Code (PowerShell)

Use Python 3.10 or newer. From the `backend` folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
Copy-Item .env.example .env
py -m flask --app run:app db upgrade
flask --app run:app create-staff
py run.py
```

Replace the example JWT secret in `.env` before using the application. The
SQLite database is stored at `backend/instance/ayush.db`. For later model
changes, run `flask --app run:app db migrate -m "Describe schema change"` and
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
predictive refill scheduling and pharmacy fulfillment APIs.
Warning-sign rules, previous-record/lab ingestion, a patient/guardian
self-service portal, and external notification and carrier integrations are not
implemented.
=======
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
>>>>>>> 24234a175d308693e0cbaeccbf2afe932f2e2767

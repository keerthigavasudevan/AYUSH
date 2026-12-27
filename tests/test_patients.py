import unittest

from flask_jwt_extended import create_access_token
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Patient, StaffUser


class PatientApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "JWT_SECRET_KEY": "unit-test-key-that-is-at-least-32-bytes",
            }
        )
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def _authorization(self, role):
        staff_user = StaffUser(
            username=role,
            password_hash=generate_password_hash("test-password-with-12+chars"),
            role=role,
        )
        db.session.add(staff_user)
        db.session.commit()
        token = create_access_token(identity=staff_user.id)
        return {"Authorization": "Bearer " + token}

    def _register_patient(self, headers):
        return self.client.post(
            "/api/v1/patients",
            json={"full_name": "Asha Sharma", "date_of_birth": "1980-04-12"},
            headers=headers,
        )

    def test_patient_registration_requires_staff_authentication(self):
        response = self._register_patient({})

        self.assertEqual(response.status_code, 401)

    def test_receptionist_can_register_and_qr_token_is_not_stored_raw(self):
        headers = self._authorization("receptionist")
        response = self._register_patient(headers)

        self.assertEqual(response.status_code, 201)
        patient_data = response.get_json()
        patient = db.session.get(Patient, patient_data["patient_id"])
        self.assertNotEqual(patient.qr_token_hash, patient_data["qr_token"])

        lookup = self.client.post(
            "/api/v1/patients/lookup-by-qr",
            json={"qr_token": patient_data["qr_token"]},
            headers=headers,
        )
        self.assertEqual(lookup.status_code, 200)
        self.assertEqual(lookup.get_json()["patient_id"], patient_data["patient_id"])
        self.assertNotIn("date_of_birth", lookup.get_json())

    def test_doctor_cannot_register_patient(self):
        response = self._register_patient(self._authorization("doctor"))

        self.assertEqual(response.status_code, 403)

    def test_staff_login_issues_a_bearer_token(self):
        db.session.add(
            StaffUser(
                username="doctor",
                password_hash=generate_password_hash("test-password-with-12+chars"),
                role="doctor",
            )
        )
        db.session.commit()

        response = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "DOCTOR",
                "password": "test-password-with-12+chars",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["token_type"], "Bearer")
        self.assertTrue(response.get_json()["access_token"])

    def test_qr_rotation_invalidates_the_previous_token(self):
        headers = self._authorization("receptionist")
        patient_data = self._register_patient(headers).get_json()

        rotation = self.client.post(
            "/api/v1/patients/" + patient_data["patient_id"] + "/qr-token",
            headers=headers,
        )
        new_token = rotation.get_json()["qr_token"]
        old_lookup = self.client.post(
            "/api/v1/patients/lookup-by-qr",
            json={"qr_token": patient_data["qr_token"]},
            headers=headers,
        )
        new_lookup = self.client.post(
            "/api/v1/patients/lookup-by-qr",
            json={"qr_token": new_token},
            headers=headers,
        )

        self.assertEqual(rotation.status_code, 200)
        self.assertNotEqual(new_token, patient_data["qr_token"])
        self.assertEqual(old_lookup.status_code, 404)
        self.assertEqual(new_lookup.status_code, 200)

    def test_consent_revocation_is_recorded_and_becomes_current_status(self):
        headers = self._authorization("receptionist")
        patient_response = self._register_patient(headers)
        patient_id = patient_response.get_json()["patient_id"]

        grant = self.client.post(
            "/api/v1/patients/" + patient_id + "/consent",
            json={"status": "granted", "method": "verbal"},
            headers=headers,
        )
        revoke = self.client.post(
            "/api/v1/patients/" + patient_id + "/consent",
            json={"status": "revoked", "method": "patient_request"},
            headers=headers,
        )
        current = self.client.get(
            "/api/v1/patients/" + patient_id + "/consent",
            headers=headers,
        )

        self.assertEqual(grant.status_code, 201)
        self.assertEqual(revoke.status_code, 201)
        self.assertEqual(current.status_code, 200)
        self.assertFalse(current.get_json()["granted"])
        self.assertEqual(current.get_json()["status"], "revoked")

    def test_registration_rejects_future_birth_date(self):
        response = self.client.post(
            "/api/v1/patients",
            json={"full_name": "Asha Sharma", "date_of_birth": "2999-01-01"},
            headers=self._authorization("receptionist"),
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"error": "invalid_date_of_birth"})

    def test_consent_history_preserves_grant_and_revocation_events(self):
        headers = self._authorization("receptionist")
        patient_id = self._register_patient(headers).get_json()["patient_id"]
        self.client.post(
            "/api/v1/patients/" + patient_id + "/consent",
            json={"status": "granted", "method": "written"},
            headers=headers,
        )
        self.client.post(
            "/api/v1/patients/" + patient_id + "/consent",
            json={"status": "revoked", "method": "patient_request"},
            headers=headers,
        )

        response = self.client.get(
            "/api/v1/patients/" + patient_id + "/consents",
            headers=headers,
        )

        self.assertEqual(response.status_code, 200)
        consents = response.get_json()["consents"]
        self.assertEqual([item["status"] for item in consents], ["revoked", "granted"])

    def test_previous_records_and_lab_results_require_consent_and_can_be_verified(self):
        receptionist_headers = self._authorization("receptionist")
        doctor_headers = self._authorization("doctor")
        patient_id = self._register_patient(receptionist_headers).get_json()["patient_id"]

        denied = self.client.get(
            "/api/v1/patients/" + patient_id + "/previous-records",
            headers=doctor_headers,
        )
        self.assertEqual(denied.status_code, 403)

        grant = self.client.post(
            "/api/v1/patients/" + patient_id + "/consent",
            json={"status": "granted", "method": "written"},
            headers=receptionist_headers,
        )
        previous = self.client.post(
            "/api/v1/patients/" + patient_id + "/previous-records",
            json={
                "record_type": "discharge_summary",
                "title": "Previous cardiac admission",
                "record_date": "2025-02-10",
                "source_name": "City Hospital",
                "original_text": "Patient discharged after observation for chest pain.",
            },
            headers=receptionist_headers,
        )
        lab = self.client.post(
            "/api/v1/patients/" + patient_id + "/lab-reports",
            json={
                "lab_name": "Central Laboratory",
                "specimen_type": "Blood",
                "report_date": "2025-02-11",
                "original_text": "Routine chemistry panel",
                "results": [
                    {
                        "test_name": "Hemoglobin",
                        "value": "12.8",
                        "unit": "g/dL",
                        "reference_range": "12.0-15.5",
                        "result_status": "normal",
                    }
                ],
            },
            headers=receptionist_headers,
        )

        self.assertEqual(grant.status_code, 201)
        self.assertEqual(previous.status_code, 201)
        self.assertEqual(lab.status_code, 201)

        record_id = previous.get_json()["record_id"]
        report_id = lab.get_json()["report_id"]
        record_verification = self.client.patch(
            "/api/v1/previous-records/" + record_id + "/verification",
            json={"verification_status": "verified"},
            headers=doctor_headers,
        )
        lab_verification = self.client.patch(
            "/api/v1/lab-reports/" + report_id + "/verification",
            json={"verification_status": "verified"},
            headers=doctor_headers,
        )
        records = self.client.get(
            "/api/v1/patients/" + patient_id + "/previous-records",
            headers=doctor_headers,
        )
        labs = self.client.get(
            "/api/v1/patients/" + patient_id + "/lab-reports",
            headers=doctor_headers,
        )

        self.assertEqual(record_verification.status_code, 200)
        self.assertEqual(lab_verification.status_code, 200)
        self.assertEqual(records.status_code, 200)
        self.assertEqual(records.get_json()["records"][0]["verification_status"], "verified")
        self.assertEqual(labs.status_code, 200)
        self.assertEqual(labs.get_json()["lab_reports"][0]["results"][0]["test_name"], "Hemoglobin")

    def test_patient_portal_login_profile_and_consent_workflow(self):
        headers = self._authorization("receptionist")
        patient_id = self._register_patient(headers).get_json()["patient_id"]
        configured = self.client.put(
            "/api/v1/patients/" + patient_id + "/portal",
            json={
                "username": "asha.patient",
                "password": "patient-password-12",
                "portal_active": True,
            },
            headers=headers,
        )
        login = self.client.post(
            "/api/v1/auth/patient/login",
            json={
                "username": "ASHA.PATIENT",
                "password": "patient-password-12",
            },
        )

        self.assertEqual(configured.status_code, 200)
        self.assertEqual(login.status_code, 200)
        patient_headers = {
            "Authorization": "Bearer " + login.get_json()["access_token"]
        }
        profile = self.client.get("/api/v1/patient/profile", headers=patient_headers)
        consent = self.client.put(
            "/api/v1/patient/consent",
            json={"status": "granted", "method": "patient_request"},
            headers=patient_headers,
        )

        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.get_json()["patient_id"], patient_id)
        self.assertEqual(consent.status_code, 201)
        self.assertTrue(consent.get_json()["granted"])

    def test_public_registration_login_update_and_delete_workflow(self):
        registration = self.client.post(
            "/api/v1/auth/patient/register",
            json={
                "username": "asha.patient",
                "password": "patient-password-12",
                "full_name": "Asha Sharma",
                "date_of_birth": "1980-04-12",
                "gender": "Female",
                "mobile": "+91 9876543210",
                "blood_group": "O+",
                "address": "12 Lake Road",
                "conditions": "Hypertension",
                "allergies": "Penicillin",
                "surgeries": "None",
                "medications": "None",
                "emergency_name": "Ravi Sharma",
                "emergency_mobile": "9876543211",
            },
        )

        self.assertEqual(registration.status_code, 201)
        patient_id = registration.get_json()["patient_id"]
        patient = db.session.get(Patient, patient_id)
        self.assertIsNotNone(patient)
        self.assertIsNone(patient.created_by)
        self.assertNotEqual(patient.portal_password_hash, "patient-password-12")
        self.assertEqual(patient.existing_conditions, "Hypertension")

        login = self.client.post(
            "/api/v1/auth/patient/login",
            json={
                "username": "ASHA.PATIENT",
                "password": "patient-password-12",
                "full_name": "Asha Sharma",
            },
        )
        self.assertEqual(login.status_code, 200)
        patient_headers = {
            "Authorization": "Bearer " + login.get_json()["access_token"]
        }

        profile = self.client.get(
            "/api/v1/patient/profile",
            headers=patient_headers,
        )
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.get_json()["mobile"], "+91 9876543210")

        update = self.client.put(
            "/api/v1/patient/profile",
            json={
                "username": "asha.patient",
                "full_name": "Asha K. Sharma",
                "mobile": "9876543212",
                "address": "18 Lake Road",
            },
            headers=patient_headers,
        )
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.get_json()["full_name"], "Asha K. Sharma")
        self.assertEqual(update.get_json()["address"], "18 Lake Road")

        delete = self.client.delete(
            "/api/v1/patient/profile",
            headers=patient_headers,
        )
        self.assertEqual(delete.status_code, 200)
        self.assertTrue(delete.get_json()["deleted"])

        deleted_login = self.client.post(
            "/api/v1/auth/patient/login",
            json={
                "username": "asha.patient",
                "password": "patient-password-12",
            },
        )
        self.assertEqual(deleted_login.status_code, 401)


if __name__ == "__main__":
    unittest.main()

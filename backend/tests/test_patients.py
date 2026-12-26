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


if __name__ == "__main__":
    unittest.main()

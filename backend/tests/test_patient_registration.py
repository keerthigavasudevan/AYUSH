import unittest

from app import create_app
from app.extensions import db
from app.models import Patient


class PublicPatientRegistrationTests(unittest.TestCase):
    def setUp(self):
        app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "JWT_SECRET_KEY": "unit-test-key-that-is-at-least-32-bytes",
            }
        )
        self.app = app
        self.client = app.test_client()
        with app.app_context():
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def valid_payload(self, **updates):
        payload = {
            "full_name": "Test Patient",
            "date_of_birth": "1990-01-01",
            "gender": "Female",
            "mobile": "+919876543210",
            "blood_group": "O+",
            "address": "Test address",
            "existing_conditions": "",
            "allergies": "",
            "previous_surgeries": "",
            "current_medications": "",
            "emergency_contact_name": "",
            "emergency_contact_mobile": "",
            "username": "test.patient",
            "password": "StrongPassword123",
        }
        payload.update(updates)
        return payload

    def test_public_registration_creates_patient_with_hashed_password(self):
        response = self.client.post(
            "/api/v1/auth/patient/register",
            json=self.valid_payload(),
        )

        self.assertEqual(response.status_code, 201)
        result = response.get_json()
        self.assertEqual(result["username"], "test.patient")
        self.assertTrue(result["qr_token"])
        with self.app.app_context():
            patient = db.session.get(Patient, result["patient_id"])
            self.assertIsNotNone(patient)
            self.assertTrue(patient.portal_password_hash.startswith("scrypt:"))
            self.assertNotEqual(patient.portal_password_hash, "StrongPassword123")
            self.assertTrue(patient.portal_active)
            self.assertIsNone(patient.created_by)

    def test_duplicate_username_and_mobile_are_rejected(self):
        first = self.client.post(
            "/api/v1/auth/patient/register",
            json=self.valid_payload(),
        )
        self.assertEqual(first.status_code, 201)

        duplicate_username = self.client.post(
            "/api/v1/auth/patient/register",
            json=self.valid_payload(mobile="+919876543211"),
        )
        self.assertEqual(duplicate_username.status_code, 409)
        self.assertEqual(duplicate_username.get_json()["error"], "username_exists")

        duplicate_mobile = self.client.post(
            "/api/v1/auth/patient/register",
            json=self.valid_payload(username="another.patient"),
        )
        self.assertEqual(duplicate_mobile.status_code, 409)
        self.assertEqual(duplicate_mobile.get_json()["error"], "mobile_exists")

    def test_invalid_registration_fields_are_rejected(self):
        invalid_cases = [
            ("gender", "Doctor", "invalid_gender"),
            ("date_of_birth", "2027-01-01", "invalid_date_of_birth"),
            ("mobile", "123", "invalid_mobile"),
            ("password", "short", "invalid_password"),
        ]
        for field, value, error in invalid_cases:
            with self.subTest(field=field):
                response = self.client.post(
                    "/api/v1/auth/patient/register",
                    json=self.valid_payload(**{field: value}),
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json()["error"], error)


if __name__ == "__main__":
    unittest.main()

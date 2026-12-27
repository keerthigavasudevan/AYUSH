import unittest
from datetime import date

from flask_jwt_extended import create_access_token
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Patient, PatientConsent, StaffUser


class HistoryIntakeApiTests(unittest.TestCase):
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

        self.receptionist_headers, self.receptionist_id = self._staff(
            "receptionist", "receptionist"
        )
        self.doctor_headers, self.doctor_id = self._staff("doctor", "doctor")
        self.patient = Patient(
            full_name="Asha Sharma",
            date_of_birth=date(1980, 4, 12),
            qr_token_hash="a" * 64,
            created_by=self.receptionist_id,
        )
        db.session.add(self.patient)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def _staff(self, username, role):
        staff_user = StaffUser(
            username=username,
            password_hash=generate_password_hash("test-password-with-12+chars"),
            role=role,
        )
        db.session.add(staff_user)
        db.session.commit()
        token = create_access_token(identity=staff_user.id)
        return {"Authorization": "Bearer " + token}, staff_user.id

    def _start_intake(self):
        return self.client.post(
            "/api/v1/patients/"
            + self.patient.id
            + "/history-intakes",
            headers=self.receptionist_headers,
        )

    def _grant_history_consent(self):
        db.session.add(
            PatientConsent(
                patient_id=self.patient.id,
                purpose="previous_history",
                status="granted",
                method="verbal",
                recorded_by=self.receptionist_id,
            )
        )
        db.session.commit()

    def test_original_voice_response_and_unverified_symptom_are_preserved(self):
        intake_response = self._start_intake()
        intake_id = intake_response.get_json()["intake_id"]
        original_response = "  Chest pain for two hours.\n"
        response = self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/responses",
            json={
                "category": "current_symptom",
                "input_mode": "voice",
                "original_response": original_response,
                "structured_symptom": {
                    "term": "chest pain",
                    "duration": "two hours",
                    "severity": 6,
                },
            },
            headers=self.receptionist_headers,
        )
        self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/submit",
            headers=self.receptionist_headers,
        )
        self._grant_history_consent()

        details = self.client.get(
            "/api/v1/history-intakes/" + intake_id,
            headers=self.doctor_headers,
        )

        self.assertEqual(intake_response.status_code, 201)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(details.status_code, 200)
        response_data = details.get_json()["responses"][0]
        self.assertEqual(response_data["original_response"], original_response)
        self.assertEqual(response_data["source"], "patient_reported")
        self.assertEqual(response_data["verification_status"], "unverified")
        self.assertEqual(response_data["structured_symptom"]["term"], "chest pain")

    def test_voice_transcript_can_be_preserved_without_extraction(self):
        intake_id = self._start_intake().get_json()["intake_id"]
        original_response = "My head has been aching since this morning."

        response = self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/responses",
            json={
                "category": "current_symptom",
                "input_mode": "voice",
                "original_response": original_response,
            },
            headers=self.receptionist_headers,
        )
        self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/submit",
            headers=self.receptionist_headers,
        )
        details = self.client.get(
            "/api/v1/history-intakes/" + intake_id,
            headers=self.doctor_headers,
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            details.get_json()["responses"][0]["original_response"],
            original_response,
        )
        self.assertIsNone(
            details.get_json()["responses"][0].get("structured_symptom")
        )

    def test_doctor_cannot_read_history_without_active_consent(self):
        old_intake_id = self._start_intake().get_json()["intake_id"]
        self.client.post(
            "/api/v1/history-intakes/" + old_intake_id + "/submit",
            headers=self.receptionist_headers,
        )
        self._start_intake()

        response = self.client.get(
            "/api/v1/history-intakes/" + old_intake_id,
            headers=self.doctor_headers,
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.get_json(), {"error": "history_consent_required"}
        )

    def test_active_history_consent_allows_access_to_superseded_intake(self):
        old_intake_id = self._start_intake().get_json()["intake_id"]
        self.client.post(
            "/api/v1/history-intakes/" + old_intake_id + "/submit",
            headers=self.receptionist_headers,
        )
        self._start_intake()
        self._grant_history_consent()

        response = self.client.get(
            "/api/v1/history-intakes/" + old_intake_id,
            headers=self.doctor_headers,
        )

        self.assertEqual(response.status_code, 200)

    def test_revoked_history_consent_blocks_access_to_superseded_intake(self):
        old_intake_id = self._start_intake().get_json()["intake_id"]
        self.client.post(
            "/api/v1/history-intakes/" + old_intake_id + "/submit",
            headers=self.receptionist_headers,
        )
        self._start_intake()
        self._grant_history_consent()
        db.session.add(
            PatientConsent(
                patient_id=self.patient.id,
                purpose="previous_history",
                status="revoked",
                method="patient_request",
                recorded_by=self.receptionist_id,
            )
        )
        db.session.commit()

        response = self.client.get(
            "/api/v1/history-intakes/" + old_intake_id,
            headers=self.doctor_headers,
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.get_json(), {"error": "history_consent_required"}
        )

    def test_receptionist_cannot_read_clinical_history(self):
        intake_id = self._start_intake().get_json()["intake_id"]
        self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/submit",
            headers=self.receptionist_headers,
        )
        self._grant_history_consent()

        response = self.client.get(
            "/api/v1/history-intakes/" + intake_id,
            headers=self.receptionist_headers,
        )

        self.assertEqual(response.status_code, 403)

    def test_submitted_intake_rejects_more_responses(self):
        intake_id = self._start_intake().get_json()["intake_id"]
        submit = self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/submit",
            headers=self.receptionist_headers,
        )
        response = self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/responses",
            json={
                "category": "chief_complaint",
                "input_mode": "text",
                "original_response": "Headache",
            },
            headers=self.receptionist_headers,
        )

        self.assertEqual(submit.status_code, 200)
        self.assertEqual(response.status_code, 409)

    def test_doctor_cannot_read_an_intake_until_it_is_submitted(self):
        intake_id = self._start_intake().get_json()["intake_id"]
        self._grant_history_consent()

        response = self.client.get(
            "/api/v1/history-intakes/" + intake_id,
            headers=self.doctor_headers,
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.get_json(), {"error": "history_intake_not_submitted"}
        )

    def test_structured_symptom_rejects_out_of_range_severity(self):
        intake_id = self._start_intake().get_json()["intake_id"]

        response = self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/responses",
            json={
                "category": "current_symptom",
                "input_mode": "touch",
                "original_response": "Pain",
                "structured_symptom": {"term": "pain", "severity": 11},
            },
            headers=self.receptionist_headers,
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"error": "invalid_severity"})

    def test_doctor_can_generate_correct_and_verify_extractive_summary(self):
        intake_id = self._start_intake().get_json()["intake_id"]
        self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/responses",
            json={
                "category": "chief_complaint",
                "input_mode": "text",
                "original_response": "Chest pain for two hours",
            },
            headers=self.receptionist_headers,
        )
        self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/submit",
            headers=self.receptionist_headers,
        )

        generated = self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/summary",
            headers=self.doctor_headers,
        )
        corrected = self.client.patch(
            "/api/v1/history-intakes/" + intake_id + "/summary",
            json={
                "corrected_summary": "The patient reports chest pain lasting two hours.",
                "status": "verified",
            },
            headers=self.doctor_headers,
        )
        fetched = self.client.get(
            "/api/v1/history-intakes/" + intake_id + "/summary",
            headers=self.doctor_headers,
        )

        self.assertEqual(generated.status_code, 201)
        self.assertIn("Chest pain for two hours", generated.get_json()["summary_text"])
        self.assertEqual(corrected.status_code, 200)
        self.assertEqual(corrected.get_json()["status"], "verified")
        self.assertEqual(corrected.get_json()["verified_by"], self.doctor_id)
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(
            fetched.get_json()["display_summary"],
            "The patient reports chest pain lasting two hours.",
        )

    def test_summary_requires_submit_and_superseded_access_consent(self):
        old_intake_id = self._start_intake().get_json()["intake_id"]

        unsubmitted = self.client.post(
            "/api/v1/history-intakes/" + old_intake_id + "/summary",
            headers=self.doctor_headers,
        )
        self.assertEqual(unsubmitted.status_code, 409)

        self.client.post(
            "/api/v1/history-intakes/" + old_intake_id + "/submit",
            headers=self.receptionist_headers,
        )
        self._start_intake()
        superseded = self.client.post(
            "/api/v1/history-intakes/" + old_intake_id + "/summary",
            headers=self.doctor_headers,
        )
        self.assertEqual(superseded.status_code, 403)

    def test_warning_sign_evaluation_creates_reviewable_red_alert(self):
        intake_id = self._start_intake().get_json()["intake_id"]
        self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/responses",
            json={
                "category": "current_symptom",
                "input_mode": "text",
                "original_response": "I have severe chest pressure and cannot breathe.",
            },
            headers=self.receptionist_headers,
        )
        submitted = self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/submit",
            headers=self.receptionist_headers,
        )
        evaluated = self.client.post(
            "/api/v1/history-intakes/" + intake_id + "/warning-signs/evaluate",
            headers=self.doctor_headers,
        )

        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(evaluated.status_code, 201)
        self.assertGreaterEqual(evaluated.get_json()["count"], 2)
        alerts = evaluated.get_json()["warning_signs"]
        self.assertTrue(any(alert["severity"] == "red" for alert in alerts))


if __name__ == "__main__":
    unittest.main()

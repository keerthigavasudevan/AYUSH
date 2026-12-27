import unittest
from datetime import date, timedelta

from flask_jwt_extended import create_access_token
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import Patient, RefillNotification, StaffUser


class RefillApiTests(unittest.TestCase):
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
        self.doctor_headers, self.doctor_id = self._staff("doctor", "doctor")
        self.admin_headers, self.admin_id = self._staff("admin", "admin")
        self.receptionist_headers, self.receptionist_id = self._staff(
            "receptionist", "receptionist"
        )
        self.pharmacy_headers, self.pharmacy_id = self._staff("pharmacy", "pharmacy")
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

    def _create_prescription(self, authorized_refills=2):
        response = self.client.post(
            "/api/v1/patients/{}/prescriptions".format(self.patient.id),
            json={
                "medicine_name": "Ayush Tablets",
                "dosage_quantity": 1,
                "dosage_unit": "tablet",
                "frequency_per_day": 1,
                "start_date": (date.today() - timedelta(days=20)).isoformat(),
                "duration_days": 90,
                "prescribed_quantity": 30,
                "authorized_refills": authorized_refills,
            },
            headers=self.doctor_headers,
        )
        self.assertEqual(response.status_code, 201)
        return response.get_json()

    def test_creates_estimated_refill_schedule_and_recalculates_on_missed_dose(self):
        prescription_data = self._create_prescription()
        original_prediction = prescription_data["prediction"]

        adherence = self.client.post(
            "/api/v1/prescriptions/{}/adherence".format(
                prescription_data["prescription_id"]
            ),
            json={
                "recorded_date": (date.today() - timedelta(days=1)).isoformat(),
                "quantity_taken": 0,
            },
            headers=self.receptionist_headers,
        )
        refill_list = self.client.get(
            "/api/v1/patients/{}/refills".format(self.patient.id),
            headers=self.receptionist_headers,
        )

        self.assertEqual(original_prediction["estimated_remaining_quantity"], 10)
        self.assertTrue(original_prediction["is_estimate"])
        self.assertEqual(adherence.status_code, 200)
        self.assertGreater(
            adherence.get_json()["prediction"]["estimated_remaining_quantity"], 10
        )
        self.assertEqual(len(refill_list.get_json()["refills"]), 1)
        self.assertEqual(refill_list.get_json()["refills"][0]["status"], "pending")

    def test_future_start_date_is_included_in_runout_prediction(self):
        future_start = date.today() + timedelta(days=10)
        response = self.client.post(
            "/api/v1/patients/{}/prescriptions".format(self.patient.id),
            json={
                "medicine_name": "Future Medicine",
                "dosage_quantity": 1,
                "dosage_unit": "tablet",
                "frequency_per_day": 1,
                "start_date": future_start.isoformat(),
                "duration_days": 30,
                "prescribed_quantity": 30,
                "authorized_refills": 1,
            },
            headers=self.doctor_headers,
        )

        self.assertEqual(response.status_code, 201)
        prediction = response.get_json()["prediction"]
        self.assertEqual(
            prediction["predicted_runout_date"],
            (future_start + timedelta(days=30)).isoformat(),
        )
        self.assertEqual(
            prediction["scheduled_for"],
            (future_start + timedelta(days=23)).isoformat(),
        )

    def test_expired_prescription_does_not_create_an_authorized_refill(self):
        response = self.client.post(
            "/api/v1/patients/{}/prescriptions".format(self.patient.id),
            json={
                "medicine_name": "Expired Medicine",
                "dosage_quantity": 1,
                "dosage_unit": "tablet",
                "frequency_per_day": 1,
                "start_date": (date.today() - timedelta(days=40)).isoformat(),
                "duration_days": 30,
                "prescribed_quantity": 30,
                "authorized_refills": 1,
            },
            headers=self.doctor_headers,
        )

        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.get_json()["prediction"]["refill_id"])

    def test_prescription_detail_includes_revision_audit(self):
        created = self._create_prescription()
        prescription_id = created["prescription_id"]
        revised = self.client.patch(
            "/api/v1/prescriptions/{}".format(prescription_id),
            json={"frequency_per_day": 2},
            headers=self.doctor_headers,
        )
        details = self.client.get(
            "/api/v1/prescriptions/{}".format(prescription_id),
            headers=self.receptionist_headers,
        )

        self.assertEqual(revised.status_code, 200)
        self.assertEqual(details.status_code, 200)
        detail = details.get_json()
        self.assertEqual(detail["frequency_per_day"], 2)
        self.assertEqual(len(detail["revision_history"]), 1)
        self.assertEqual(
            detail["revision_history"][0]["previous_values"]["frequency_per_day"], 1
        )
        self.assertEqual(
            detail["revision_history"][0]["new_values"]["frequency_per_day"], 2
        )
        self.assertEqual(
            detail["revision_history"][0]["changed_by"], self.doctor_id
        )

    def test_admin_cannot_create_doctor_approved_prescription(self):
        response = self.client.post(
            "/api/v1/patients/{}/prescriptions".format(self.patient.id),
            json={
                "medicine_name": "Ayush Tablets",
                "dosage_quantity": 1,
                "dosage_unit": "tablet",
                "frequency_per_day": 1,
                "start_date": date.today().isoformat(),
                "duration_days": 30,
                "prescribed_quantity": 30,
                "authorized_refills": 0,
            },
            headers=self.admin_headers,
        )

        self.assertEqual(response.status_code, 403)

    def test_pharmacy_requires_confirmation_and_verification_before_processing(self):
        prescription_data = self._create_prescription(authorized_refills=2)
        refill_id = prescription_data["prediction"]["refill_id"]
        blocked = self.client.post(
            "/api/v1/refills/{}/process".format(refill_id),
            headers=self.pharmacy_headers,
        )
        confirmation = self.client.post(
            "/api/v1/refills/{}/confirmation".format(refill_id),
            json={
                "confirmed_by_name": "Asha Sharma",
                "confirmation_type": "patient",
            },
            headers=self.receptionist_headers,
        )
        self.client.put(
            "/api/v1/pharmacy/inventory",
            json={"medicine_name": "Ayush Tablets", "quantity_on_hand": 60},
            headers=self.pharmacy_headers,
        )
        verification = self.client.post(
            "/api/v1/refills/{}/verify-prescription".format(refill_id),
            headers=self.pharmacy_headers,
        )
        processing = self.client.post(
            "/api/v1/refills/{}/process".format(refill_id),
            headers=self.pharmacy_headers,
        )
        shipping = self.client.patch(
            "/api/v1/refills/{}/delivery".format(refill_id),
            json={"status": "shipped", "tracking_number": "TRACK-123"},
            headers=self.pharmacy_headers,
        )
        delivered = self.client.patch(
            "/api/v1/refills/{}/delivery".format(refill_id),
            json={"status": "delivered"},
            headers=self.pharmacy_headers,
        )
        inventory = self.client.get(
            "/api/v1/pharmacy/inventory?medicine_name=Ayush%20Tablets",
            headers=self.doctor_headers,
        )
        patient_refills = self.client.get(
            "/api/v1/patients/{}/refills".format(self.patient.id),
            headers=self.receptionist_headers,
        )

        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(confirmation.status_code, 200)
        self.assertEqual(verification.status_code, 200)
        self.assertEqual(processing.status_code, 200)
        self.assertEqual(processing.get_json()["status"], "processing")
        self.assertEqual(shipping.status_code, 200)
        self.assertEqual(delivered.status_code, 200)
        self.assertEqual(delivered.get_json()["status"], "delivered")
        self.assertEqual(inventory.get_json()["inventory"][0]["quantity_on_hand"], 30)
        self.assertEqual(len(patient_refills.get_json()["refills"]), 2)

    def test_guardian_confirmation_requires_registered_authorized_guardian(self):
        prescription_data = self._create_prescription()
        refill_id = prescription_data["prediction"]["refill_id"]
        denied = self.client.post(
            "/api/v1/refills/{}/confirmation".format(refill_id),
            json={
                "confirmed_by_name": "Uma Sharma",
                "confirmation_type": "guardian",
                "guardian_id": "not-registered",
            },
            headers=self.receptionist_headers,
        )
        guardian = self.client.post(
            "/api/v1/patients/{}/guardians".format(self.patient.id),
            json={"full_name": "Uma Sharma", "relationship": "parent"},
            headers=self.doctor_headers,
        )
        confirmed = self.client.post(
            "/api/v1/refills/{}/confirmation".format(refill_id),
            json={
                "confirmed_by_name": "Uma Sharma",
                "confirmation_type": "guardian",
                "guardian_id": guardian.get_json()["guardian_id"],
            },
            headers=self.receptionist_headers,
        )

        self.assertEqual(denied.status_code, 403)
        self.assertEqual(guardian.status_code, 201)
        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.get_json()["confirmation_type"], "guardian")

    def test_guardian_portal_can_confirm_address_and_create_shipment(self):
        prescription_data = self._create_prescription(authorized_refills=1)
        refill_id = prescription_data["prediction"]["refill_id"]
        guardian = self.client.post(
            "/api/v1/patients/{}/guardians".format(self.patient.id),
            json={
                "full_name": "Uma Sharma",
                "relationship": "parent",
                "portal_username": "uma.guardian",
                "portal_password": "guardian-password-12",
            },
            headers=self.doctor_headers,
        )
        self.assertEqual(guardian.status_code, 201)

        login = self.client.post(
            "/api/v1/auth/guardian/login",
            json={
                "username": "UMA.GUARDIAN",
                "password": "guardian-password-12",
            },
        )
        self.assertEqual(login.status_code, 200)
        guardian_headers = {
            "Authorization": "Bearer " + login.get_json()["access_token"]
        }

        address = self.client.put(
            "/api/v1/guardian/delivery-address",
            json={
                "recipient_name": "Uma Sharma",
                "line1": "12 Care Street",
                "city": "Hyderabad",
                "state": "Telangana",
                "postal_code": "500001",
                "country": "India",
            },
            headers=guardian_headers,
        )
        confirmed = self.client.post(
            "/api/v1/guardian/refills/{}/confirmation".format(refill_id),
            headers=guardian_headers,
        )
        self.assertEqual(address.status_code, 200)
        self.assertEqual(confirmed.status_code, 200)

        self.client.put(
            "/api/v1/pharmacy/inventory",
            json={"medicine_name": "Ayush Tablets", "quantity_on_hand": 60},
            headers=self.pharmacy_headers,
        )
        verified = self.client.post(
            "/api/v1/refills/{}/verify-prescription".format(refill_id),
            headers=self.pharmacy_headers,
        )
        processing = self.client.post(
            "/api/v1/refills/{}/process".format(refill_id),
            headers=self.pharmacy_headers,
        )
        shipment = self.client.post(
            "/api/v1/refills/{}/shipment".format(refill_id),
            headers=self.pharmacy_headers,
        )
        delivered = self.client.patch(
            "/api/v1/shipments/{}".format(shipment.get_json()["shipment_id"]),
            json={"status": "delivered"},
            headers=self.pharmacy_headers,
        )

        self.assertEqual(verified.status_code, 200)
        self.assertEqual(processing.status_code, 200)
        self.assertEqual(shipment.status_code, 201)
        self.assertTrue(shipment.get_json()["tracking_number"].startswith("SIM-"))
        self.assertEqual(delivered.status_code, 200)
        self.assertEqual(delivered.get_json()["status"], "delivered")

    def test_console_notification_command_delivers_due_outbox_events(self):
        prescription_data = self._create_prescription()
        self.assertIsNotNone(prescription_data["prediction"]["refill_id"])
        notification = RefillNotification.query.first()
        notification.deliver_after = date.today()
        db.session.commit()
        runner = self.app.test_cli_runner()
        result = runner.invoke(args=["deliver-refill-notifications"])

        self.assertEqual(result.exit_code, 0)
        self.assertIn("Refill notifications delivered: 1", result.output)


if __name__ == "__main__":
    unittest.main()

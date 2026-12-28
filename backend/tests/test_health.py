import unittest

from app import create_app


class HealthEndpointTests(unittest.TestCase):
    def setUp(self):
        app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                "JWT_SECRET_KEY": "unit-test-key-that-is-at-least-32-bytes",
            }
        )
        self.client = app.test_client()

    def test_health_returns_liveness_status(self):
        response = self.client.get("/api/v1/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})

    def test_allowed_frontend_origin_passes_cors_preflight(self):
        response = self.client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://localhost:5500",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "http://localhost:5500")
        self.assertIn("POST", response.headers["Access-Control-Allow-Methods"])
        self.assertIn("Content-Type", response.headers["Access-Control-Allow-Headers"])

    def test_application_requires_an_explicit_database_url(self):
        with self.assertRaisesRegex(RuntimeError, "DATABASE_URL is required"):
            create_app(
                {
                    "SQLALCHEMY_DATABASE_URI": None,
                    "JWT_SECRET_KEY": "unit-test-key-that-is-at-least-32-bytes",
                }
            )

    def test_application_requires_a_private_jwt_signing_key(self):
        with self.assertRaisesRegex(RuntimeError, "JWT_SECRET_KEY"):
            create_app(
                {
                    "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                    "JWT_SECRET_KEY": "too-short",
                }
            )


if __name__ == "__main__":
    unittest.main()

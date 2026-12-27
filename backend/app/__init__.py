from flask import Flask, request

from app.config import Config
from app.extensions import db, jwt, migrate


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError(
            "DATABASE_URL is required. Configure a MySQL connection string "
            "before starting the backend."
        )
    jwt_secret = app.config.get("JWT_SECRET_KEY")
    if not isinstance(jwt_secret, str) or len(jwt_secret) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY must contain at least 32 characters. Configure a "
            "private signing key before starting the backend."
        )

    db.init_app(app)
    jwt.init_app(app)
    from app.api import api_blueprint

    migrate.init_app(app, db)
    app.register_blueprint(api_blueprint, url_prefix="/api/v1")
    from app.cli import register_cli_commands

    register_cli_commands(app)

    allowed_origins = {
        origin.strip().rstrip("/")
        for origin in app.config["CORS_ALLOWED_ORIGINS"].split(",")
        if origin.strip()
    }

    @app.after_request
    def add_cors_headers(response):
        origin = request.headers.get("Origin")
        if origin in allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Methods"] = (
                "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            )
            response.headers["Access-Control-Allow-Headers"] = (
                "Authorization, Content-Type"
            )
            response.headers.add("Vary", "Origin")
        return response

    return app

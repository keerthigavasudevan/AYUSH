import os
from pathlib import Path

from flask import Flask, abort, send_from_directory

from app.config import Config
from app.extensions import db, jwt, migrate


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    database_uri = app.config.get("SQLALCHEMY_DATABASE_URI")
    if not database_uri:
        raise RuntimeError(
            "DATABASE_URL is required. Configure a database connection string "
            "before starting the backend."
        )
    if database_uri.startswith("sqlite:///") and database_uri != "sqlite:///:memory:":
        relative_path = database_uri[len("sqlite:///") :]
        if not os.path.isabs(relative_path):
            Path(app.instance_path).mkdir(parents=True, exist_ok=True)
            database_path = Path(app.instance_path) / relative_path
            app.config["SQLALCHEMY_DATABASE_URI"] = (
                "sqlite:///" + database_path.as_posix()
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

    frontend_root = Path(__file__).resolve().parents[1]
    frontend_files = {
        "index.html",
        "login.html",
        "patient-dashboard.html",
        "patient-profile.html",
        "doctor-dashboard.html",
        "staff-dashboard.html",
    }
    frontend_dirs = ("css", "js", "images")

    def serve_frontend(filename):
        if filename not in frontend_files and not filename.startswith(
            tuple(directory + "/" for directory in frontend_dirs)
        ):
            abort(404)
        return send_from_directory(frontend_root, filename)

    app.add_url_rule(
        "/",
        "frontend_index",
        lambda: send_from_directory(frontend_root, "index.html"),
    )
    app.add_url_rule(
        "/<path:filename>",
        "frontend_file",
        serve_frontend,
    )
    return app

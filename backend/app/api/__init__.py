from flask import Blueprint

from app.api.auth import auth_blueprint
from app.api.health import health_blueprint
from app.api.history import history_blueprint
from app.api.patients import patients_blueprint
from app.api.refills import refills_blueprint
from app.api.records import records_blueprint
from app.api.patient_portal import patient_portal_blueprint

api_blueprint = Blueprint("api", __name__)
api_blueprint.register_blueprint(health_blueprint)
api_blueprint.register_blueprint(auth_blueprint)
api_blueprint.register_blueprint(patients_blueprint)
api_blueprint.register_blueprint(history_blueprint)
api_blueprint.register_blueprint(refills_blueprint)
api_blueprint.register_blueprint(records_blueprint)
api_blueprint.register_blueprint(patient_portal_blueprint)

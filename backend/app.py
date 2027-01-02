from flask import Flask, jsonify
from flask_cors import CORS

from auth import auth_bp
from doctor import doctor_bp
from history import history_bp
from intake import intake_bp

app = Flask(__name__)
CORS(app, origins=["http://127.0.0.1:5500", "http://localhost:5500"])
for blueprint in (auth_bp, history_bp, doctor_bp, intake_bp):
    app.register_blueprint(blueprint)


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "message": "AYUSH backend is running"})


if __name__ == "__main__":
    app.run(debug=True, port=5001)

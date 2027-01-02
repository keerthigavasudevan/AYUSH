from flask import Flask, jsonify
from flask_cors import CORS

from auth import auth_bp
from doctor import doctor_bp
from history import history_bp

app = Flask(__name__)
CORS(app, origins=["http://127.0.0.1:5500", "http://localhost:5500"])
app.register_blueprint(auth_bp)
app.register_blueprint(history_bp)
app.register_blueprint(doctor_bp)


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "message": "AYUSH backend is running"})


if __name__ == "__main__":
    app.run(debug=True, port=5001)

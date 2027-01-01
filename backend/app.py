from flask import Flask, jsonify

app = Flask(__name__)


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "message": "AYUSH backend is running"})


if __name__ == "__main__":
        app.run(debug=True, port=5001)
from flask import Blueprint, jsonify, request
from supabase_auth.errors import AuthError

from supabase_client import supabase

history_bp = Blueprint("history", __name__)

# Form field name : database column name
FIELDS = {
    "dob": "dob", "gender": "gender", "bloodGroup": "blood_group",
    "address": "address", "conditions": "conditions", "allergies": "allergies",
    "surgeries": "surgeries", "medications": "medications",
    "emergencyName": "emergency_name", "emergencyMobile": "emergency_mobile",
}


@history_bp.route("/api/history", methods=["POST"])
def save_history():
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    try:
        user = supabase.auth.get_user(token).user if token else None
    except AuthError:
        user = None
    if not user:
        return jsonify({"message": "Please login again"}), 401

    me = supabase.table("profiles").select("role").eq("id", user.id).execute().data
    if not me or me[0]["role"] != "patient":
        return jsonify({"message": "Only patients can save history"}), 403

    data = request.get_json(silent=True) or {}
    if not data.get("fullName") or not data.get("dob") or not data.get("gender"):
        return jsonify({"message": "Name, date of birth and gender are required"}), 400

    row = {column: data.get(field) for field, column in FIELDS.items()}
    row["patient_id"] = user.id
    row["updated_at"] = "now()"

    # MVP: assign the first doctor
    doctors = supabase.table("profiles").select("id").eq("role", "doctor").limit(1).execute().data
    row["doctor_id"] = doctors[0]["id"] if doctors else None

    supabase.table("medical_history").upsert(row).execute()
    supabase.table("profiles").update({"full_name": data["fullName"]}).eq("id", user.id).execute()
    return jsonify({"message": "History saved"})
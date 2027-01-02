from flask import Blueprint, jsonify, request
from supabase_auth.errors import AuthError

from supabase_client import supabase

doctor_bp = Blueprint("doctor", __name__)


@doctor_bp.route("/api/doctor/patient")
def latest_patient():
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    try:
        user = supabase.auth.get_user(token).user if token else None
    except AuthError:
        user = None
    if not user:
        return jsonify({"message": "Please login again"}), 401

    me = supabase.table("profiles").select("role").eq("id", user.id).execute().data
    if not me or me[0]["role"] != "doctor":
        return jsonify({"message": "Doctors only"}), 403

    rows = (supabase.table("medical_history").select("*").eq("doctor_id", user.id)
            .order("updated_at", desc=True).limit(1).execute().data)
    if not rows:
        return jsonify({"patient": None})

    patient = rows[0]
    profile = supabase.table("profiles").select("full_name, username").eq("id", patient["patient_id"]).execute().data[0]
    patient.update(profile)

    patient["summary"] = (
        f"{profile['full_name']} ({patient['gender']}). "
        f"Conditions: {patient['conditions'] or 'not provided'}. "
        f"Allergies: {patient['allergies'] or 'not provided'}. "
        f"Past surgeries: {patient['surgeries'] or 'not provided'}. "
        f"Current medicines: {patient['medications'] or 'not provided'}."
    )
    return jsonify({"patient": patient})

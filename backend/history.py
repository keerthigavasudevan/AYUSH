from flask import Blueprint, jsonify, request

from intake import current_user
from supabase_client import supabase

history_bp = Blueprint("history", __name__)
FIELDS = {"dob": "dob", "gender": "gender", "bloodGroup": "blood_group", "address": "address",
          "conditions": "conditions", "allergies": "allergies", "surgeries": "surgeries",
          "medications": "medications", "emergencyName": "emergency_name",
          "emergencyMobile": "emergency_mobile"}


def save(patient_id, row):
    row.update({"patient_id": patient_id, "updated_at": "now()"})
    doctors = supabase.table("profiles").select("id").eq("role", "doctor").limit(1).execute().data
    row["doctor_id"] = doctors[0]["id"] if doctors else None
    supabase.table("medical_history").upsert(row).execute()


@history_bp.route("/api/history", methods=["GET", "POST", "PATCH"])
def history():
    user = current_user("patient")
    if not user:
        return jsonify({"message": "Please login as patient"}), 401
    data = request.get_json(silent=True) or {}
    if request.method == "POST":
        if not data.get("fullName") or not data.get("dob") or not data.get("gender"):
            return jsonify({"message": "Name, date of birth and gender are required"}), 400
        save(user.id, {column: data.get(field) or None for field, column in FIELDS.items()})
        supabase.table("profiles").update({"full_name": data["fullName"]}).eq("id", user.id).execute()
    if request.method == "PATCH":
        # Voice answers: change only the fields that were sent
        row = {column: str(data[field])[:500] for field, column in FIELDS.items()
               if field in data and field not in ("dob", "gender")}
        if not row:
            return jsonify({"message": "Nothing to save"}), 400
        save(user.id, row)
    rows = supabase.table("medical_history").select("*").eq("patient_id", user.id).execute().data
    saved = rows[0] if rows else {}
    return jsonify({"message": "History saved",
                    "history": {field: saved.get(column) for field, column in FIELDS.items()}})

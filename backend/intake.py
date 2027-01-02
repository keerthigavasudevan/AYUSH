from flask import Blueprint, jsonify, request
from supabase_auth.errors import AuthError

from supabase_client import supabase

intake_bp = Blueprint("intake", __name__)


def current_user(role):
    token = request.headers.get("Authorization", "").removeprefix("Bearer ")
    try:
        user = supabase.auth.get_user(token).user if token else None
    except AuthError:
        user = None
    if not user:
        return None
    rows = supabase.table("profiles").select("role").eq("id", user.id).execute().data
    return user if rows and rows[0]["role"] == role else None


@intake_bp.route("/api/intake", methods=["POST"])
def save_intake():
    user = current_user("patient")
    if not user:
        return jsonify({"message": "Please login as patient"}), 401
    data = request.get_json(silent=True) or {}
    answers = data.get("answers")
    if not isinstance(answers, list) or not answers or len(answers) > 50:
        return jsonify({"message": "No answers received"}), 400
    supabase.table("voice_intakes").insert(
        {"patient_id": user.id, "answers": answers, "urgent": data.get("urgent") is True}
    ).execute()
    return jsonify({"message": "Answers saved"}), 201


@intake_bp.route("/api/staff/alerts")
def alerts():
    if not current_user("staff"):
        return jsonify({"message": "Please login as staff"}), 401
    rows = (supabase.table("voice_intakes").select("id, patient_id, answers, created_at")
            .eq("urgent", True).is_("seen_at", "null").order("created_at").execute().data)
    for row in rows:
        profile = (supabase.table("profiles").select("full_name, username")
                   .eq("id", row.pop("patient_id")).execute().data[0])
        row.update(profile)
    return jsonify({"alerts": rows})


@intake_bp.route("/api/staff/alerts/<int:alert_id>/seen", methods=["POST"])
def mark_seen(alert_id):
    if not current_user("staff"):
        return jsonify({"message": "Please login as staff"}), 401
    supabase.table("voice_intakes").update({"seen_at": "now()"}).eq("id", alert_id).execute()
    return jsonify({"message": "Marked as attended"})

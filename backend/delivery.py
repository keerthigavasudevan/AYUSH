from datetime import date

from flask import Blueprint, jsonify

from intake import current_user
from supabase_client import supabase

delivery_bp = Blueprint("delivery", __name__)


@delivery_bp.route("/api/staff/deliveries")
def deliveries():
    if not current_user("staff"):
        return jsonify({"message": "Please login as staff"}), 401
    rows = (supabase.table("medicines").select("id, patient_id, name").eq("delivery", True)
            .lte("next_delivery", date.today().isoformat()).execute().data)
    for row in rows:
        pid = row.pop("patient_id")
        row.update(supabase.table("profiles").select("full_name, username").eq("id", pid).execute().data[0])
        history = supabase.table("medical_history").select("address").eq("patient_id", pid).execute().data
        row["address"] = (history[0]["address"] if history else "") or "Address not added"
    return jsonify({"deliveries": rows})


@delivery_bp.route("/api/staff/deliveries/<int:medicine_id>/sent", methods=["POST"])
def sent(medicine_id):
    if not current_user("staff"):
        return jsonify({"message": "Please login as staff"}), 401
    row = (supabase.table("medicines").select("tablets, per_day, pack")
           .eq("id", medicine_id).execute().data[0])
    total = (row["tablets"] or 0) + (row["pack"] or 30)
    supabase.table("medicines").update(
        {"tablets": total, "next_delivery": "2999-01-01"}).eq("id", medicine_id).execute()
    return jsonify({"message": f"Marked as sent. Patient now has {total} tablets"})

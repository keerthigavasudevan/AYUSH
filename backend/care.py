import uuid
from datetime import date, timedelta

from flask import Blueprint, jsonify, request

from intake import current_user
from supabase_client import supabase

care_bp = Blueprint("care", __name__)
TYPES = {"image/jpeg": "jpg", "image/png": "png", "application/pdf": "pdf"}
ENGLISH = [("என்ன பிரச்சனை", "Complaint"), ("ஒத்துக்காதா", "Drug allergy"), ("ஆபரேஷன்", "Past surgery"),
           ("வேற ஏதாவது", "Other"), ("அளவு", "Last BP reading"), ("நெஞ்சு ரொம்ப", "Fast heartbeat"),
           ("நெஞ்சு வலி", "Chest pain"), ("மூச்சு", "Breathing difficulty"), ("தலை ரொம்ப", "Severe headache"),
           ("தலை சுத்தல்", "Dizziness"), ("பார்வை", "Blurred vision"), ("மரத்து", "One-sided numbness / speech difficulty"),
           ("பேதி", "Vomiting / diarrhoea"), ("வாந்தி", "Vomiting / confusion"), ("குளிர்", "Fever / chills"),
           ("இருமல்", "Cough / cold"), ("குழப்பமா", "Confusion"), ("யூரின் போகவே", "No urine today"),
           ("மாத்திரை", "Taking medicine"), ("நாளா", "Duration"), ("தலைவலி", "Headache duration"),
           ("எங்க infection", "Infection site"), ("எந்த இடத்துல", "Pain location"),
           ("எந்த மூட்டு", "Painful joint"), ("நடக்க", "Difficulty walking")]


def english(item):
    label = next((en for ta, en in ENGLISH if ta in item["question"]), item["question"])
    answer = {"ஆமா": "Yes", "இல்ல": "No"}.get(item["answer"], item["answer"])
    return f"{label}: {answer}"


def due_date(tablets, per_day):
    # Due today when 3 days or less are left, otherwise not due
    return date.today().isoformat() if tablets <= per_day * 3 else "2999-01-01"


def medicine_list(patient_id):
    rows = (supabase.table("medicines").select("id, name, time, delivery, tablets, per_day")
            .eq("patient_id", patient_id).order("time").execute().data)
    return jsonify({"medicines": rows})


@care_bp.route("/api/medicines", methods=["GET", "POST"])
def medicines():
    user = current_user("patient")
    if not user:
        return jsonify({"message": "Please login as patient"}), 401
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        try:
            tablets, per_day = int(data.get("tablets")), int(data.get("perDay"))
        except (TypeError, ValueError):
            return jsonify({"message": "Enter tablet count and tablets per day"}), 400
        if not data.get("name") or not data.get("time") or not (0 < per_day <= 20 and 0 < tablets <= 1000):
            return jsonify({"message": "Check name, time and tablet numbers"}), 400
        supabase.table("medicines").insert({"patient_id": user.id, "name": data["name"],
            "time": data["time"], "delivery": data.get("delivery") is True, "tablets": tablets,
            "per_day": per_day, "pack": tablets, "next_delivery": due_date(tablets, per_day)}).execute()
    return medicine_list(user.id)


@care_bp.route("/api/medicines/<int:medicine_id>/taken", methods=["POST"])
def taken(medicine_id):
    user = current_user("patient")
    if not user:
        return jsonify({"message": "Please login as patient"}), 401
    rows = (supabase.table("medicines").select("tablets, per_day")
            .eq("id", medicine_id).eq("patient_id", user.id).execute().data)
    if not rows or not rows[0]["tablets"]:
        return jsonify({"message": "No tablets left to count"}), 400
    left = rows[0]["tablets"] - 1
    supabase.table("medicines").update(
        {"tablets": left, "next_delivery": due_date(left, rows[0]["per_day"])}).eq("id", medicine_id).execute()
    return medicine_list(user.id)


@care_bp.route("/api/reports", methods=["POST"])
def upload_report():
    user = current_user("patient")
    if not user:
        return jsonify({"message": "Please login as patient"}), 401
    if (request.content_length or 0) > 5_000_000:
        return jsonify({"message": "File must be under 5 MB"}), 413
    file = request.files.get("file")
    if not file or file.mimetype not in TYPES:
        return jsonify({"message": "Choose a JPG, PNG or PDF"}), 400
    path = f"{user.id}/{uuid.uuid4().hex}.{TYPES[file.mimetype]}"
    supabase.storage.from_("reports").upload(path, file.read(), {"content-type": file.mimetype})
    return jsonify({"message": "Report uploaded"})


@care_bp.route("/api/doctor/extra")
def doctor_extra():
    user = current_user("doctor")
    if not user:
        return jsonify({"message": "Please login as doctor"}), 401
    rows = (supabase.table("medical_history").select("patient_id").eq("doctor_id", user.id)
            .order("updated_at", desc=True).limit(1).execute().data)
    if not rows:
        return jsonify({"voice": [], "medicines": [], "reports": []})
    pid = rows[0]["patient_id"]
    intake = (supabase.table("voice_intakes").select("answers").eq("patient_id", pid)
              .order("created_at", desc=True).limit(1).execute().data)
    meds = supabase.table("medicines").select("name, time, delivery").eq("patient_id", pid).execute().data
    bucket = supabase.storage.from_("reports")
    links = [bucket.create_signed_url(f"{pid}/{f['name']}", 600)["signedURL"] for f in bucket.list(pid)]
    voice = [english(a) for a in intake[0]["answers"]] if intake else []
    return jsonify({"voice": voice, "medicines": meds, "reports": links})

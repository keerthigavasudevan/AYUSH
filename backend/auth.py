import os

from flask import Blueprint, jsonify, request
from supabase import create_client
from supabase_auth.errors import AuthApiError

from supabase_client import supabase

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    role = data.get("role")

    if not username or not password or not role:
        return jsonify({"message": "Fill all fields"}), 400

    # Login-ku thani client, so main connection maaraadhu
    login_client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])
    try:
        result = login_client.auth.sign_in_with_password(
            {"email": f"{username}@ayush.example", "password": password}
        )
    except AuthApiError:
        return jsonify({"message": "Wrong username or password"}), 401

    rows = supabase.table("profiles").select("full_name, role").eq("id", result.user.id).execute().data
    if not rows or rows[0]["role"] != role:
        return jsonify({"message": "Wrong role for this account"}), 403

    return jsonify({
        "message": "Login successful",
        "role": rows[0]["role"],
        "full_name": rows[0]["full_name"],
        "token": result.session.access_token,
    })
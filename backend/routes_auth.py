"""Authentication, profile, and appearance/theme settings routes."""
import re
from flask import Blueprint, g, jsonify, request

from auth import create_token, hash_password, login_required, verify_password
from db import get_connection

auth_bp = Blueprint("auth", __name__)


@auth_bp.post("/api/auth/register")
def register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    full_name = (data.get("full_name") or "").strip()

    if not re.match(r"^[A-Za-z0-9_.-]{3,32}$", username):
        return jsonify({"error": "Username must be 3-32 characters (letters, numbers, _.-)."}), 400
    if "@" not in email or "." not in email:
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters long."}), 400

    conn = get_connection()
    try:
        exists = conn.execute(
            "SELECT id FROM users WHERE lower(username) = lower(?) OR lower(email) = lower(?)",
            (username, email),
        ).fetchone()
        if exists:
            return jsonify({"error": "Username or email is already registered."}), 409

        cur = conn.execute(
            """
            INSERT INTO users (username, email, password_hash, full_name, role)
            VALUES (?, ?, ?, ?, 'member')
            """,
            (username, email, hash_password(password), full_name or username),
        )
        user_id = cur.lastrowid
        conn.execute("INSERT INTO user_settings (user_id, theme) VALUES (?, 'dark')", (user_id,))
        conn.commit()
        token = create_token(user_id, "member")
        user_row = conn.execute(
            """
            SELECT u.id, u.username, u.email, u.full_name, u.bio, u.role,
                   u.expert_verified, u.expert_credentials, u.expert_specialization, u.created_at,
                   s.theme, s.notifications_enabled, s.reminder_email_enabled,
                   s.profile_public, s.share_photos_community
            FROM users u LEFT JOIN user_settings s ON s.user_id = u.id WHERE u.id = ?
            """,
            (user_id,),
        ).fetchone()
        return jsonify({"token": token, "user": dict(user_row)}), 201
    finally:
        conn.close()


@auth_bp.post("/api/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    identifier = (data.get("identifier") or data.get("email") or data.get("username") or "").strip()
    password = data.get("password") or ""

    if not identifier or not password:
        return jsonify({"error": "Email/username and password are required."}), 400

    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE lower(email) = lower(?) OR lower(username) = lower(?)",
            (identifier, identifier),
        ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return jsonify({"error": "Invalid credentials."}), 401

        token = create_token(row["id"], row["role"])
        user_row = conn.execute(
            """
            SELECT u.id, u.username, u.email, u.full_name, u.bio, u.role,
                   u.expert_verified, u.expert_credentials, u.expert_specialization, u.created_at,
                   s.theme, s.notifications_enabled, s.reminder_email_enabled,
                   s.profile_public, s.share_photos_community
            FROM users u LEFT JOIN user_settings s ON s.user_id = u.id WHERE u.id = ?
            """,
            (row["id"],),
        ).fetchone()
        return jsonify({"token": token, "user": dict(user_row)})
    finally:
        conn.close()


@auth_bp.get("/api/auth/me")
@login_required
def me():
    return jsonify({"user": g.current_user})


@auth_bp.put("/api/profile")
@login_required
def update_profile():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()[:80]
    bio = (data.get("bio") or "").strip()[:400]

    conn = get_connection()
    try:
        conn.execute(
            "UPDATE users SET full_name = ?, bio = ? WHERE id = ?",
            (full_name, bio, g.current_user["id"]),
        )
        conn.commit()
        updated = conn.execute(
            """
            SELECT u.id, u.username, u.email, u.full_name, u.bio, u.role,
                   u.expert_verified, u.expert_credentials, u.expert_specialization, u.created_at,
                   s.theme, s.notifications_enabled, s.reminder_email_enabled,
                   s.profile_public, s.share_photos_community
            FROM users u LEFT JOIN user_settings s ON s.user_id = u.id WHERE u.id = ?
            """,
            (g.current_user["id"],),
        ).fetchone()
        return jsonify({"user": dict(updated)})
    finally:
        conn.close()


@auth_bp.put("/api/settings")
@login_required
def update_settings():
    data = request.get_json(silent=True) or {}
    theme = data.get("theme", g.current_user.get("theme", "dark"))
    if theme not in ("dark", "light", "system"):
        return jsonify({"error": "Theme must be 'dark', 'light', or 'system'."}), 400

    notif = 1 if data.get("notifications_enabled", g.current_user.get("notifications_enabled", 1)) else 0
    rem_email = 1 if data.get("reminder_email_enabled", g.current_user.get("reminder_email_enabled", 0)) else 0
    prof_pub = 1 if data.get("profile_public", g.current_user.get("profile_public", 1)) else 0
    share_comm = 1 if data.get("share_photos_community", g.current_user.get("share_photos_community", 1)) else 0

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO user_settings (
                user_id, theme, notifications_enabled, reminder_email_enabled,
                profile_public, share_photos_community, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(user_id) DO UPDATE SET
                theme = excluded.theme,
                notifications_enabled = excluded.notifications_enabled,
                reminder_email_enabled = excluded.reminder_email_enabled,
                profile_public = excluded.profile_public,
                share_photos_community = excluded.share_photos_community,
                updated_at = datetime('now')
            """,
            (g.current_user["id"], theme, notif, rem_email, prof_pub, share_comm),
        )
        conn.commit()
        return jsonify(
            {
                "settings": {
                    "theme": theme,
                    "notifications_enabled": bool(notif),
                    "reminder_email_enabled": bool(rem_email),
                    "profile_public": bool(prof_pub),
                    "share_photos_community": bool(share_comm),
                }
            }
        )
    finally:
        conn.close()

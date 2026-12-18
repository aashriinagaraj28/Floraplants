"""Authentication, password hashing, and HMAC-signed session tokens."""
import base64
import hashlib
import hmac
import json
import time
from functools import wraps
from typing import Any, Dict, Optional
from flask import g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import get_connection

TOKEN_TTL_SECONDS = 60 * 60 * 24 * 14  # 14 days


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, password)


def create_token(user_id: int, role: str) -> str:
    payload = {"uid": user_id, "role": role, "exp": int(time.time()) + TOKEN_TTL_SECONDS}
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    sig = hmac.new(Config.SECRET_KEY.encode(), raw.encode(), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        raw, sig = token.split(".", 1)
        expected = hmac.new(Config.SECRET_KEY.encode(), raw.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        padded = raw + "=" * (-len(raw) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode()).decode())
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def get_current_user() -> Optional[Dict[str, Any]]:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth[7:].strip()
    payload = decode_token(token)
    if not payload:
        return None
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT u.id, u.username, u.email, u.full_name, u.bio, u.role,
                   u.expert_verified, u.expert_credentials, u.expert_specialization, u.created_at,
                   s.theme, s.notifications_enabled, s.reminder_email_enabled,
                   s.profile_public, s.share_photos_community
            FROM users u
            LEFT JOIN user_settings s ON s.user_id = u.id
            WHERE u.id = ?
            """,
            (payload["uid"],),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required."}), 401
        g.current_user = user
        return fn(*args, **kwargs)

    return wrapper

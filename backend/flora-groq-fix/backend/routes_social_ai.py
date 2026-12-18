"""Routes for Features 7 (Community), 8 (AI Botanist), 12 (Expert Assistance), and Dashboard/Health."""
import json
from flask import Blueprint, g, jsonify, request

from auth import login_required
from db import get_connection
from services.ai_vision_service import AIVisionService
from services.plant_validation_service import PlantValidationService
from utils import safe_json_loads, save_uploaded_image, upload_url_for

social_ai_bp = Blueprint("social_ai", __name__)


# --- DASHBOARD & HEALTH ---
@social_ai_bp.get("/api/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "ai": AIVisionService.configuration_status(),
        }
    )


@social_ai_bp.get("/api/dashboard")
@login_required
def dashboard():
    uid = g.current_user["id"]
    conn = get_connection()
    try:
        saved_count = conn.execute("SELECT COUNT(*) FROM saved_plants WHERE user_id = ?", (uid,)).fetchone()[0]
        scans_count = conn.execute("SELECT COUNT(*) FROM plant_identifications WHERE user_id = ?", (uid,)).fetchone()[0]
        pending_reminders = conn.execute(
            "SELECT COUNT(*) FROM care_reminders WHERE user_id = ? AND status IN ('pending', 'postponed')",
            (uid,),
        ).fetchone()[0]
        journal_count = conn.execute("SELECT COUNT(*) FROM journal_entries WHERE user_id = ?", (uid,)).fetchone()[0]
        diagnoses_count = conn.execute("SELECT COUNT(*) FROM disease_diagnoses WHERE user_id = ?", (uid,)).fetchone()[0]
        upcoming = conn.execute(
            """
            SELECT r.*, sp.nickname, pi.common_name
            FROM care_reminders r
            JOIN saved_plants sp ON sp.id = r.saved_plant_id
            JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE r.user_id = ? AND r.status IN ('pending', 'postponed')
            ORDER BY r.due_at ASC LIMIT 5
            """,
            (uid,),
        ).fetchall()
        recent_plants = conn.execute(
            """
            SELECT sp.id AS saved_plant_id, sp.nickname, pi.common_name, pi.scientific_name, pi.image_path, pi.usda_verified
            FROM saved_plants sp
            JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE sp.user_id = ?
            ORDER BY sp.id DESC LIMIT 4
            """,
            (uid,),
        ).fetchall()
        members = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        all_plants = conn.execute(
            "SELECT sp.id, sp.nickname, pi.common_name, pi.scientific_name FROM saved_plants sp "
            "JOIN plant_identifications pi ON pi.id = sp.identification_id WHERE sp.user_id = ?", (uid,)
        ).fetchall()
        latest = conn.execute(
            "SELECT possible_condition FROM disease_diagnoses WHERE id IN (SELECT MAX(id) FROM disease_diagnoses "
            "WHERE user_id = ? AND saved_plant_id IN (SELECT id FROM saved_plants WHERE user_id = ?) "
            "AND diagnosis_certainty = 'possible' GROUP BY saved_plant_id)", (uid, uid)
        ).fetchall()
        clear = sum(1 for r in latest if (r[0] or "").strip().lower() in ("", "null", "none", "healthy"))
        return jsonify(
            {
                "all_plants": [dict(r) for r in all_plants],
                "stats": {
                    "community_members": members,
                    "healthy_percent": round(100 * clear / len(latest)) if latest else None,
                    "saved_plants": saved_count,
                    "total_scans": scans_count,
                    "pending_reminders": pending_reminders,
                    "journal_entries": journal_count,
                    "disease_diagnoses": diagnoses_count,
                },
                "upcoming_reminders": [dict(r) for r in upcoming],
                "recent_plants": [dict(r) for r in recent_plants],
                "ai_status": AIVisionService.configuration_status(),
            }
        )
    finally:
        conn.close()


# --- FEATURE 7: PLANT COMMUNITY ---
@social_ai_bp.get("/api/community/posts")
@login_required
def list_community_posts():
    q = (request.args.get("q") or "").strip()
    tab = request.args.get("tab", "all")  # all | trending | unanswered
    group_id = request.args.get("group_id", type=int)

    conn = get_connection()
    try:
        sql = """
            SELECT cp.*, u.username, u.full_name, u.role, u.expert_verified,
                   cg.name AS group_name,
                   (SELECT COUNT(*) FROM community_likes cl WHERE cl.post_id = cp.id) AS likes_count,
                   (SELECT COUNT(*) FROM community_comments cc WHERE cc.post_id = cp.id) AS comments_count,
                   EXISTS(SELECT 1 FROM community_likes cl2 WHERE cl2.post_id = cp.id AND cl2.user_id = ?) AS liked_by_me
            FROM community_posts cp
            JOIN users u ON u.id = cp.user_id
            LEFT JOIN community_groups cg ON cg.id = cp.group_id
            WHERE 1=1
        """
        params = [g.current_user["id"]]
        if q:
            sql += " AND (cp.title LIKE ? OR cp.body LIKE ? OR u.username LIKE ?)"
            like_q = f"%{q}%"
            params.extend([like_q, like_q, like_q])
        if group_id:
            sql += " AND cp.group_id = ?"
            params.append(group_id)
        if tab == "unanswered":
            sql += " AND cp.post_type = 'question' AND cp.is_answered = 0"
        if tab == "trending":
            sql += " ORDER BY (likes_count * 2 + comments_count) DESC, cp.id DESC"
        else:
            sql += " ORDER BY cp.id DESC"

        posts = [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]
        for p in posts:
            comments = conn.execute(
                """
                SELECT cc.*, u.username, u.full_name
                FROM community_comments cc
                JOIN users u ON u.id = cc.user_id
                WHERE cc.post_id = ?
                ORDER BY cc.id ASC
                """,
                (p["id"],),
            ).fetchall()
            p["comments"] = [dict(c) for c in comments]
        return jsonify({"posts": posts})
    finally:
        conn.close()


@social_ai_bp.post("/api/community/posts")
@login_required
def create_community_post():
    title = (request.form.get("title") or "").strip()
    body = (request.form.get("body") or "").strip()
    post_type = request.form.get("post_type", "discussion")
    group_id = request.form.get("group_id", type=int)

    if not title or not body:
        return jsonify({"error": "Post title and content are required."}), 400
    if post_type not in ("discussion", "question", "showcase"):
        return jsonify({"error": "Invalid post_type."}), 400

    image_url = ""
    upload_file = request.files.get("image") or request.files.get("photo")
    if upload_file and upload_file.filename:
        saved_path = save_uploaded_image(upload_file, subdir="community")
        if saved_path:
            # Plant authenticity validation required for botanical photos
            val = PlantValidationService.validate_and_identify(saved_path, require_identification=False)
            if not val.get("valid"):
                return jsonify({"valid": False, "status": val["status"], "message": val["message"]}), 422
            image_url = upload_url_for(saved_path)

    conn = get_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO community_posts (user_id, group_id, title, body, post_type, image_path)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (g.current_user["id"], group_id, title, body, post_type, image_url),
        )
        post_id = cur.lastrowid
        conn.commit()
        return jsonify({"id": post_id, "image_url": image_url}), 201
    finally:
        conn.close()


@social_ai_bp.post("/api/community/posts/<int:post_id>/like")
@login_required
def toggle_like(post_id: int):
    uid = g.current_user["id"]
    conn = get_connection()
    try:
        exists = conn.execute(
            "SELECT 1 FROM community_likes WHERE post_id = ? AND user_id = ?",
            (post_id, uid),
        ).fetchone()
        if exists:
            conn.execute("DELETE FROM community_likes WHERE post_id = ? AND user_id = ?", (post_id, uid))
            liked = False
        else:
            conn.execute("INSERT INTO community_likes (post_id, user_id) VALUES (?, ?)", (post_id, uid))
            liked = True
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM community_likes WHERE post_id = ?", (post_id,)).fetchone()[0]
        return jsonify({"liked": liked, "likes_count": count})
    finally:
        conn.close()


@social_ai_bp.post("/api/community/posts/<int:post_id>/comments")
@login_required
def add_comment(post_id: int):
    data = request.get_json(silent=True) or {}
    body = (data.get("body") or "").strip()
    parent_id = data.get("parent_comment_id")
    if not body:
        return jsonify({"error": "Comment cannot be empty."}), 400

    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO community_comments (post_id, user_id, parent_comment_id, body) VALUES (?, ?, ?, ?)",
            (post_id, g.current_user["id"], parent_id, body),
        )
        conn.execute("UPDATE community_posts SET is_answered = 1 WHERE id = ? AND post_type = 'question'", (post_id,))
        conn.commit()
        return jsonify({"id": cur.lastrowid}), 201
    finally:
        conn.close()


@social_ai_bp.post("/api/community/report")
@login_required
def report_content():
    data = request.get_json(silent=True) or {}
    reason = (data.get("reason") or "").strip()
    if not reason:
        return jsonify({"error": "Report reason is required."}), 400
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO content_reports (reporter_id, post_id, comment_id, reason) VALUES (?, ?, ?, ?)",
            (g.current_user["id"], data.get("post_id"), data.get("comment_id"), reason),
        )
        conn.commit()
        return jsonify({"reported": True}), 201
    finally:
        conn.close()


@social_ai_bp.get("/api/community/groups")
@login_required
def list_groups():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT cg.*,
                   (SELECT COUNT(*) FROM community_group_members m WHERE m.group_id = cg.id) AS member_count,
                   EXISTS(SELECT 1 FROM community_group_members m2 WHERE m2.group_id = cg.id AND m2.user_id = ?) AS joined
            FROM community_groups cg
            ORDER BY cg.id DESC
            """,
            (g.current_user["id"],),
        ).fetchall()
        return jsonify({"groups": [dict(r) for r in rows]})
    finally:
        conn.close()


@social_ai_bp.post("/api/community/groups")
@login_required
def create_group():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip()
    if not name or not description:
        return jsonify({"error": "Group name and description are required."}), 400
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO community_groups (name, description, creator_id) VALUES (?, ?, ?)",
            (name, description, g.current_user["id"]),
        )
        gid = cur.lastrowid
        conn.execute("INSERT INTO community_group_members (group_id, user_id) VALUES (?, ?)", (gid, g.current_user["id"]))
        conn.commit()
        return jsonify({"id": gid}), 201
    except Exception:
        return jsonify({"error": "A group with this name already exists."}), 409
    finally:
        conn.close()


@social_ai_bp.post("/api/community/groups/<int:group_id>/join")
@login_required
def toggle_join_group(group_id: int):
    uid = g.current_user["id"]
    conn = get_connection()
    try:
        exists = conn.execute(
            "SELECT 1 FROM community_group_members WHERE group_id = ? AND user_id = ?",
            (group_id, uid),
        ).fetchone()
        if exists:
            conn.execute("DELETE FROM community_group_members WHERE group_id = ? AND user_id = ?", (group_id, uid))
            joined = False
        else:
            conn.execute("INSERT INTO community_group_members (group_id, user_id) VALUES (?, ?)", (group_id, uid))
            joined = True
        conn.commit()
        return jsonify({"joined": joined})
    finally:
        conn.close()


@social_ai_bp.get("/api/community/users/<int:user_id>")
@login_required
def community_user_profile(user_id: int):
    conn = get_connection()
    try:
        u = conn.execute(
            """
            SELECT u.id, u.username, u.full_name, u.bio, u.role, u.expert_verified, u.created_at,
                   s.profile_public
            FROM users u LEFT JOIN user_settings s ON s.user_id = u.id WHERE u.id = ?
            """,
            (user_id,),
        ).fetchone()
        if not u:
            return jsonify({"error": "User not found."}), 404
        if not u["profile_public"] and u["id"] != g.current_user["id"]:
            return jsonify({"profile": {"id": u["id"], "username": u["username"], "private": True}, "posts": []})
        posts = conn.execute(
            "SELECT * FROM community_posts WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
        return jsonify({"profile": dict(u), "posts": [dict(p) for p in posts]})
    finally:
        conn.close()


# --- FEATURE 8: AI BOTANIST CHAT ASSISTANT ---
@social_ai_bp.get("/api/botanist/conversations")
@login_required
def list_conversations():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT bc.*, sp.nickname, pi.common_name, pi.scientific_name
            FROM botanist_conversations bc
            LEFT JOIN saved_plants sp ON sp.id = bc.saved_plant_id
            LEFT JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE bc.user_id = ?
            ORDER BY bc.id DESC
            """,
            (g.current_user["id"],),
        ).fetchall()
        convs = []
        for r in rows:
            item = dict(r)
            msgs = conn.execute(
                "SELECT * FROM botanist_messages WHERE conversation_id = ? ORDER BY id ASC",
                (r["id"],),
            ).fetchall()
            item["messages"] = [dict(m) for m in msgs]
            convs.append(item)
        return jsonify({"conversations": convs})
    finally:
        conn.close()


@social_ai_bp.post("/api/botanist/conversations")
@login_required
def create_conversation():
    data = request.get_json(silent=True) or {}
    saved_plant_id = data.get("saved_plant_id")
    title = (data.get("title") or "Botanical Consultation").strip()[:100]
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO botanist_conversations (user_id, saved_plant_id, title) VALUES (?, ?, ?)",
            (g.current_user["id"], saved_plant_id, title),
        )
        conn.commit()
        return jsonify({"id": cur.lastrowid}), 201
    finally:
        conn.close()


@social_ai_bp.post("/api/botanist/conversations/<int:conv_id>/messages")
@login_required
def send_botanist_message(conv_id: int):
    question = (request.form.get("message") or "").strip()
    if not question:
        return jsonify({"error": "Message text is required."}), 400

    conn = get_connection()
    try:
        conv = conn.execute(
            "SELECT * FROM botanist_conversations WHERE id = ? AND user_id = ?",
            (conv_id, g.current_user["id"]),
        ).fetchone()
        if not conv:
            return jsonify({"error": "Conversation not found."}), 404

        plant_context = None
        if conv["saved_plant_id"]:
            prow = conn.execute(
                """
                SELECT pi.common_name, pi.scientific_name, pi.botanical_family,
                       pi.usda_verified, pi.usda_symbol, pi.botanical_description
                FROM saved_plants sp JOIN plant_identifications pi ON pi.id = sp.identification_id
                WHERE sp.id = ?
                """,
                (conv["saved_plant_id"],),
            ).fetchone()
            if prow:
                plant_context = dict(prow)

        history = [
            dict(m)
            for m in conn.execute(
                "SELECT sender, message FROM botanist_messages WHERE conversation_id = ? ORDER BY id ASC",
                (conv_id,),
            ).fetchall()
        ]
    finally:
        conn.close()

    attached_path = None
    attached_url = ""
    upload_file = request.files.get("image") or request.files.get("photo")
    if upload_file and upload_file.filename:
        attached_path = save_uploaded_image(upload_file, subdir="botanist")
        if attached_path:
            val = PlantValidationService.validate_and_identify(attached_path, require_identification=False)
            if not val.get("valid"):
                return jsonify({"valid": False, "status": val["status"], "message": val["message"]}), 422
            attached_url = upload_url_for(attached_path)

    ai_res = AIVisionService.chat_botanist(
        question=question,
        plant_context=plant_context,
        history=history,
        image_path=attached_path,
    )

    if not ai_res.get("ok"):
        return jsonify(
            {
                "configured": ai_res.get("configured", False),
                "error": ai_res.get("error", "AI Botanist service unavailable."),
            }
        ), 503

    reply = ai_res["text"]
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO botanist_messages (conversation_id, sender, message, image_path) VALUES (?, 'user', ?, ?)",
            (conv_id, question, attached_url),
        )
        conn.execute(
            "INSERT INTO botanist_messages (conversation_id, sender, message) VALUES (?, 'assistant', ?)",
            (conv_id, reply),
        )
        conn.commit()
    finally:
        conn.close()

    return jsonify({"user_message": question, "image_url": attached_url, "assistant_reply": reply}), 201


# --- FEATURE 12: PLANT EXPERT ASSISTANCE ---
@social_ai_bp.get("/api/experts")
@login_required
def list_experts():
    """Returns ONLY genuine registered expert accounts (zero fabricated profiles)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, username, full_name, bio, expert_verified, expert_credentials, expert_specialization
            FROM users
            WHERE role = 'expert'
            ORDER BY id ASC
            """
        ).fetchall()
        return jsonify({"experts": [dict(r) for r in rows]})
    finally:
        conn.close()


@social_ai_bp.get("/api/experts/requests")
@login_required
def list_expert_requests():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT er.*, u.username AS expert_username, u.full_name AS expert_full_name,
                   u.expert_credentials, sp.nickname, pi.common_name, pi.scientific_name
            FROM expert_requests er
            LEFT JOIN users u ON u.id = er.assigned_expert_id
            LEFT JOIN saved_plants sp ON sp.id = er.saved_plant_id
            LEFT JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE er.user_id = ? OR er.assigned_expert_id = ?
            ORDER BY er.id DESC
            """,
            (g.current_user["id"], g.current_user["id"]),
        ).fetchall()
        return jsonify({"requests": [dict(r) for r in rows]})
    finally:
        conn.close()


@social_ai_bp.post("/api/experts/requests")
@login_required
def create_expert_request():
    subject = (request.form.get("subject") or "").strip()
    question = (request.form.get("question") or "").strip()
    saved_plant_id = request.form.get("saved_plant_id", type=int)
    expert_id = request.form.get("assigned_expert_id", type=int)

    if not subject or not question:
        return jsonify({"error": "Subject and question are required."}), 400

    img_url = ""
    upload_file = request.files.get("image") or request.files.get("photo")
    if upload_file and upload_file.filename:
        saved_path = save_uploaded_image(upload_file, subdir="experts")
        if saved_path:
            val = PlantValidationService.validate_and_identify(saved_path, require_identification=False)
            if not val.get("valid"):
                return jsonify({"valid": False, "status": val["status"], "message": val["message"]}), 422
            img_url = upload_url_for(saved_path)

    conn = get_connection()
    try:
        if expert_id:
            exp = conn.execute("SELECT id FROM users WHERE id = ? AND role = 'expert'", (expert_id,)).fetchone()
            if not exp:
                return jsonify({"error": "Selected verified expert account does not exist."}), 404
        cur = conn.execute(
            """
            INSERT INTO expert_requests (
                user_id, saved_plant_id, assigned_expert_id, subject, question, image_path, status
            ) VALUES (?, ?, ?, ?, ?, ?, 'submitted')
            """,
            (g.current_user["id"], saved_plant_id, expert_id, subject, question, img_url),
        )
        conn.commit()
        return jsonify({"id": cur.lastrowid, "image_url": img_url, "status": "submitted"}), 201
    finally:
        conn.close()


@social_ai_bp.post("/api/experts/requests/<int:req_id>/respond")
@login_required
def respond_expert_request(req_id: int):
    if g.current_user.get("role") != "expert":
        return jsonify({"error": "Only genuine verified expert accounts may submit expert responses."}), 403
    data = request.get_json(silent=True) or {}
    response_text = (data.get("expert_response") or "").strip()
    if not response_text:
        return jsonify({"error": "Expert response text is required."}), 400

    conn = get_connection()
    try:
        cur = conn.execute(
            """
            UPDATE expert_requests
            SET expert_response = ?, assigned_expert_id = ?, status = 'answered', responded_at = datetime('now')
            WHERE id = ?
            """,
            (response_text, g.current_user["id"], req_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Expert request not found."}), 404
        return jsonify({"status": "answered"})
    finally:
        conn.close()

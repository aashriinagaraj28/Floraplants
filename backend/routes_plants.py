"""Routes for Feature 1 (Scanner), Feature 3 (Care Guide), Feature 9 (Medicinal BSI), and Feature 11 (Save/Share)."""
import json
import uuid
from flask import Blueprint, g, jsonify, request

from auth import login_required
from db import get_connection
from services.botanical_advisor_service import get_or_generate_care_guide
from services.bsi_medicinal_service import BSIMedicinalService, UNIDENTIFIED_MEDICINAL_MSG
from services.plant_validation_service import PlantValidationService
from utils import safe_json_loads, save_uploaded_image, upload_url_for

plants_bp = Blueprint("plants", __name__)


def _serialize_identification(row) -> dict:
    return {
        "id": row["id"],
        "image_url": row["image_path"],
        "validation_status": row["validation_status"],
        "validation_message": row["validation_message"],
        "cv_metrics": safe_json_loads(row["cv_metrics_json"], {}),
        "ai_provider": row["ai_provider"],
        "common_name": row["common_name"],
        "scientific_name": row["scientific_name"],
        "botanical_family": row["botanical_family"],
        "synonyms": safe_json_loads(row["synonyms_json"], []),
        "confidence_score": row["confidence_score"],
        "botanical_description": row["botanical_description"],
        "characteristics": safe_json_loads(row["characteristics_json"], {}),
        "usda_verified": bool(row["usda_verified"]),
        "usda_symbol": row["usda_symbol"],
        "usda_record": safe_json_loads(row["usda_record_json"], {}),
        "usda_status_note": row["usda_status_note"],
        "bsi_medicinal_verified": bool(row["bsi_medicinal_verified"]),
        "bsi_record": safe_json_loads(row["bsi_record_json"], {}),
        "share_token": row["share_token"],
        "is_public_shared": bool(row["is_public_shared"]),
        "created_at": row["created_at"],
    }


@plants_bp.post("/api/scanner/identify")
@login_required
def scan_and_identify():
    if "image" not in request.files:
        return jsonify({"error": "No photograph provided."}), 400
    saved_path = save_uploaded_image(request.files["image"], subdir="scans")
    if not saved_path:
        return jsonify({"error": "Invalid image upload."}), 400

    result = PlantValidationService.validate_and_identify(saved_path, require_identification=True)
    img_url = upload_url_for(saved_path)

    ident = result.get("identification") or {}
    usda = result.get("usda_verification") or {}

    conn = get_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO plant_identifications (
                user_id, image_path, validation_status, validation_message,
                cv_metrics_json, ai_provider, common_name, scientific_name,
                botanical_family, synonyms_json, confidence_score,
                botanical_description, characteristics_json,
                usda_verified, usda_symbol, usda_record_json, usda_status_note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g.current_user["id"],
                img_url,
                result["status"],
                result["message"],
                json.dumps(result.get("cv_metrics", {})),
                ident.get("provider"),
                ident.get("common_name"),
                ident.get("scientific_name"),
                ident.get("botanical_family"),
                json.dumps(ident.get("synonyms", [])),
                ident.get("confidence"),
                ident.get("botanical_description"),
                json.dumps(ident.get("characteristics", {})),
                1 if usda.get("usda_verified") else 0,
                usda.get("symbol"),
                json.dumps(usda),
                usda.get("status_note"),
            ),
        )
        ident_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()

    return jsonify({"identification_id": ident_id, "image_url": img_url, **result}), (
        200 if result.get("valid") or result.get("status") == "VALID_REAL_PLANT" else 422
    )


@plants_bp.get("/api/identifications")
@login_required
def list_identifications():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM plant_identifications WHERE user_id = ? ORDER BY id DESC LIMIT 50",
            (g.current_user["id"],),
        ).fetchall()
        return jsonify({"identifications": [_serialize_identification(r) for r in rows]})
    finally:
        conn.close()


@plants_bp.post("/api/plants/save")
@login_required
def save_verified_plant():
    data = request.get_json(silent=True) or {}
    ident_id = data.get("identification_id")
    if not ident_id:
        return jsonify({"error": "identification_id is required."}), 400

    conn = get_connection()
    try:
        ident = conn.execute(
            "SELECT * FROM plant_identifications WHERE id = ? AND user_id = ?",
            (ident_id, g.current_user["id"]),
        ).fetchone()
        if not ident:
            return jsonify({"error": "Identification record not found."}), 404
        if ident["validation_status"] != "VALIDATED_AND_IDENTIFIED" or not ident["scientific_name"]:
            return jsonify(
                {
                    "error": "Only validated and confidently identified real plants can be saved to My Plants."
                }
            ), 422

        existing = conn.execute(
            "SELECT id FROM saved_plants WHERE user_id = ? AND identification_id = ?",
            (g.current_user["id"], ident_id),
        ).fetchone()
        if existing:
            return jsonify({"saved_plant_id": existing["id"], "already_saved": True})

        cur = conn.execute(
            """
            INSERT INTO saved_plants (user_id, identification_id, nickname, location_label, planting_date, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                g.current_user["id"],
                ident_id,
                (data.get("nickname") or "").strip()[:80],
                (data.get("location_label") or "").strip()[:80],
                (data.get("planting_date") or "").strip()[:30],
                (data.get("notes") or "").strip()[:500],
            ),
        )
        saved_id = cur.lastrowid
        conn.commit()
        return jsonify({"saved_plant_id": saved_id}), 201
    finally:
        conn.close()


@plants_bp.get("/api/plants")
@login_required
def list_saved_plants():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT sp.*, pi.image_path, pi.common_name, pi.scientific_name, pi.botanical_family,
                   pi.confidence_score, pi.usda_verified, pi.usda_symbol, pi.usda_status_note,
                   pi.bsi_medicinal_verified, pi.share_token, pi.is_public_shared,
                   pi.created_at AS identified_at
            FROM saved_plants sp
            JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE sp.user_id = ?
            ORDER BY sp.id DESC
            """,
            (g.current_user["id"],),
        ).fetchall()
        plants = [
            {
                "saved_plant_id": r["id"],
                "identification_id": r["identification_id"],
                "nickname": r["nickname"],
                "location_label": r["location_label"],
                "planting_date": r["planting_date"],
                "notes": r["notes"],
                "image_url": r["image_path"],
                "common_name": r["common_name"],
                "scientific_name": r["scientific_name"],
                "botanical_family": r["botanical_family"],
                "confidence_score": r["confidence_score"],
                "usda_verified": bool(r["usda_verified"]),
                "usda_symbol": r["usda_symbol"],
                "usda_status_note": r["usda_status_note"],
                "bsi_medicinal_verified": bool(r["bsi_medicinal_verified"]),
                "share_token": r["share_token"],
                "is_public_shared": bool(r["is_public_shared"]),
                "identified_at": r["identified_at"],
                "saved_at": r["created_at"],
            }
            for r in rows
        ]
        return jsonify({"plants": plants})
    finally:
        conn.close()


@plants_bp.get("/api/plants/<int:saved_id>")
@login_required
def get_saved_plant_detail(saved_id: int):
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT sp.*, pi.image_path, pi.validation_status, pi.validation_message,
                   pi.cv_metrics_json, pi.ai_provider, pi.common_name, pi.scientific_name,
                   pi.botanical_family, pi.synonyms_json, pi.confidence_score,
                   pi.botanical_description, pi.characteristics_json,
                   pi.usda_verified, pi.usda_symbol, pi.usda_record_json, pi.usda_status_note,
                   pi.bsi_medicinal_verified, pi.bsi_record_json, pi.share_token,
                   pi.is_public_shared, pi.created_at AS identified_at
            FROM saved_plants sp
            JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE sp.id = ? AND sp.user_id = ?
            """,
            (saved_id, g.current_user["id"]),
        ).fetchone()
        if not row:
            return jsonify({"error": "Saved plant not found."}), 404

        return jsonify(
            {
                "saved_plant_id": row["id"],
                "identification_id": row["identification_id"],
                "nickname": row["nickname"],
                "location_label": row["location_label"],
                "planting_date": row["planting_date"],
                "notes": row["notes"],
                "image_url": row["image_path"],
                "common_name": row["common_name"],
                "scientific_name": row["scientific_name"],
                "botanical_family": row["botanical_family"],
                "synonyms": safe_json_loads(row["synonyms_json"], []),
                "confidence_score": row["confidence_score"],
                "botanical_description": row["botanical_description"],
                "characteristics": safe_json_loads(row["characteristics_json"], {}),
                "usda_verified": bool(row["usda_verified"]),
                "usda_symbol": row["usda_symbol"],
                "usda_record": safe_json_loads(row["usda_record_json"], {}),
                "usda_status_note": row["usda_status_note"],
                "bsi_medicinal_verified": bool(row["bsi_medicinal_verified"]),
                "bsi_record": safe_json_loads(row["bsi_record_json"], {}),
                "share_token": row["share_token"],
                "is_public_shared": bool(row["is_public_shared"]),
                "identified_at": row["identified_at"],
            }
        )
    finally:
        conn.close()


@plants_bp.delete("/api/plants/<int:saved_id>")
@login_required
def delete_saved_plant(saved_id: int):
    conn = get_connection()
    try:
        cur = conn.execute(
            "DELETE FROM saved_plants WHERE id = ? AND user_id = ?",
            (saved_id, g.current_user["id"]),
        )
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Saved plant not found."}), 404
        return jsonify({"deleted": True})
    finally:
        conn.close()


@plants_bp.post("/api/plants/<int:saved_id>/share")
@login_required
def toggle_share_plant(saved_id: int):
    data = request.get_json(silent=True) or {}
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT sp.identification_id, pi.share_token, pi.is_public_shared
            FROM saved_plants sp
            JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE sp.id = ? AND sp.user_id = ?
            """,
            (saved_id, g.current_user["id"]),
        ).fetchone()
        if not row:
            return jsonify({"error": "Saved plant not found."}), 404

        enable = data.get("enable", True)
        token = row["share_token"] or uuid.uuid4().hex[:16]
        conn.execute(
            "UPDATE plant_identifications SET share_token = ?, is_public_shared = ? WHERE id = ?",
            (token, 1 if enable else 0, row["identification_id"]),
        )
        conn.commit()
        return jsonify({"is_public_shared": bool(enable), "share_token": token})
    finally:
        conn.close()


@plants_bp.get("/api/shared/<share_token>")
def view_shared_plant(share_token: str):
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT pi.*, u.username AS owner_username
            FROM plant_identifications pi
            JOIN users u ON u.id = pi.user_id
            WHERE pi.share_token = ? AND pi.is_public_shared = 1
              AND pi.validation_status = 'VALIDATED_AND_IDENTIFIED'
            """,
            (share_token,),
        ).fetchone()
        if not row:
            return jsonify({"error": "Shared verified plant profile not found or sharing is disabled."}), 404
        data = _serialize_identification(row)
        data["owner_username"] = row["owner_username"]
        return jsonify({"plant": data})
    finally:
        conn.close()


@plants_bp.get("/api/plants/<int:saved_id>/care-guide")
@login_required
def get_care_guide(saved_id: int):
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT pi.scientific_name, pi.common_name, pi.botanical_family, pi.usda_record_json, pi.validation_status
            FROM saved_plants sp
            JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE sp.id = ? AND sp.user_id = ?
            """,
            (saved_id, g.current_user["id"]),
        ).fetchone()
        if not row:
            return jsonify({"error": "Saved plant not found."}), 404
        if row["validation_status"] != "VALIDATED_AND_IDENTIFIED" or not row["scientific_name"]:
            return jsonify({"error": "Species-specific care guide requires a confidently identified plant."}), 422

        usda = safe_json_loads(row["usda_record_json"], {})
        result = get_or_generate_care_guide(
            scientific_name=row["scientific_name"],
            common_name=row["common_name"] or row["scientific_name"],
            botanical_family=row["botanical_family"] or "Unknown",
            usda_record=usda,
        )
        return jsonify(result)
    finally:
        conn.close()


@plants_bp.get("/api/plants/<int:saved_id>/medicinal")
@login_required
def get_plant_medicinal_info(saved_id: int):
    """Feature 9 Stage 2 lookup against BSI Medicinal Plant Database for a saved verified plant."""
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT pi.id AS ident_id, pi.scientific_name, pi.common_name, pi.botanical_family,
                   pi.synonyms_json, pi.validation_status, pi.usda_verified, pi.usda_symbol
            FROM saved_plants sp
            JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE sp.id = ? AND sp.user_id = ?
            """,
            (saved_id, g.current_user["id"]),
        ).fetchone()
        if not row:
            return jsonify({"error": "Saved plant not found."}), 404
        if row["validation_status"] != "VALIDATED_AND_IDENTIFIED" or not row["scientific_name"]:
            return jsonify({"medicinal_verified": False, "message": UNIDENTIFIED_MEDICINAL_MSG}), 422

        synonyms = safe_json_loads(row["synonyms_json"], [])
        med = BSIMedicinalService.lookup(row["scientific_name"], synonyms=synonyms)

        conn.execute(
            "UPDATE plant_identifications SET bsi_medicinal_verified = ?, bsi_record_json = ? WHERE id = ?",
            (1 if med.get("medicinal_verified") else 0, json.dumps(med), row["ident_id"]),
        )
        conn.commit()
        return jsonify(
            {
                "botanical_identification_status": row["validation_status"],
                "usda_verified": bool(row["usda_verified"]),
                "identified_common_name": row["common_name"],
                "identified_scientific_name": row["scientific_name"],
                "identified_family": row["botanical_family"],
                **med,
            }
        )
    finally:
        conn.close()


@plants_bp.post("/api/medicinal/lookup-image")
@login_required
def medicinal_two_stage_image_lookup():
    """Feature 9 mandatory two-stage workflow directly from uploaded photograph."""
    if "image" not in request.files:
        return jsonify({"error": "No photograph provided."}), 400
    saved_path = save_uploaded_image(request.files["image"], subdir="medicinal")
    if not saved_path:
        return jsonify({"error": "Invalid image upload."}), 400

    # Stage 1: PlantValidationService + Feature 1 identification
    val = PlantValidationService.validate_and_identify(saved_path, require_identification=True)
    img_url = upload_url_for(saved_path)

    if val["status"] == "PLANT_DETECTED_BUT_UNIDENTIFIED":
        return jsonify(
            {
                "image_url": img_url,
                "botanical_status": val["status"],
                "medicinal_verified": False,
                "message": UNIDENTIFIED_MEDICINAL_MSG,
            }
        ), 422

    if val["status"] != "VALIDATED_AND_IDENTIFIED":
        return jsonify(
            {
                "image_url": img_url,
                "botanical_status": val["status"],
                "medicinal_verified": False,
                "message": val["message"],
                "ai_configured": val.get("ai_configured", False),
            }
        ), 422

    ident = val["identification"]
    # Stage 2: Mandatory BSI Medicinal Plant Database verification
    med = BSIMedicinalService.lookup(ident["scientific_name"], synonyms=ident.get("synonyms"))
    return jsonify(
        {
            "image_url": img_url,
            "botanical_status": val["status"],
            "identification": ident,
            "usda_verification": val.get("usda_verification"),
            **med,
        }
    )

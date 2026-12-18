"""Routes for Features 2 (Disease Diagnosis), 4 (Soil Moisture), 5 (Smart Reminders), 6 (Journal), and 10 (Placement Advisor)."""
import json
from datetime import datetime, timedelta, timezone
from flask import Blueprint, g, jsonify, request

from auth import login_required
from config import Config
from db import get_connection
from services.ai_vision_service import AIVisionService
from services.botanical_advisor_service import evaluate_placement, get_or_generate_care_guide
from services.plant_validation_service import PlantValidationService
from utils import safe_json_loads, save_uploaded_image, upload_url_for

care_bp = Blueprint("care", __name__)


def _get_owned_saved_plant(conn, saved_id: int, user_id: int):
    return conn.execute(
        """
        SELECT sp.*, pi.common_name, pi.scientific_name, pi.botanical_family,
               pi.validation_status, pi.usda_record_json, pi.image_path AS primary_image
        FROM saved_plants sp
        JOIN plant_identifications pi ON pi.id = sp.identification_id
        WHERE sp.id = ? AND sp.user_id = ?
        """,
        (saved_id, user_id),
    ).fetchone()


# --- FEATURE 2: PLANT DISEASE DIAGNOSIS ---
@care_bp.post("/api/plants/<int:saved_id>/diagnose")
@login_required
def diagnose_plant(saved_id: int):
    if "image" not in request.files:
        return jsonify({"error": "No plant photograph provided."}), 400

    conn = get_connection()
    try:
        plant = _get_owned_saved_plant(conn, saved_id, g.current_user["id"])
        if not plant:
            return jsonify({"error": "Saved plant not found."}), 404
        if plant["validation_status"] != "VALIDATED_AND_IDENTIFIED" or not plant["scientific_name"]:
            return jsonify({"error": "Disease diagnosis requires a validated and identified plant profile."}), 422

        parent_id = request.form.get("parent_diagnosis_id", type=int)
        previous_note = ""
        if parent_id:
            prev = conn.execute(
                "SELECT observed_symptoms_json, possible_condition, severity FROM disease_diagnoses WHERE id = ? AND user_id = ?",
                (parent_id, g.current_user["id"]),
            ).fetchone()
            if prev:
                previous_note = (
                    f"Condition={prev['possible_condition']}, "
                    f"Severity={prev['severity']}, "
                    f"Symptoms={prev['observed_symptoms_json']}"
                )
    finally:
        conn.close()

    saved_path = save_uploaded_image(request.files["image"], subdir="diagnoses")
    if not saved_path:
        return jsonify({"error": "Invalid image upload."}), 400

    # Mandatory PlantValidationService authenticity gate
    val = PlantValidationService.validate_and_identify(saved_path, require_identification=False)
    if not val.get("valid"):
        return jsonify(
            {
                "valid": False,
                "status": val["status"],
                "message": val["message"],
                "ai_configured": val.get("ai_configured", False),
            }
        ), 422

    ai_diag = AIVisionService.diagnose_disease(
        saved_path,
        scientific_name=plant["scientific_name"],
        common_name=plant["common_name"] or plant["scientific_name"],
        previous_note=previous_note,
    )
    if not ai_diag.get("ok"):
        return jsonify(
            {
                "valid": False,
                "configured": ai_diag.get("configured", False),
                "error": ai_diag.get("error", "Disease diagnosis AI service unavailable."),
            }
        ), 503

    data = ai_diag["data"]
    img_url = upload_url_for(saved_path)
    refs = [
        {"name": "UADA Plant Disease Database", "url": Config.UADA_DISEASE_URL},
        {"name": "New Plant Diseases Reference Taxonomy (Kaggle)", "url": Config.KAGGLE_DISEASE_DATASET_URL},
    ]

    conn = get_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO disease_diagnoses (
                user_id, saved_plant_id, identification_id, image_path, parent_diagnosis_id,
                observed_symptoms_json, possible_condition, diagnosis_certainty,
                possible_causes_json, severity, treatment_recommendations_json,
                prevention_methods_json, follow_up_suggestions, recovery_comparison_note,
                reference_sources_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g.current_user["id"],
                saved_id,
                plant["identification_id"],
                img_url,
                parent_id,
                json.dumps(data.get("observed_symptoms", [])),
                data.get("possible_condition"),
                data.get("diagnosis_certainty", "inconclusive"),
                json.dumps(data.get("possible_causes", [])),
                data.get("severity"),
                json.dumps(data.get("treatment_recommendations", [])),
                json.dumps(data.get("prevention_methods", [])),
                data.get("follow_up_suggestions", ""),
                data.get("recovery_comparison_note"),
                json.dumps(refs),
            ),
        )
        diag_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()

    return jsonify(
        {
            "diagnosis_id": diag_id,
            "image_url": img_url,
            "plant_scientific_name": plant["scientific_name"],
            "plant_common_name": plant["common_name"],
            "parent_diagnosis_id": parent_id,
            "reference_sources": refs,
            **data,
        }
    ), 201


@care_bp.get("/api/plants/<int:saved_id>/diagnoses")
@login_required
def list_diagnoses(saved_id: int):
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT * FROM disease_diagnoses
            WHERE saved_plant_id = ? AND user_id = ?
            ORDER BY id DESC
            """,
            (saved_id, g.current_user["id"]),
        ).fetchall()
        items = [
            {
                "id": r["id"],
                "saved_plant_id": r["saved_plant_id"],
                "image_url": r["image_path"],
                "parent_diagnosis_id": r["parent_diagnosis_id"],
                "observed_symptoms": safe_json_loads(r["observed_symptoms_json"], []),
                "possible_condition": r["possible_condition"],
                "diagnosis_certainty": r["diagnosis_certainty"],
                "possible_causes": safe_json_loads(r["possible_causes_json"], []),
                "severity": r["severity"],
                "treatment_recommendations": safe_json_loads(r["treatment_recommendations_json"], []),
                "prevention_methods": safe_json_loads(r["prevention_methods_json"], []),
                "follow_up_suggestions": r["follow_up_suggestions"],
                "recovery_comparison_note": r["recovery_comparison_note"],
                "reference_sources": safe_json_loads(r["reference_sources_json"], []),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
        return jsonify({"diagnoses": items})
    finally:
        conn.close()


# --- FEATURE 4: SOIL MOISTURE IMAGE ANALYSIS ---
@care_bp.post("/api/plants/<int:saved_id>/soil")
@login_required
def analyze_soil(saved_id: int):
    if "image" not in request.files:
        return jsonify({"error": "No soil photograph provided."}), 400

    conn = get_connection()
    try:
        plant = _get_owned_saved_plant(conn, saved_id, g.current_user["id"])
        if not plant:
            return jsonify({"error": "Saved plant not found."}), 404
        care_row = conn.execute(
            "SELECT guide_json FROM care_guides WHERE lower(scientific_name) = lower(?)",
            (plant["scientific_name"] or "",),
        ).fetchone()
        watering_notes = ""
        if care_row:
            watering_notes = safe_json_loads(care_row["guide_json"], {}).get("watering_requirements", "")
    finally:
        conn.close()

    saved_path = save_uploaded_image(request.files["image"], subdir="soil")
    if not saved_path:
        return jsonify({"error": "Invalid soil image upload."}), 400

    analysis = PlantValidationService.analyze_soil_image(saved_path, plant_watering_notes=watering_notes)
    if not analysis.get("valid"):
        return jsonify({"valid": False, "message": analysis["message"]}), 422

    # Optional separate physical sensor reading (never fabricated!)
    sensor_connected = request.form.get("physical_sensor_connected", "false").lower() in ("true", "1", "yes")
    sensor_reading = request.form.get("physical_sensor_reading", type=float)
    sensor_label = (request.form.get("physical_sensor_label") or "").strip()[:60]
    if not sensor_connected:
        sensor_reading = None

    img_url = upload_url_for(saved_path)
    conn = get_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO soil_analyses (
                user_id, saved_plant_id, image_path, estimated_condition,
                visual_evidence, watering_guidance, excessively_wet_warning,
                disclaimer, physical_sensor_connected, physical_sensor_reading,
                physical_sensor_label, cv_soil_metrics_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g.current_user["id"],
                saved_id,
                img_url,
                analysis["estimated_condition"],
                analysis["visual_evidence"],
                analysis["watering_guidance"],
                1 if analysis["excessively_wet_warning"] else 0,
                analysis["disclaimer"],
                1 if (sensor_connected and sensor_reading is not None) else 0,
                sensor_reading,
                sensor_label,
                json.dumps(analysis["cv_soil_metrics"]),
            ),
        )
        soil_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()

    return jsonify(
        {
            "id": soil_id,
            "image_url": img_url,
            "physical_sensor_connected": bool(sensor_connected and sensor_reading is not None),
            "physical_sensor_reading": sensor_reading,
            "physical_sensor_unit": "%",
            "physical_sensor_label": sensor_label,
            **analysis,
        }
    ), 201


@care_bp.get("/api/plants/<int:saved_id>/soil")
@login_required
def list_soil_analyses(saved_id: int):
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM soil_analyses WHERE saved_plant_id = ? AND user_id = ? ORDER BY id DESC LIMIT 20",
            (saved_id, g.current_user["id"]),
        ).fetchall()
        items = [
            {
                "id": r["id"],
                "image_url": r["image_path"],
                "estimated_condition": r["estimated_condition"],
                "visual_evidence": r["visual_evidence"],
                "watering_guidance": r["watering_guidance"],
                "excessively_wet_warning": bool(r["excessively_wet_warning"]),
                "disclaimer": r["disclaimer"],
                "physical_sensor_connected": bool(r["physical_sensor_connected"]),
                "physical_sensor_reading": r["physical_sensor_reading"],
                "physical_sensor_unit": r["physical_sensor_unit"],
                "physical_sensor_label": r["physical_sensor_label"],
                "cv_soil_metrics": safe_json_loads(r["cv_soil_metrics_json"], {}),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
        return jsonify({"soil_analyses": items})
    finally:
        conn.close()


# --- FEATURE 5: SMART CARE REMINDERS AND SCHEDULE ---
@care_bp.get("/api/reminders")
@login_required
def list_reminders():
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT r.*, sp.nickname, pi.common_name, pi.scientific_name, pi.image_path,
                   (SELECT sa.estimated_condition FROM soil_analyses sa
                    WHERE sa.saved_plant_id = r.saved_plant_id ORDER BY sa.id DESC LIMIT 1) AS latest_soil_condition,
                   (SELECT sa.excessively_wet_warning FROM soil_analyses sa
                    WHERE sa.saved_plant_id = r.saved_plant_id ORDER BY sa.id DESC LIMIT 1) AS latest_soil_wet_warning
            FROM care_reminders r
            JOIN saved_plants sp ON sp.id = r.saved_plant_id
            JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE r.user_id = ?
            ORDER BY r.due_at ASC
            """,
            (g.current_user["id"],),
        ).fetchall()
        hist = conn.execute(
            """
            SELECT rh.*, r.title
            FROM reminder_history rh
            JOIN care_reminders r ON r.id = rh.reminder_id
            WHERE rh.user_id = ?
            ORDER BY rh.id DESC LIMIT 30
            """,
            (g.current_user["id"],),
        ).fetchall()

        reminders = []
        for r in rows:
            item = dict(r)
            item["soil_hold_watering"] = bool(
                r["task_type"] == "watering" and r["latest_soil_wet_warning"]
            )
            reminders.append(item)

        return jsonify({"reminders": reminders, "history": [dict(h) for h in hist]})
    finally:
        conn.close()


@care_bp.post("/api/reminders")
@login_required
def create_reminder():
    data = request.get_json(silent=True) or {}
    saved_plant_id = data.get("saved_plant_id")
    task_type = data.get("task_type", "custom")
    title = (data.get("title") or "").strip()
    due_at = (data.get("due_at") or "").strip()
    interval_days = data.get("interval_days")
    notes = (data.get("notes") or "").strip()

    if task_type not in ("watering", "fertilising", "pruning", "repotting", "custom"):
        return jsonify({"error": "Invalid task_type."}), 400
    if not saved_plant_id or not title or not due_at:
        return jsonify({"error": "saved_plant_id, title, and due_at are required."}), 400

    conn = get_connection()
    try:
        plant = _get_owned_saved_plant(conn, int(saved_plant_id), g.current_user["id"])
        if not plant:
            return jsonify({"error": "Saved plant not found."}), 404

        # Check latest soil observation if creating a watering reminder
        soil_warning = None
        if task_type == "watering":
            latest_soil = conn.execute(
                "SELECT estimated_condition, excessively_wet_warning FROM soil_analyses WHERE saved_plant_id = ? ORDER BY id DESC LIMIT 1",
                (saved_plant_id,),
            ).fetchone()
            if latest_soil and latest_soil["excessively_wet_warning"]:
                soil_warning = (
                    "Latest soil observation indicates excessively wet soil. "
                    "Watering reminder created with a wet-soil hold advisory."
                )

        cur = conn.execute(
            """
            INSERT INTO care_reminders (user_id, saved_plant_id, task_type, title, notes, interval_days, due_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (g.current_user["id"], saved_plant_id, task_type, title, notes, interval_days, due_at),
        )
        rem_id = cur.lastrowid
        conn.execute(
            "INSERT INTO reminder_history (reminder_id, user_id, action, detail) VALUES (?, ?, 'created', ?)",
            (rem_id, g.current_user["id"], title),
        )
        conn.commit()
        return jsonify({"id": rem_id, "soil_warning": soil_warning}), 201
    finally:
        conn.close()


@care_bp.post("/api/reminders/generate/<int:saved_id>")
@login_required
def generate_species_reminders(saved_id: int):
    conn = get_connection()
    try:
        plant = _get_owned_saved_plant(conn, saved_id, g.current_user["id"])
        if not plant:
            return jsonify({"error": "Saved plant not found."}), 404
        usda = safe_json_loads(plant["usda_record_json"], {})
        latest_soil = conn.execute(
            "SELECT estimated_condition, excessively_wet_warning FROM soil_analyses WHERE saved_plant_id = ? ORDER BY id DESC LIMIT 1",
            (saved_id,),
        ).fetchone()
    finally:
        conn.close()

    care = get_or_generate_care_guide(
        scientific_name=plant["scientific_name"],
        common_name=plant["common_name"] or plant["scientific_name"],
        botanical_family=plant["botanical_family"] or "Unknown",
        usda_record=usda,
    )
    if not care.get("available"):
        return jsonify({"error": care.get("error", "Species care requirements unavailable.")}), 503

    guide = care["guide"]
    interval = int(guide.get("recommended_watering_interval_days") or 7)
    interval = max(2, min(45, interval))
    now = datetime.now(timezone.utc)

    # Smart adjustment: do not schedule immediate watering if latest soil observation is excessively wet
    watering_offset = interval
    soil_note = "Verify soil moisture before watering."
    if latest_soil:
        if latest_soil["excessively_wet_warning"]:
            watering_offset = max(interval, 5)
            soil_note = "Delayed due to latest excessively wet soil observation."
        elif latest_soil["estimated_condition"] == "Dry":
            watering_offset = 1
            soil_note = "Prioritized because latest soil observation appeared dry."

    tasks = [
        ("watering", f"Check soil & water {plant['common_name']}", soil_note, interval, (now + timedelta(days=watering_offset)).date().isoformat()),
        ("fertilising", f"Seasonal fertilising check ({plant['common_name']})", guide.get("fertiliser_recommendations", ""), 30, (now + timedelta(days=30)).date().isoformat()),
        ("pruning", f"Inspect & prune {plant['common_name']}", guide.get("pruning_instructions", ""), 45, (now + timedelta(days=45)).date().isoformat()),
    ]

    conn = get_connection()
    created_ids = []
    try:
        for ttype, title, notes, int_days, due in tasks:
            cur = conn.execute(
                """
                INSERT INTO care_reminders (user_id, saved_plant_id, task_type, title, notes, interval_days, due_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (g.current_user["id"], saved_id, ttype, title, (notes or "")[:300], int_days, due),
            )
            created_ids.append(cur.lastrowid)
            conn.execute(
                "INSERT INTO reminder_history (reminder_id, user_id, action, detail) VALUES (?, ?, 'created', ?)",
                (cur.lastrowid, g.current_user["id"], f"Generated from species profile ({plant['scientific_name']})"),
            )
        conn.commit()
        return jsonify({"created_ids": created_ids}), 201
    finally:
        conn.close()


@care_bp.post("/api/reminders/<int:rem_id>/complete")
@login_required
def complete_reminder(rem_id: int):
    conn = get_connection()
    try:
        rem = conn.execute(
            "SELECT * FROM care_reminders WHERE id = ? AND user_id = ?",
            (rem_id, g.current_user["id"]),
        ).fetchone()
        if not rem:
            return jsonify({"error": "Reminder not found."}), 404

        conn.execute(
            "UPDATE care_reminders SET status = 'completed', completed_at = datetime('now') WHERE id = ?",
            (rem_id,),
        )
        conn.execute(
            "INSERT INTO reminder_history (reminder_id, user_id, action, detail) VALUES (?, ?, 'completed', ?)",
            (rem_id, g.current_user["id"], rem["title"]),
        )
        conn.commit()
        return jsonify({"status": "completed"})
    finally:
        conn.close()


@care_bp.post("/api/reminders/<int:rem_id>/postpone")
@login_required
def postpone_reminder(rem_id: int):
    data = request.get_json(silent=True) or {}
    days = int(data.get("days") or 2)
    reason = (data.get("reason") or "Postponed by user").strip()[:200]
    new_due = (datetime.now(timezone.utc) + timedelta(days=days)).date().isoformat()

    conn = get_connection()
    try:
        cur = conn.execute(
            "UPDATE care_reminders SET status = 'postponed', due_at = ?, postponed_reason = ? WHERE id = ? AND user_id = ?",
            (new_due, reason, rem_id, g.current_user["id"]),
        )
        if cur.rowcount == 0:
            return jsonify({"error": "Reminder not found."}), 404
        conn.execute(
            "INSERT INTO reminder_history (reminder_id, user_id, action, detail) VALUES (?, ?, 'postponed', ?)",
            (rem_id, g.current_user["id"], f"Moved to {new_due}: {reason}"),
        )
        conn.commit()
        return jsonify({"status": "postponed", "due_at": new_due})
    finally:
        conn.close()


@care_bp.put("/api/reminders/<int:rem_id>")
@login_required
def edit_reminder(rem_id: int):
    data = request.get_json(silent=True) or {}
    conn = get_connection()
    try:
        rem = conn.execute(
            "SELECT * FROM care_reminders WHERE id = ? AND user_id = ?",
            (rem_id, g.current_user["id"]),
        ).fetchone()
        if not rem:
            return jsonify({"error": "Reminder not found."}), 404
        title = (data.get("title") or rem["title"]).strip()
        due_at = (data.get("due_at") or rem["due_at"]).strip()
        notes = (data.get("notes") if "notes" in data else rem["notes"]).strip()
        conn.execute(
            "UPDATE care_reminders SET title = ?, due_at = ?, notes = ?, status = 'pending' WHERE id = ?",
            (title, due_at, notes, rem_id),
        )
        conn.execute(
            "INSERT INTO reminder_history (reminder_id, user_id, action, detail) VALUES (?, ?, 'edited', ?)",
            (rem_id, g.current_user["id"], f"Updated to {due_at}"),
        )
        conn.commit()
        return jsonify({"updated": True})
    finally:
        conn.close()


@care_bp.delete("/api/reminders/<int:rem_id>")
@login_required
def delete_reminder(rem_id: int):
    conn = get_connection()
    try:
        cur = conn.execute(
            "DELETE FROM care_reminders WHERE id = ? AND user_id = ?",
            (rem_id, g.current_user["id"]),
        )
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Reminder not found."}), 404
        return jsonify({"deleted": True})
    finally:
        conn.close()


# --- FEATURE 6: PERSONAL PLANT JOURNAL ---
@care_bp.get("/api/journal")
@login_required
def list_journal_entries():
    saved_plant_id = request.args.get("saved_plant_id", type=int)
    conn = get_connection()
    try:
        sql = """
            SELECT je.*, sp.nickname, pi.common_name, pi.scientific_name, pi.image_path AS plant_original_image
            FROM journal_entries je
            JOIN saved_plants sp ON sp.id = je.saved_plant_id
            JOIN plant_identifications pi ON pi.id = sp.identification_id
            WHERE je.user_id = ?
        """
        params = [g.current_user["id"]]
        if saved_plant_id:
            sql += " AND je.saved_plant_id = ?"
            params.append(saved_plant_id)
        sql += " ORDER BY je.created_at DESC, je.id DESC"
        rows = conn.execute(sql, tuple(params)).fetchall()
        return jsonify({"entries": [dict(r) for r in rows]})
    finally:
        conn.close()


@care_bp.post("/api/journal")
@login_required
def create_journal_entry():
    saved_plant_id = request.form.get("saved_plant_id", type=int)
    title = (request.form.get("title") or "").strip()
    entry_type = (request.form.get("entry_type") or "observation").strip()
    notes = (request.form.get("notes") or "").strip()
    planting_date = (request.form.get("planting_date") or "").strip()
    care_activity = (request.form.get("care_activity") or "").strip()

    if not saved_plant_id or not title:
        return jsonify({"error": "saved_plant_id and title are required."}), 400

    conn = get_connection()
    try:
        plant = _get_owned_saved_plant(conn, saved_plant_id, g.current_user["id"])
        if not plant:
            return jsonify({"error": "Only verified saved plants can be added to your journal."}), 404
    finally:
        conn.close()

    photo_url = ""
    upload_file = request.files.get("photo") or request.files.get("image")
    if upload_file and upload_file.filename:
        saved_path = save_uploaded_image(upload_file, subdir="journal")
        if saved_path:
            # Validate growth photo through central PlantValidationService
            val = PlantValidationService.validate_and_identify(saved_path, require_identification=False)
            if not val.get("valid"):
                return jsonify({"valid": False, "status": val["status"], "message": val["message"]}), 422
            photo_url = upload_url_for(saved_path)

    conn = get_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO journal_entries (
                user_id, saved_plant_id, entry_type, title, notes,
                planting_date, care_activity, photo_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (g.current_user["id"], saved_plant_id, entry_type, title, notes, planting_date, care_activity, photo_url),
        )
        entry_id = cur.lastrowid
        conn.commit()
        return jsonify({"id": entry_id, "photo_path": photo_url}), 201
    finally:
        conn.close()


@care_bp.put("/api/journal/<int:entry_id>")
@login_required
def update_journal_entry(entry_id: int):
    data = request.get_json(silent=True) or {}
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM journal_entries WHERE id = ? AND user_id = ?",
            (entry_id, g.current_user["id"]),
        ).fetchone()
        if not row:
            return jsonify({"error": "Journal entry not found."}), 404
        conn.execute(
            """
            UPDATE journal_entries
            SET title = ?, notes = ?, planting_date = ?, care_activity = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (
                (data.get("title") or row["title"]).strip(),
                (data.get("notes") if "notes" in data else row["notes"]).strip(),
                (data.get("planting_date") if "planting_date" in data else row["planting_date"]).strip(),
                (data.get("care_activity") if "care_activity" in data else row["care_activity"]).strip(),
                entry_id,
            ),
        )
        conn.commit()
        return jsonify({"updated": True})
    finally:
        conn.close()


@care_bp.delete("/api/journal/<int:entry_id>")
@login_required
def delete_journal_entry(entry_id: int):
    conn = get_connection()
    try:
        cur = conn.execute(
            "DELETE FROM journal_entries WHERE id = ? AND user_id = ?",
            (entry_id, g.current_user["id"]),
        )
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Journal entry not found."}), 404
        return jsonify({"deleted": True})
    finally:
        conn.close()


# --- FEATURE 10: PLANT PLACEMENT ADVISOR ---
@care_bp.post("/api/plants/<int:saved_id>/placement")
@login_required
def plant_placement_advisor(saved_id: int):
    env = request.get_json(silent=True) or {}
    conn = get_connection()
    try:
        plant = _get_owned_saved_plant(conn, saved_id, g.current_user["id"])
        if not plant:
            return jsonify({"error": "Saved plant not found."}), 404
        usda = safe_json_loads(plant["usda_record_json"], {})
    finally:
        conn.close()

    care = get_or_generate_care_guide(
        scientific_name=plant["scientific_name"],
        common_name=plant["common_name"] or plant["scientific_name"],
        botanical_family=plant["botanical_family"] or "Unknown",
        usda_record=usda,
    )
    advice = evaluate_placement(dict(plant), care, env)

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO placement_evaluations (user_id, saved_plant_id, environment_json, recommendations_json, warnings_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                g.current_user["id"],
                saved_id,
                json.dumps(env),
                json.dumps(advice["recommended_locations"]),
                json.dumps(advice["warnings"]),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return jsonify(advice)

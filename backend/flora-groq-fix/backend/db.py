"""SQLite database initialization and connection helpers for Flora."""
import sqlite3
from pathlib import Path
from typing import Optional
from config import Config


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = str(db_path or Config.DB_PATH)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT DEFAULT '',
    bio TEXT DEFAULT '',
    role TEXT NOT NULL DEFAULT 'member', -- 'member' | 'expert' | 'admin'
    expert_verified INTEGER NOT NULL DEFAULT 0,
    expert_credentials TEXT DEFAULT '',
    expert_specialization TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id INTEGER PRIMARY KEY,
    theme TEXT NOT NULL DEFAULT 'dark', -- 'dark' | 'light' | 'system'
    notifications_enabled INTEGER NOT NULL DEFAULT 1,
    reminder_email_enabled INTEGER NOT NULL DEFAULT 0,
    profile_public INTEGER NOT NULL DEFAULT 1,
    share_photos_community INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS usda_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query_name TEXT NOT NULL,
    symbol TEXT,
    usda_id INTEGER,
    scientific_name TEXT,
    common_name TEXT,
    family_name TEXT,
    plant_group TEXT,
    duration TEXT,
    growth_habit TEXT,
    native_status TEXT,
    synonyms_json TEXT,
    raw_json TEXT,
    verified INTEGER NOT NULL DEFAULT 0,
    source_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_usda_query ON usda_cache(query_name);

CREATE TABLE IF NOT EXISTS bsi_medicinal_index (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    row_number INTEGER,
    scientific_name_raw TEXT NOT NULL,
    scientific_name_clean TEXT NOT NULL,
    family TEXT,
    common_names TEXT,
    barcode TEXT,
    detail_url TEXT,
    uses_text TEXT,
    collector TEXT,
    country TEXT,
    detail_fetched INTEGER NOT NULL DEFAULT 0,
    source_url TEXT NOT NULL,
    retrieved_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_bsi_sci ON bsi_medicinal_index(scientific_name_clean);

CREATE TABLE IF NOT EXISTS plant_identifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    image_path TEXT NOT NULL,
    validation_status TEXT NOT NULL,
    validation_message TEXT NOT NULL,
    cv_metrics_json TEXT NOT NULL,
    ai_provider TEXT,
    common_name TEXT,
    scientific_name TEXT,
    botanical_family TEXT,
    synonyms_json TEXT,
    confidence_score REAL,
    botanical_description TEXT,
    characteristics_json TEXT,
    usda_verified INTEGER NOT NULL DEFAULT 0,
    usda_symbol TEXT,
    usda_record_json TEXT,
    usda_status_note TEXT,
    bsi_medicinal_verified INTEGER NOT NULL DEFAULT 0,
    bsi_record_json TEXT,
    share_token TEXT UNIQUE,
    is_public_shared INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS saved_plants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    identification_id INTEGER NOT NULL,
    nickname TEXT DEFAULT '',
    location_label TEXT DEFAULT '',
    planting_date TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (identification_id) REFERENCES plant_identifications(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS care_guides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scientific_name TEXT NOT NULL UNIQUE,
    common_name TEXT,
    botanical_family TEXT,
    guide_json TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_references_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS disease_diagnoses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    saved_plant_id INTEGER,
    identification_id INTEGER NOT NULL,
    image_path TEXT NOT NULL,
    parent_diagnosis_id INTEGER, -- set when uploading a follow-up recovery photo
    observed_symptoms_json TEXT NOT NULL,
    possible_condition TEXT,
    diagnosis_certainty TEXT NOT NULL, -- 'possible' | 'inconclusive'
    possible_causes_json TEXT NOT NULL,
    severity TEXT, -- 'mild' | 'moderate' | 'severe' | null
    treatment_recommendations_json TEXT NOT NULL,
    prevention_methods_json TEXT NOT NULL,
    follow_up_suggestions TEXT,
    recovery_comparison_note TEXT,
    reference_sources_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (identification_id) REFERENCES plant_identifications(id) ON DELETE CASCADE,
    FOREIGN KEY (saved_plant_id) REFERENCES saved_plants(id) ON DELETE SET NULL,
    FOREIGN KEY (parent_diagnosis_id) REFERENCES disease_diagnoses(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS soil_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    saved_plant_id INTEGER NOT NULL,
    image_path TEXT NOT NULL,
    estimated_condition TEXT NOT NULL, -- 'Dry' | 'Moderately Moist' | 'Wet'
    visual_evidence TEXT NOT NULL,
    watering_guidance TEXT NOT NULL,
    excessively_wet_warning INTEGER NOT NULL DEFAULT 0,
    disclaimer TEXT NOT NULL,
    physical_sensor_connected INTEGER NOT NULL DEFAULT 0,
    physical_sensor_reading REAL,
    physical_sensor_unit TEXT DEFAULT '%',
    physical_sensor_label TEXT DEFAULT '',
    cv_soil_metrics_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (saved_plant_id) REFERENCES saved_plants(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS care_reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    saved_plant_id INTEGER NOT NULL,
    task_type TEXT NOT NULL, -- 'watering' | 'fertilising' | 'pruning' | 'repotting' | 'custom'
    title TEXT NOT NULL,
    notes TEXT DEFAULT '',
    interval_days INTEGER,
    due_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', -- 'pending' | 'completed' | 'postponed'
    postponed_reason TEXT DEFAULT '',
    completed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (saved_plant_id) REFERENCES saved_plants(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reminder_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reminder_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    action TEXT NOT NULL, -- 'created' | 'completed' | 'postponed' | 'edited' | 'soil_adjusted'
    detail TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (reminder_id) REFERENCES care_reminders(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS journal_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    saved_plant_id INTEGER NOT NULL,
    entry_type TEXT NOT NULL DEFAULT 'observation', -- 'planting' | 'observation' | 'care' | 'growth'
    title TEXT NOT NULL,
    notes TEXT DEFAULT '',
    planting_date TEXT DEFAULT '',
    care_activity TEXT DEFAULT '',
    photo_path TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (saved_plant_id) REFERENCES saved_plants(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS community_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    creator_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (creator_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS community_group_members (
    group_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    joined_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (group_id, user_id),
    FOREIGN KEY (group_id) REFERENCES community_groups(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS community_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    group_id INTEGER,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    post_type TEXT NOT NULL DEFAULT 'discussion', -- 'discussion' | 'question' | 'showcase'
    image_path TEXT DEFAULT '',
    identification_id INTEGER,
    is_answered INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (group_id) REFERENCES community_groups(id) ON DELETE SET NULL,
    FOREIGN KEY (identification_id) REFERENCES plant_identifications(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS community_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    parent_comment_id INTEGER,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (post_id) REFERENCES community_posts(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_comment_id) REFERENCES community_comments(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS community_likes (
    post_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (post_id, user_id),
    FOREIGN KEY (post_id) REFERENCES community_posts(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS content_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reporter_id INTEGER NOT NULL,
    post_id INTEGER,
    comment_id INTEGER,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (reporter_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS botanist_conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    saved_plant_id INTEGER,
    title TEXT NOT NULL DEFAULT 'Botanical Consultation',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (saved_plant_id) REFERENCES saved_plants(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS botanist_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    sender TEXT NOT NULL, -- 'user' | 'assistant'
    message TEXT NOT NULL,
    image_path TEXT DEFAULT '',
    identification_id INTEGER,
    references_json TEXT DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (conversation_id) REFERENCES botanist_conversations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS placement_evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    saved_plant_id INTEGER NOT NULL,
    environment_json TEXT NOT NULL,
    recommendations_json TEXT NOT NULL,
    warnings_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (saved_plant_id) REFERENCES saved_plants(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS expert_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    saved_plant_id INTEGER,
    identification_id INTEGER,
    assigned_expert_id INTEGER,
    subject TEXT NOT NULL,
    question TEXT NOT NULL,
    image_path TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'submitted', -- 'submitted' | 'in_review' | 'answered'
    expert_response TEXT DEFAULT '',
    responded_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (saved_plant_id) REFERENCES saved_plants(id) ON DELETE SET NULL,
    FOREIGN KEY (assigned_expert_id) REFERENCES users(id) ON DELETE SET NULL
);
"""


def init_db(db_path: Optional[Path] = None) -> None:
    Config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()

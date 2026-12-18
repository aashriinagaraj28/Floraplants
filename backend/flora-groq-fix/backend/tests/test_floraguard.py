"""Comprehensive automated tests for Flora:
- Central PlantValidationService CV forensics & exact rejection messages
- Living rubber tree vs artificial rubber plant & printed media separation
- Live USDA PLANTS & BSI Medicinal Plant Database integration tests
- Soil moisture image estimation & exact disclaimer
- Full Flask REST API end-to-end workflows for all 12 features
"""
import io
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from config import Config  # noqa: E402
from db import init_db, get_connection  # noqa: E402
from services.plant_validation_service import EXACT_MESSAGES, SOIL_DISCLAIMER, PlantValidationService  # noqa: E402
from services.usda_service import USDAService  # noqa: E402
from services.bsi_medicinal_service import BSIMedicinalService, UNAVAILABLE_MEDICINAL_MSG  # noqa: E402
from app import create_app  # noqa: E402


@pytest.fixture()
def tmp_env(tmp_path):
    Config.DB_PATH = tmp_path / "test_flora.db"
    Config.UPLOAD_DIR = tmp_path / "uploads"
    Config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    init_db(Config.DB_PATH)
    app = create_app()
    app.config["TESTING"] = True
    return app, tmp_path


def _write_img(path: Path, arr: np.ndarray) -> Path:
    cv2.imwrite(str(path), arr)
    return path


def _make_living_plant_img(path: Path) -> Path:
    """Create a realistic organic green leaf texture with natural venation & variance."""
    rng = np.random.default_rng(42)
    img = np.zeros((400, 400, 3), dtype=np.uint8)
    # Earthy background
    img[:, :] = (35, 45, 55)
    # Rich multi-tone green foliage with veins
    yy, xx = np.ogrid[:400, :400]
    leaf = ((xx - 200) ** 2) / 140**2 + ((yy - 200) ** 2) / 110**2 <= 1.0
    noise = rng.integers(-22, 23, size=(400, 400, 3))
    base_g = np.zeros_like(img)
    base_g[:, :, 0] = 32  # B
    base_g[:, :, 1] = 128  # G
    base_g[:, :, 2] = 44  # R
    # Organic leaf veins
    for k in range(-120, 121, 22):
        cv2.line(base_g, (200, 200 + k // 2), (200 + 110, 200 + k), (55, 162, 68), 2)
        cv2.line(base_g, (200, 200 + k // 2), (200 - 110, 200 + k), (55, 162, 68), 2)
    img[leaf] = np.clip(base_g[leaf].astype(np.int16) + noise[leaf], 0, 255).astype(np.uint8)
    return _write_img(path, img)


def _make_blurry_img(path: Path) -> Path:
    img = _make_living_plant_img(path)
    arr = cv2.imread(str(img))
    blurred = cv2.GaussianBlur(arr, (45, 45), 18)
    return _write_img(path, blurred)


def _make_non_plant_img(path: Path) -> Path:
    """Neutral grey/blue everyday bag/object without botanical green/floral regions."""
    rng = np.random.default_rng(7)
    arr = np.full((360, 360, 3), (120, 105, 95), dtype=np.uint8)
    cv2.rectangle(arr, (80, 90), (280, 290), (85, 72, 65), -1)
    cv2.rectangle(arr, (130, 50), (230, 95), (70, 60, 55), 8)
    noise = rng.integers(-8, 9, size=arr.shape)
    arr = np.clip(arr.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    return _write_img(path, arr)


def _make_screen_photo_img(path: Path) -> Path:
    """Simulate a plant photograph displayed on a laptop/phone LCD pixel grid."""
    img = _make_living_plant_img(path)
    arr = cv2.imread(str(img))
    # Inject strong periodic RGB/LCD subpixel grid pattern (detectable by 2D FFT)
    arr[::3, :, :] = (arr[::3, :, :].astype(np.float32) * 0.45).astype(np.uint8)
    arr[:, ::3, :] = (arr[:, ::3, :].astype(np.float32) * 0.45).astype(np.uint8)
    cv2.rectangle(arr, (18, 18), (382, 382), (240, 240, 240), 6)
    return _write_img(path, arr)


def _make_artificial_plastic_img(path: Path) -> Path:
    """Flat synthetic green dye with strong specular plastic glare & minimal venation."""
    arr = np.full((360, 360, 3), (38, 42, 40), dtype=np.uint8)
    cv2.ellipse(arr, (180, 180), (120, 90), 0, 0, 360, (25, 175, 35), -1)
    # Glossy white plastic specular highlights inside foliage
    cv2.ellipse(arr, (150, 150), (45, 22), -20, 0, 360, (245, 250, 245), -1)
    cv2.ellipse(arr, (210, 200), (35, 16), 15, 0, 360, (245, 250, 245), -1)
    return _write_img(path, arr)


def _make_soil_img(path: Path, brightness: int, wet_sheen: bool = False) -> Path:
    rng = np.random.default_rng(11)
    # Brown earth BGR (low blue, mid green, higher red)
    b = max(10, int(brightness * 0.45))
    g = max(15, int(brightness * 0.7))
    r = min(210, max(20, int(brightness)))
    arr = np.full((320, 320, 3), (b, g, r), dtype=np.uint8)
    noise = rng.integers(-18, 19, size=arr.shape)
    arr = np.clip(arr.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    if wet_sheen:
        cv2.circle(arr, (120, 120), 42, (220, 225, 225), -1)
        cv2.circle(arr, (210, 190), 36, (215, 220, 220), -1)
    return _write_img(path, arr)


# ---------------------------------------------------------------------------
# 1. PlantValidationService CV Forensics & Rejection Message Tests
# ---------------------------------------------------------------------------
def test_validation_rejects_blurry_nonplant_screen_artificial(tmp_env):
    _, tmp = tmp_env

    blurry = PlantValidationService.validate_and_identify(_make_blurry_img(tmp / "blurry.jpg"))
    assert not blurry["valid"]
    assert blurry["status"] == "POOR_IMAGE_QUALITY"
    assert blurry["message"] == EXACT_MESSAGES["POOR_IMAGE_QUALITY"]

    non_plant = PlantValidationService.validate_and_identify(_make_non_plant_img(tmp / "bag.jpg"))
    assert not non_plant["valid"]
    assert non_plant["status"] == "NON_PLANT_OBJECT"
    assert non_plant["message"] == EXACT_MESSAGES["NON_PLANT_OBJECT"]

    screen = PlantValidationService.validate_and_identify(_make_screen_photo_img(tmp / "laptop_screen.jpg"))
    assert not screen["valid"]
    assert screen["status"] == "PRINTED_PLANT"
    assert screen["message"] == EXACT_MESSAGES["PRINTED_PLANT"]

    plastic = PlantValidationService.validate_and_identify(_make_artificial_plastic_img(tmp / "plastic.jpg"))
    assert not plastic["valid"]
    assert plastic["status"] == "ARTIFICIAL_PLANT"
    assert plastic["message"] == EXACT_MESSAGES["ARTIFICIAL_PLANT"]


@pytest.mark.parametrize(
    "category,expected_status",
    [
        ("ARTIFICIAL_PLANT", "ARTIFICIAL_PLANT"),
        ("PRINTED_PLANT", "PRINTED_PLANT"),
        ("NON_PLANT_OBJECT", "NON_PLANT_OBJECT"),
        ("POOR_IMAGE_QUALITY", "POOR_IMAGE_QUALITY"),
    ],
)
def test_validation_rejects_ai_flagged_fake_and_printed_inputs(tmp_env, category, expected_status):
    """Covers artificial rubber plants, printed shirts/bedsheets, book covers, phones, and bags."""
    _, tmp = tmp_env
    real_like = _make_living_plant_img(tmp / f"{category}.jpg")
    mock_ai = {
        "configured": True,
        "provider": "MockVision",
        "authenticity_category": category,
        "authenticity_reason": "Test category trigger",
        "species_confident": False,
    }
    with patch("services.plant_validation_service.AIVisionService.authenticate_and_identify_plant", return_value=mock_ai):
        res = PlantValidationService.validate_and_identify(real_like)
        assert not res["valid"]
        assert res["status"] == expected_status
        assert res["message"] == EXACT_MESSAGES[expected_status]


def test_validation_unknown_species_does_not_invent_name(tmp_env):
    _, tmp = tmp_env
    leaf = _make_living_plant_img(tmp / "unknown_leaf.jpg")
    mock_ai = {
        "configured": True,
        "provider": "MockVision",
        "authenticity_category": "REAL_LIVING_PLANT",
        "species_confident": False,
        "confidence": 0.31,
        "scientific_name": None,
        "common_name": None,
    }
    with patch("services.plant_validation_service.AIVisionService.authenticate_and_identify_plant", return_value=mock_ai):
        res = PlantValidationService.validate_and_identify(leaf)
        assert not res["valid"]
        assert res["status"] == "PLANT_DETECTED_BUT_UNIDENTIFIED"
        assert res["message"] == EXACT_MESSAGES["PLANT_DETECTED_BUT_UNIDENTIFIED"]
        assert res["identification"] is None


def test_living_rubber_tree_accepted_and_usda_verified(tmp_env):
    """Genuine living Ficus elastica (rubber tree) is accepted and verified via live USDA PLANTS."""
    _, tmp = tmp_env
    leaf = _make_living_plant_img(tmp / "ficus_elastica.jpg")
    mock_ai = {
        "configured": True,
        "provider": "MockVision",
        "authenticity_category": "REAL_LIVING_PLANT",
        "authenticity_reason": "Living glossy foliage with organic venation",
        "species_confident": True,
        "common_name": "Indian rubber tree",
        "scientific_name": "Ficus elastica",
        "botanical_family": "Moraceae",
        "synonyms": [],
        "confidence": 0.94,
        "botanical_description": "Evergreen broadleaf tree with glossy oblong leaves.",
        "characteristics": {"habit": "Tree", "foliage": "Glossy leathery leaves"},
    }
    with patch("services.plant_validation_service.AIVisionService.authenticate_and_identify_plant", return_value=mock_ai):
        res = PlantValidationService.validate_and_identify(leaf)
        assert res["valid"] is True
        assert res["status"] == "VALIDATED_AND_IDENTIFIED"
        assert res["identification"]["scientific_name"] == "Ficus elastica"
        assert res["usda_verification"]["usda_verified"] is True
        assert res["usda_verification"]["symbol"] == "FIEL"


# ---------------------------------------------------------------------------
# 2. Live Database Integrations: USDA PLANTS & BSI Medicinal Plant Database
# ---------------------------------------------------------------------------
def test_usda_missing_non_us_species_does_not_fabricate(tmp_env):
    res = USDAService.lookup("Nonexistentus botanicafakeus")
    assert res["usda_verified"] is False
    assert res["symbol"] is None
    assert "unavailable" in res["status_note"].lower() or "no matching" in res["status_note"].lower()


def test_bsi_medicinal_database_live_lookup(tmp_env):
    # Abelmoschus esculentus (Okra / Bhindi) is record #1 in BSI Medicinal Plant Database
    med = BSIMedicinalService.lookup("Abelmoschus esculentus")
    assert med["medicinal_verified"] is True
    assert "MALVACEAE" in med["botanical_family"].upper()
    assert med["source_name"] == "Botanical Survey of India (BSI) Medicinal Plant Database"
    assert len(med["traditional_uses"]) > 15

    # Non-medicinal / absent species must return exact unavailable message
    non_med = BSIMedicinalService.lookup("Nonexistentus nonmedicinalis")
    assert non_med["medicinal_verified"] is False
    assert non_med["message"] == UNAVAILABLE_MEDICINAL_MSG


# ---------------------------------------------------------------------------
# 3. Soil Moisture Image Estimation Tests
# ---------------------------------------------------------------------------
def test_soil_moisture_conditions_and_exact_disclaimer(tmp_env):
    _, tmp = tmp_env
    dry = PlantValidationService.analyze_soil_image(_make_soil_img(tmp / "dry.jpg", 165))
    assert dry["valid"] is True
    assert dry["estimated_condition"] == "Dry"
    assert dry["disclaimer"] == SOIL_DISCLAIMER

    mod = PlantValidationService.analyze_soil_image(_make_soil_img(tmp / "mod.jpg", 95))
    assert mod["valid"] is True
    assert mod["estimated_condition"] == "Moderately Moist"

    wet = PlantValidationService.analyze_soil_image(_make_soil_img(tmp / "wet.jpg", 45, wet_sheen=True))
    assert wet["valid"] is True
    assert wet["estimated_condition"] == "Wet"
    assert wet["excessively_wet_warning"] is True


# ---------------------------------------------------------------------------
# 4. End-to-End API Integration Tests Across All 12 Features
# ---------------------------------------------------------------------------
def test_end_to_end_api_workflows(tmp_env):
    app, tmp = tmp_env
    client = app.test_client()

    # Register user & verify clean empty states
    reg = client.post(
        "/api/auth/register",
        json={"username": "flora_tester", "email": "tester@example.com", "password": "Password123!", "full_name": "Flora Tester"},
    )
    assert reg.status_code == 201
    token = reg.get_json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Verify clean empty My Plants, Journal, and zero fake experts
    assert client.get("/api/plants", headers=headers).get_json()["plants"] == []
    assert client.get("/api/journal", headers=headers).get_json()["entries"] == []
    assert client.get("/api/experts", headers=headers).get_json()["experts"] == []

    # Theme persistence (Dark / Light / System)
    assert client.put("/api/settings", headers=headers, json={"theme": "light"}).status_code == 200
    assert client.get("/api/auth/me", headers=headers).get_json()["user"]["theme"] == "light"

    # Scan invalid non-plant image -> rejected and cannot be saved
    non_plant_path = _make_non_plant_img(tmp / "nonplant.jpg")
    with open(non_plant_path, "rb") as f:
        bad_scan = client.post("/api/scanner/identify", headers=headers, data={"image": (f, "bag.jpg")})
    assert bad_scan.status_code == 422
    bad_id = bad_scan.get_json()["identification_id"]
    assert client.post("/api/plants/save", headers=headers, json={"identification_id": bad_id}).status_code == 422

    # Scan real living plant (Abelmoschus esculentus) -> USDA + BSI verified
    real_path = _make_living_plant_img(tmp / "okra.jpg")
    mock_ai = {
        "configured": True,
        "provider": "MockVision",
        "authenticity_category": "REAL_LIVING_PLANT",
        "species_confident": True,
        "common_name": "Okra",
        "scientific_name": "Abelmoschus esculentus",
        "botanical_family": "Malvaceae",
        "synonyms": [],
        "confidence": 0.91,
        "botanical_description": "Warm-season annual herb.",
        "characteristics": {"habit": "Forb/herb"},
    }
    with patch("services.plant_validation_service.AIVisionService.authenticate_and_identify_plant", return_value=mock_ai):
        with open(real_path, "rb") as f:
            good_scan = client.post("/api/scanner/identify", headers=headers, data={"image": (f, "okra.jpg")})
    assert good_scan.status_code == 200
    good_json = good_scan.get_json()
    assert good_json["usda_verification"]["usda_verified"] is True

    # Save verified plant & enable public share
    save_res = client.post("/api/plants/save", headers=headers, json={"identification_id": good_json["identification_id"]})
    assert save_res.status_code == 201
    saved_id = save_res.get_json()["saved_plant_id"]

    share_res = client.post(f"/api/plants/{saved_id}/share", headers=headers, json={"enable": True}).get_json()
    assert client.get(f"/api/shared/{share_res['share_token']}").status_code == 200

    # Feature 9: BSI Medicinal verification on saved plant
    med_res = client.get(f"/api/plants/{saved_id}/medicinal", headers=headers)
    assert med_res.status_code == 200
    assert med_res.get_json()["medicinal_verified"] is True

    # Feature 4: Soil analysis with separate physical sensor reading
    wet_soil = _make_soil_img(tmp / "wet_soil.jpg", 45, wet_sheen=True)
    with open(wet_soil, "rb") as f:
        soil_res = client.post(
            f"/api/plants/{saved_id}/soil",
            headers=headers,
            data={"image": (f, "wet.jpg"), "physical_sensor_connected": "true", "physical_sensor_reading": "82.5", "physical_sensor_label": "Probe 1"},
        )
    assert soil_res.status_code == 201
    assert soil_res.get_json()["physical_sensor_reading"] == 82.5
    assert soil_res.get_json()["disclaimer"] == SOIL_DISCLAIMER

    # Feature 5: Smart Care Reminders aware of wet soil
    rem_res = client.post(
        "/api/reminders",
        headers=headers,
        json={"saved_plant_id": saved_id, "task_type": "watering", "title": "Check Okra soil", "due_at": "2026-12-18"},
    )
    assert rem_res.status_code == 201
    assert rem_res.get_json()["soil_warning"] is not None

    # Feature 6: Journal entry + rejection of non-plant photo in journal
    with open(non_plant_path, "rb") as f:
        bad_j = client.post(
            "/api/journal",
            headers=headers,
            data={"saved_plant_id": str(saved_id), "title": "Bad photo", "photo": (f, "bag.jpg")},
        )
    assert bad_j.status_code == 422

    # Feature 7: Community text post + rejection of non-plant photo in community
    assert client.post("/api/community/posts", headers=headers, data={"title": "Soil tip", "body": "Check drainage", "post_type": "discussion"}).status_code == 201
    with open(non_plant_path, "rb") as f:
        bad_comm = client.post(
            "/api/community/posts",
            headers=headers,
            data={"title": "Fake", "body": "Bag", "photo": (f, "bag.jpg")},
        )
    assert bad_comm.status_code == 422

    # Feature 10: Placement Advisor
    place = client.post(
        f"/api/plants/{saved_id}/placement",
        headers=headers,
        json={"setting": "outdoor", "sunlight": "direct", "temperature_c": 28, "humidity_pct": 55, "ventilation": "good"},
    )
    assert place.status_code == 200
    assert len(place.get_json()["recommended_locations"]) >= 1

    # Feature 12: Expert request
    exp_req = client.post(
        "/api/experts/requests",
        headers=headers,
        data={"subject": "Leaf spot check", "question": "Should I prune lower leaves?", "saved_plant_id": str(saved_id)},
    )
    assert exp_req.status_code == 201

"""Placement Advisor & Botanical Care Guide Helpers."""
import json
from typing import Any, Dict, List
from config import Config
from db import get_connection
from services.ai_vision_service import AIVisionService


def get_or_generate_care_guide(
    scientific_name: str,
    common_name: str,
    botanical_family: str,
    usda_record: Dict[str, Any],
) -> Dict[str, Any]:
    """Fetch cached species-specific care guide or generate via AI service (never generic fallback)."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM care_guides WHERE lower(scientific_name) = lower(?)",
            (scientific_name,),
        ).fetchone()
        if row:
            return {
                "available": True,
                "scientific_name": row["scientific_name"],
                "common_name": row["common_name"],
                "botanical_family": row["botanical_family"],
                "guide": json.loads(row["guide_json"]),
                "source_type": row["source_type"],
                "source_references": json.loads(row["source_references_json"]),
            }
    finally:
        conn.close()

    ai_res = AIVisionService.generate_care_guide(
        scientific_name=scientific_name,
        common_name=common_name,
        botanical_family=botanical_family,
        usda_record=usda_record,
    )
    if not ai_res.get("ok"):
        return {
            "available": False,
            "scientific_name": scientific_name,
            "common_name": common_name,
            "botanical_family": botanical_family,
            "error": ai_res.get("error", "Species-specific care guide unavailable."),
            "configured": ai_res.get("configured", False),
            "usda_facts": {
                "growth_habits": usda_record.get("growth_habits", []),
                "durations": usda_record.get("durations", []),
                "plant_group": usda_record.get("plant_group"),
                "source_url": usda_record.get("source_url", Config.USDA_SITE_URL),
            },
        }

    guide_data = ai_res["data"]
    refs = []
    if usda_record.get("usda_verified"):
        refs.append({"name": "USDA PLANTS Database", "url": usda_record.get("source_url")})
    refs.append({"name": f"AI Botanical Synthesis ({Config.GROQ_MODEL})", "url": None})

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT OR REPLACE INTO care_guides (
                scientific_name, common_name, botanical_family,
                guide_json, source_type, source_references_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                scientific_name,
                common_name,
                botanical_family,
                json.dumps(guide_data),
                "species_specific_ai_and_usda" if usda_record.get("usda_verified") else "species_specific_ai",
                json.dumps(refs),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "available": True,
        "scientific_name": scientific_name,
        "common_name": common_name,
        "botanical_family": botanical_family,
        "guide": guide_data,
        "source_type": "species_specific_ai_and_usda" if usda_record.get("usda_verified") else "species_specific_ai",
        "source_references": refs,
    }


def evaluate_placement(
    plant: Dict[str, Any],
    care_guide: Dict[str, Any],
    env: Dict[str, Any],
) -> Dict[str, Any]:
    """Evaluate indoor/outdoor room suitability using the identified plant's actual care requirements."""
    guide = care_guide.get("guide") or {}
    sci_name = plant.get("scientific_name") or "Unknown"
    common_name = plant.get("common_name") or sci_name

    sun_req = (guide.get("sunlight_requirements") or "").lower()
    temp_req = (guide.get("suitable_temperature") or "").lower()
    hum_req = (guide.get("humidity_requirements") or "").lower()

    setting = (env.get("setting") or "indoor").lower()  # indoor | outdoor
    light = (env.get("sunlight") or "medium_indirect").lower()  # direct | bright_indirect | medium_indirect | low_shade
    temp_c = float(env.get("temperature_c", 22))
    humidity = float(env.get("humidity_pct", 50))
    ventilation = (env.get("ventilation") or "moderate").lower()  # poor | moderate | good | drafty

    warnings: List[str] = []
    reasons: List[str] = []
    recommended_spots: List[Dict[str, Any]] = []

    # Evaluate light against species guide text
    wants_full_sun = any(k in sun_req for k in ["full sun", "direct sun", "6+ hours", "bright direct"])
    wants_shade = any(k in sun_req for k in ["shade", "low light", "avoid direct"])

    if not guide:
        warnings.append(
            f"Detailed sunlight/temperature profile for {common_name} ({sci_name}) is not cached yet; "
            "recommendations below reflect general constraints until species care data is loaded."
        )

    if wants_full_sun and light in ("low_shade", "medium_indirect"):
        warnings.append(f"{common_name} requires high light / direct sun ({guide.get('sunlight_requirements')}). Low/medium light may cause leggy growth.")
    elif wants_shade and light == "direct":
        warnings.append(f"{common_name} prefers indirect light or shade ({guide.get('sunlight_requirements')}). Harsh direct sun may scorch leaves.")
    else:
        reasons.append(f"Selected light level ({light.replace('_', ' ')}) aligns with {common_name}'s sunlight needs.")

    # Temperature check (parse numeric range if present in care guide)
    import re
    nums = [int(n) for n in re.findall(r"\b(\d{1,2})\b", temp_req) if 0 <= int(n) <= 45]
    if len(nums) >= 2:
        tmin, tmax = min(nums[0], nums[1]), max(nums[0], nums[1])
        if temp_c < tmin:
            warnings.append(f"Entered temperature ({temp_c}°C) is cooler than {common_name}'s preferred range (~{tmin}–{tmax}°C).")
        elif temp_c > tmax:
            warnings.append(f"Entered temperature ({temp_c}°C) exceeds {common_name}'s preferred range (~{tmin}–{tmax}°C).")
        else:
            reasons.append(f"Temperature ({temp_c}°C) falls comfortably inside {common_name}'s suitable range ({tmin}–{tmax}°C).")
    elif temp_c < 10 or temp_c > 35:
        warnings.append(f"Extreme ambient temperature ({temp_c}°C) requires caution for most non-dormant plants.")

    # Humidity check
    if "high" in hum_req and humidity < 45:
        warnings.append(f"{common_name} prefers higher humidity ({guide.get('humidity_requirements')}); {humidity}% may cause dry leaf tips.")
    elif "dry" in hum_req and humidity > 70:
        warnings.append(f"{common_name} prefers drier air ({guide.get('humidity_requirements')}); {humidity}% raises fungal risk.")
    else:
        reasons.append(f"Humidity ({humidity}%) is compatible with {common_name}'s requirements.")

    # Ventilation check
    if ventilation == "poor":
        warnings.append("Poor airflow increases risk of fungal leaf spots and root rot; choose a better-ventilated area.")
    elif ventilation == "drafty" and setting == "indoor":
        warnings.append("Strong cold/hot HVAC drafts can stress indoor foliage.")
    else:
        reasons.append(f"Ventilation ({ventilation}) supports healthy gas exchange.")

    # Build concrete spot recommendations tailored to species & environment
    if setting == "indoor":
        if wants_full_sun:
            recommended_spots.append({
                "location": "South- or West-Facing Sunny Window",
                "suitability": "Suitable" if light in ("direct", "bright_indirect") else "Needs More Light",
                "why": f"{common_name} thrives with strong daily light ({guide.get('sunlight_requirements') or 'high light'}).",
            })
            recommended_spots.append({
                "location": "Bedroom / Low-Light Corner",
                "suitability": "Unsuitable",
                "why": "Insufficient photon flux for sun-loving species.",
            })
        else:
            recommended_spots.append({
                "location": "Living Room (East/Filtered Bright Window)",
                "suitability": "Suitable" if light != "direct" else "Move Back From Glass",
                "why": f"Provides bright, diffused light and steady airflow suitable for {common_name}.",
            })
            recommended_spots.append({
                "location": "Bright Bathroom / Humid Shelf" if "high" in hum_req else "Bedroom Near Indirect Window",
                "suitability": "Suitable" if ventilation != "poor" else "Improve Airflow",
                "why": "Balances moderate ambient temperatures and humidity.",
            })
    else:
        if wants_full_sun:
            recommended_spots.append({
                "location": "Open Sunny Balcony / Patio",
                "suitability": "Suitable",
                "why": f"Matches {common_name}'s direct sunlight and natural airflow requirements.",
            })
        else:
            recommended_spots.append({
                "location": "Shaded Outdoor Porch / Under Tree Canopy",
                "suitability": "Suitable",
                "why": f"Protects {common_name} from harsh midday sun while maintaining natural ventilation.",
            })

    return {
        "scientific_name": sci_name,
        "common_name": common_name,
        "care_summary": {
            "sunlight": guide.get("sunlight_requirements") or "Unavailable",
            "temperature": guide.get("suitable_temperature") or "Unavailable",
            "humidity": guide.get("humidity_requirements") or "Unavailable",
        },
        "recommended_locations": recommended_spots,
        "suitability_reasons": reasons,
        "warnings": warnings,
    }

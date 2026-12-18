"""USDA PLANTS Database client with SQLite caching and honest verification status."""
import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import requests

from config import Config
from db import get_connection


def _strip_html(text: Optional[str]) -> str:
    if not text:
        return ""
    return re.sub(r"<[^>]+>", "", text).strip()


def _binomial(name: str) -> str:
    """Extract normalized genus + species (first two botanical words)."""
    cleaned = re.sub(r"[×x]\s+", "", _strip_html(name))
    parts = [p for p in re.split(r"\s+", cleaned.strip()) if p]
    if len(parts) >= 2:
        return f"{parts[0].lower()} {parts[1].lower()}"
    return cleaned.lower()


class USDAService:
    """Integrates with official USDA PLANTS web services (plantsservices.sc.egov.usda.gov)."""

    @staticmethod
    def lookup(scientific_name: str, synonyms: Optional[List[str]] = None) -> Dict[str, Any]:
        candidates = [scientific_name] + (synonyms or [])
        candidates = [c.strip() for c in candidates if c and c.strip()]
        if not candidates:
            return USDAService._unavailable("No scientific name provided for USDA verification.")

        # 1. Check local SQLite cache first
        conn = get_connection()
        try:
            for cand in candidates:
                row = conn.execute(
                    "SELECT * FROM usda_cache WHERE lower(query_name) = lower(?) ORDER BY id DESC LIMIT 1",
                    (cand,),
                ).fetchone()
                if row:
                    return USDAService._row_to_result(row)
        finally:
            conn.close()

        # 2. Query live USDA PLANTS API
        for cand in candidates:
            result = USDAService._query_live_usda(cand)
            if result.get("usda_verified"):
                USDAService._cache_result(cand, result)
                return result

        # Cache negative lookup for primary scientific name so we don't hammer USDA repeatedly
        unavailable = USDAService._unavailable(
            "No matching record found in USDA PLANTS Database (USDA PLANTS primarily covers the United States and its territories)."
        )
        USDAService._cache_result(scientific_name, unavailable)
        return unavailable

    @staticmethod
    def _query_live_usda(name: str) -> Dict[str, Any]:
        target_binomial = _binomial(name)
        try:
            resp = requests.get(
                f"{Config.USDA_API_BASE}/PlantSearch",
                params={"searchText": name},
                headers={"User-Agent": "FloraBotanicalApp/1.0"},
                timeout=8,
            )
            if resp.status_code != 200:
                return USDAService._unavailable(f"USDA API returned HTTP {resp.status_code}.")
            items = resp.json()
            if not isinstance(items, list) or not items:
                return USDAService._unavailable("No matching USDA PLANTS record found.")

            # Find exact binomial match first, then genus-species prefix match
            matched_plant = None
            for item in items:
                plant = item.get("Plant") if isinstance(item, dict) else None
                if not plant:
                    continue
                sci_clean = _strip_html(plant.get("ScientificName") or item.get("Text", ""))
                if _binomial(sci_clean) == target_binomial:
                    matched_plant = plant
                    break

            if not matched_plant:
                return USDAService._unavailable("No exact species match in USDA PLANTS Database.")

            symbol = matched_plant.get("Symbol")
            profile = {}
            if symbol:
                prof_resp = requests.get(
                    f"{Config.USDA_API_BASE}/PlantProfile",
                    params={"symbol": symbol},
                    headers={"User-Agent": "FloraBotanicalApp/1.0"},
                    timeout=8,
                )
                if prof_resp.status_code == 200:
                    profile = prof_resp.json() or {}

            sci_name = _strip_html(profile.get("ScientificName") or matched_plant.get("ScientificName"))
            common_name = profile.get("CommonName") or matched_plant.get("CommonName") or ""
            family_name = profile.get("FamilyName") or matched_plant.get("FamilyName") or ""
            usda_id = profile.get("Id") or matched_plant.get("Id")
            durations = profile.get("Durations") or []
            growth_habits = profile.get("GrowthHabits") or []
            native_statuses = profile.get("NativeStatuses") or []
            plant_group = profile.get("Group") or ""

            return {
                "usda_verified": True,
                "symbol": symbol,
                "usda_id": usda_id,
                "scientific_name": sci_name,
                "common_name": common_name,
                "family_name": family_name,
                "plant_group": plant_group,
                "durations": durations,
                "growth_habits": growth_habits,
                "native_statuses": native_statuses,
                "source_name": "USDA PLANTS Database",
                "source_url": f"{Config.USDA_SITE_URL}/home/plantProfile?symbol={symbol}" if symbol else Config.USDA_SITE_URL,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "status_note": f"Verified against USDA PLANTS Database (Symbol: {symbol}).",
                "raw": profile or matched_plant,
            }
        except requests.RequestException as exc:
            return USDAService._unavailable(f"USDA PLANTS lookup unavailable right now ({exc.__class__.__name__}).")

    @staticmethod
    def _unavailable(note: str) -> Dict[str, Any]:
        return {
            "usda_verified": False,
            "symbol": None,
            "usda_id": None,
            "scientific_name": None,
            "common_name": None,
            "family_name": None,
            "plant_group": None,
            "durations": [],
            "growth_habits": [],
            "native_statuses": [],
            "source_name": "USDA PLANTS Database",
            "source_url": Config.USDA_SITE_URL,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "status_note": note,
            "raw": {},
        }

    @staticmethod
    def _cache_result(query_name: str, result: Dict[str, Any]) -> None:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO usda_cache (
                    query_name, symbol, usda_id, scientific_name, common_name,
                    family_name, plant_group, duration, growth_habit, native_status,
                    synonyms_json, raw_json, verified, source_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    query_name,
                    result.get("symbol"),
                    result.get("usda_id"),
                    result.get("scientific_name"),
                    result.get("common_name"),
                    result.get("family_name"),
                    result.get("plant_group"),
                    json.dumps(result.get("durations", [])),
                    json.dumps(result.get("growth_habits", [])),
                    json.dumps(result.get("native_statuses", [])),
                    "[]",
                    json.dumps(result.get("raw", {})),
                    1 if result.get("usda_verified") else 0,
                    result.get("source_url", Config.USDA_SITE_URL),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _row_to_result(row) -> Dict[str, Any]:
        raw = {}
        try:
            raw = json.loads(row["raw_json"] or "{}")
        except json.JSONDecodeError:
            pass
        verified = bool(row["verified"])
        return {
            "usda_verified": verified,
            "symbol": row["symbol"],
            "usda_id": row["usda_id"],
            "scientific_name": row["scientific_name"],
            "common_name": row["common_name"],
            "family_name": row["family_name"],
            "plant_group": row["plant_group"],
            "durations": json.loads(row["duration"] or "[]"),
            "growth_habits": json.loads(row["growth_habit"] or "[]"),
            "native_statuses": json.loads(row["native_status"] or "[]"),
            "source_name": "USDA PLANTS Database",
            "source_url": row["source_url"],
            "retrieved_at": row["retrieved_at"],
            "status_note": (
                f"Verified against USDA PLANTS Database (Symbol: {row['symbol']})."
                if verified
                else "No matching record found in USDA PLANTS Database (USDA PLANTS primarily covers the United States and its territories)."
            ),
            "raw": raw,
        }

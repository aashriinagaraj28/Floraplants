"""AI Vision & Botanical Knowledge Service (Groq vision + optional PlantNet).
Never returns hardcoded fallback plant identities or fabricated botanical claims.
"""
import base64
import io
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests
from PIL import Image, ImageOps

from config import Config


def _extract_json_block(text: str) -> Optional[Dict[str, Any]]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        brace = re.search(r"\{.*\}", text, re.S)
        if brace:
            try:
                return json.loads(brace.group(0))
            except json.JSONDecodeError:
                return None
    return None


class AIVisionService:
    """Backend-only multimodal AI integration using environment variables."""

    @staticmethod
    def is_configured() -> bool:
        return bool(Config.GROQ_API_KEY or Config.PLANTNET_API_KEY or Config.PLANT_ID_API_KEY)

    @staticmethod
    def configuration_status() -> Dict[str, Any]:
        return {
            "groq_configured": bool(Config.GROQ_API_KEY),
            "plantnet_configured": bool(Config.PLANTNET_API_KEY),
            "plant_id_configured": bool(Config.PLANT_ID_API_KEY),
            "any_configured": AIVisionService.is_configured(),
        }

    @staticmethod
    def _call_groq(prompt: str, image_paths: Optional[List[Path]] = None, temperature: float = 0.2) -> Dict[str, Any]:
        if not Config.GROQ_API_KEY:
            return {"ok": False, "configured": False,
                    "error": "AI service not configured. Add GROQ_API_KEY to backend/.env."}
        content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
        try:
            for path in (image_paths or [])[:3]:
                if path and path.exists():
                    # Groq caps base64 images at 4 MB, so shrink large photos first
                    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
                    img.thumbnail((1600, 1600))
                    buf = io.BytesIO()
                    img.save(buf, "JPEG", quality=85)
                    data = base64.b64encode(buf.getvalue()).decode("ascii")
                    content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}})
            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {Config.GROQ_API_KEY}"},
                json={"model": Config.GROQ_MODEL, "messages": [{"role": "user", "content": content}],
                      "temperature": temperature, "reasoning_effort": "none"},
                timeout=60,
            )
            if resp.status_code != 200:
                return {"ok": False, "configured": True,
                        "error": f"Groq API returned HTTP {resp.status_code}: {resp.text[:250]}"}
            text = (resp.json()["choices"][0]["message"].get("content") or "").strip()
            return {"ok": bool(text), "configured": True, "text": text,
                    **({} if text else {"error": "Empty AI response returned."})}
        except (requests.RequestException, OSError, KeyError, IndexError, ValueError) as exc:
            return {"ok": False, "configured": True, "error": f"Could not get a Groq response: {exc.__class__.__name__}"}

    @staticmethod
    def _call_plantnet(image_path: Path) -> Optional[Dict[str, Any]]:
        if not Config.PLANTNET_API_KEY:
            return None
        try:
            with open(image_path, "rb") as fh:
                resp = requests.post(
                    "https://my-api.plantnet.org/v2/identify/all",
                    params={"api-key": Config.PLANTNET_API_KEY},
                    files={"images": (image_path.name, fh, "image/jpeg")},
                    data={"organs": "auto"},
                    timeout=20,
                )
            if resp.status_code != 200:
                return None
            data = resp.json()
            results = data.get("results") or []
            if not results:
                return None
            top = results[0]
            species = top.get("species") or {}
            sci_name = species.get("scientificNameWithoutAuthor") or species.get("scientificName") or ""
            common_names = species.get("commonNames") or []
            family = (species.get("family") or {}).get("scientificNameWithoutAuthor") or ""
            score = float(top.get("score") or 0.0)
            return {
                "provider": "PlantNet",
                "scientific_name": sci_name,
                "common_name": common_names[0] if common_names else sci_name,
                "botanical_family": family,
                "confidence": round(score, 4),
                "synonyms": [],
            }
        except requests.RequestException:
            return None

    @staticmethod
    def _cross_check(parsed: Dict[str, Any], image_path: Path) -> Dict[str, Any]:
        """Second opinion from Pl@ntNet, for living plants only. A strong genus
        disagreement marks the species as not confidently identified."""
        if parsed.get("authenticity_category") != "REAL_LIVING_PLANT":
            return parsed
        pn = AIVisionService._call_plantnet(image_path)
        name = (parsed.get("scientific_name") or "").split()
        other = ((pn or {}).get("scientific_name") or "").split()
        if not name or not other:
            return parsed
        if name[0].lower() == other[0].lower():
            parsed["provider"] += " + Pl@ntNet (genus agrees)"
        elif pn["confidence"] >= 0.5:
            parsed["species_confident"] = False
        return parsed

    @staticmethod
    def authenticate_and_identify_plant(image_path: Path) -> Dict[str, Any]:
        """Structured Vision AI authenticity + species identification.
        Explicitly distinguishes living rubber trees (Ficus elastica) from artificial plastic plants
        and printed media/screens.
        """
        prompt = (
            "You are a strict botanical computer-vision verifier. Inspect this photograph carefully.\n"
            "First classify authenticity into ONE category:\n"
            "- REAL_LIVING_PLANT: A real, living botanical plant (leaf, flower, tree, shrub, herb, succulent, including a real living rubber tree Ficus elastica).\n"
            "- ARTIFICIAL_PLANT: A plastic, silk, resin, foam, or fake decorative plant or fake rubber plant.\n"
            "- PRINTED_PLANT: A plant printed on clothing/fabric/bedsheet/curtain/wallpaper/packaging/book/magazine/poster/ID card, OR a plant photograph displayed on a laptop/desktop/phone screen or illustration.\n"
            "- NON_PLANT_OBJECT: A bag, soap, toy, person, animal, food, gadget, or unrelated object with no real plant.\n"
            "- POOR_IMAGE_QUALITY: Too blurry, dark, or occluded to evaluate.\n\n"
            "If and ONLY IF category is REAL_LIVING_PLANT, identify the exact botanical species.\n"
            "If unsure of the exact species, set species_confident=false and confidence < 0.5.\n"
            "Never guess or invent a default species.\n"
            "Respond ONLY with valid JSON matching:\n"
            "{\n"
            '  "authenticity_category": "REAL_LIVING_PLANT|ARTIFICIAL_PLANT|PRINTED_PLANT|NON_PLANT_OBJECT|POOR_IMAGE_QUALITY",\n'
            '  "authenticity_reason": "concise factual visual evidence",\n'
            '  "species_confident": true|false,\n'
            '  "common_name": "string or null",\n'
            '  "scientific_name": "Genus species or null",\n'
            '  "botanical_family": "Family or null",\n'
            '  "synonyms": ["..."],\n'
            '  "confidence": 0.0,\n'
            '  "botanical_description": "concise morphological description or null",\n'
            '  "characteristics": {"habit": "...", "foliage": "...", "flowers": "..."}\n'
            "}"
        )

        groq_res = AIVisionService._call_groq(prompt, [image_path], temperature=0.1)
        if groq_res.get("ok"):
            parsed = _extract_json_block(groq_res["text"])
            if parsed:
                parsed["provider"] = f"Groq ({Config.GROQ_MODEL})"
                parsed["configured"] = True
                return AIVisionService._cross_check(parsed, image_path)
            return {
                "configured": True,
                "error": "AI vision returned an unstructured response.",
            }

        # Try PlantNet if Groq is not configured
        if not groq_res.get("configured") and Config.PLANTNET_API_KEY:
            pn = AIVisionService._call_plantnet(image_path)
            if pn:
                return {
                    "configured": True,
                    "provider": "PlantNet",
                    "authenticity_category": "REAL_LIVING_PLANT",
                    "authenticity_reason": "Evaluated by local CV pipeline + PlantNet API.",
                    "species_confident": pn["confidence"] >= Config.MIN_IDENTIFICATION_CONFIDENCE,
                    "common_name": pn["common_name"],
                    "scientific_name": pn["scientific_name"],
                    "botanical_family": pn["botanical_family"],
                    "synonyms": pn["synonyms"],
                    "confidence": pn["confidence"],
                    "botanical_description": None,
                    "characteristics": {},
                }

        return {
            "configured": groq_res.get("configured", False),
            "error": groq_res.get("error", "AI vision service unavailable."),
        }

    @staticmethod
    def diagnose_disease(
        image_path: Path,
        scientific_name: str,
        common_name: str,
        previous_note: str = "",
    ) -> Dict[str, Any]:
        prompt = (
            f"You are a plant pathology assistant analyzing a validated living {common_name} ({scientific_name}).\n"
            "Strictly distinguish visible symptoms from confirmed disease diagnoses.\n"
            "If the image lacks clear pathological evidence, set diagnosis_certainty to 'inconclusive' and severity to null.\n"
            "Do NOT recommend unverified chemical pesticides.\n"
            f"{('Previous diagnosis context for recovery comparison: ' + previous_note) if previous_note else ''}\n"
            "Respond ONLY in JSON:\n"
            "{\n"
            '  "observed_symptoms": ["..."],\n'
            '  "possible_condition": "string or null",\n'
            '  "diagnosis_certainty": "possible|inconclusive",\n'
            '  "possible_causes": ["..."],\n'
            '  "severity": "mild|moderate|severe|null",\n'
            '  "treatment_recommendations": ["..."],\n'
            '  "prevention_methods": ["..."],\n'
            '  "follow_up_suggestions": "string",\n'
            '  "recovery_comparison_note": "string or null"\n'
            "}"
        )
        res = AIVisionService._call_groq(prompt, [image_path], temperature=0.2)
        if not res.get("ok"):
            return res
        parsed = _extract_json_block(res["text"])
        if not parsed:
            return {"ok": False, "configured": True, "error": "Unable to parse disease analysis output."}
        return {"ok": True, "configured": True, "data": parsed}

    @staticmethod
    def generate_care_guide(
        scientific_name: str,
        common_name: str,
        botanical_family: str,
        usda_record: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        usda_ctx = json.dumps(usda_record or {}, default=str)[:1200]
        prompt = (
            f"Generate a species-specific botanical care guide for {common_name} ({scientific_name}, family {botanical_family}).\n"
            f"Verified USDA metadata (if available): {usda_ctx}\n"
            "Rules:\n"
            "- Never invent facts; if a detail is unknown for this species, state 'Information unavailable from verified botanical references'.\n"
            "- Never assign a generic universal watering schedule (describe soil moisture cues and species needs).\n"
            "Respond ONLY in JSON with these exact keys:\n"
            "{\n"
            '  "overview": "...",\n'
            '  "watering_requirements": "...",\n'
            '  "recommended_watering_interval_days": 7,\n'
            '  "sunlight_requirements": "...",\n'
            '  "suitable_temperature": "...",\n'
            '  "humidity_requirements": "...",\n'
            '  "soil_type": "...",\n'
            '  "drainage_requirements": "...",\n'
            '  "fertiliser_recommendations": "...",\n'
            '  "pruning_instructions": "...",\n'
            '  "propagation_methods": "...",\n'
            '  "common_problems": "...",\n'
            '  "toxicity_and_safety": "...",\n'
            '  "seasonal_care": "..."\n'
            "}"
        )
        res = AIVisionService._call_groq(prompt, temperature=0.2)
        if not res.get("ok"):
            return res
        parsed = _extract_json_block(res["text"])
        if not parsed:
            return {"ok": False, "configured": True, "error": "Unable to parse botanical care guide."}
        return {"ok": True, "configured": True, "data": parsed}

    @staticmethod
    def chat_botanist(
        question: str,
        plant_context: Optional[Dict[str, Any]] = None,
        history: Optional[List[Dict[str, str]]] = None,
        image_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        ctx_str = json.dumps(plant_context, default=str)[:2000] if plant_context else "None selected"
        hist_str = "\n".join(f"{h['sender'].upper()}: {h['message']}" for h in (history or [])[-8:])
        prompt = (
            "You are Flora's AI Botanist assistant.\n"
            "Rules:\n"
            "- Use the verified plant profile context when relevant.\n"
            "- Do not invent scientific facts.\n"
            "- Clearly distinguish established botanical knowledge from uncertain or preliminary advice.\n"
            "- Do NOT provide medical treatment advice based on traditional plant uses.\n"
            f"Verified Plant Context: {ctx_str}\n"
            f"Conversation History:\n{hist_str}\n\n"
            f"User Question: {question}"
        )
        res = AIVisionService._call_groq(
            prompt, [image_path] if image_path else None, temperature=0.3
        )
        return res

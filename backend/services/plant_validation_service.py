"""Central PlantValidationService — Mandatory validation gate for all plant-dependent features.

Pipeline:
1. File integrity, extension, magic-byte & size checks
2. Dedicated OpenCV/NumPy CV Quality Gate (blur/Laplacian, exposure, contrast)
3. Dedicated OpenCV/NumPy Screen & Printed Media Forensics (2D FFT moire/halftone grid, rectangular screen/page frame)
4. Dedicated OpenCV/NumPy Botanical Presence & Artificiality Forensics (HSV chlorophyll/floral segmentation,
   plastic specular glare, synthetic dye uniformity, organic micro-texture entropy)
5. Vision AI Authenticity Cross-Check & Species Identification (only after passing CV stages 1-4)
6. USDA PLANTS Database Verification (never rejects valid non-US plants solely for USDA absence)
"""
from pathlib import Path
from typing import Any, Dict, Optional
import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from config import Config
from services.ai_vision_service import AIVisionService
from services.usda_service import USDAService


EXACT_MESSAGES = {
    "ARTIFICIAL_PLANT": "Artificial plant detected. Please upload a photograph of a real, living plant.",
    "PRINTED_PLANT": "Printed plant detected. This scanner only identifies real plants.",
    "NON_PLANT_OBJECT": "Invalid image. Please scan a real plant.",
    "POOR_IMAGE_QUALITY": "Image unclear. Please capture the plant in better lighting.",
    "PLANT_DETECTED_BUT_UNIDENTIFIED": "Plant detected, but its species could not be confidently identified. Please try another photograph.",
}

SOIL_DISCLAIMER = (
    "Estimated soil condition from image. For accurate soil moisture percentage, "
    "connect a physical soil moisture sensor."
)


class PlantValidationService:
    """Single source of truth for plant image validation and species verification."""

    @staticmethod
    def validate_upload_file(file_path: Path) -> Optional[Dict[str, Any]]:
        if not file_path.exists():
            return PlantValidationService._reject("NON_PLANT_OBJECT", {"reason": "Uploaded file missing."})

        size_bytes = file_path.stat().st_size
        if size_bytes == 0 or size_bytes > Config.MAX_UPLOAD_BYTES:
            return PlantValidationService._reject(
                "POOR_IMAGE_QUALITY",
                {"reason": f"Invalid file size ({size_bytes} bytes)."},
            )

        ext = file_path.suffix.lower().lstrip(".")
        if ext not in Config.ALLOWED_EXTENSIONS:
            return PlantValidationService._reject(
                "NON_PLANT_OBJECT",
                {"reason": f"Unsupported image format '.{ext}'."},
            )

        try:
            with Image.open(file_path) as im:
                im.verify()
            with Image.open(file_path) as im:
                width, height = im.size
        except (UnidentifiedImageError, OSError, ValueError):
            return PlantValidationService._reject(
                "POOR_IMAGE_QUALITY",
                {"reason": "Corrupted or unreadable image file."},
            )

        if width < 160 or height < 160:
            return PlantValidationService._reject(
                "POOR_IMAGE_QUALITY",
                {"reason": f"Image resolution too low ({width}x{height})."},
            )
        return None

    @staticmethod
    def run_cv_forensics(file_path: Path) -> Dict[str, Any]:
        """Dedicated OpenCV + NumPy computer-vision forensics pipeline."""
        bgr = cv2.imread(str(file_path))
        if bgr is None:
            return {"status": "POOR_IMAGE_QUALITY", "metrics": {"reason": "cv2 decode failed"}}

        # Resize to standardized analysis resolution while preserving aspect ratio
        h, w = bgr.shape[:2]
        scale = 512.0 / max(h, w)
        resized = cv2.resize(bgr, (max(64, int(w * scale)), max(64, int(h * scale))), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)

        # --- Stage 2: Image Quality & Lighting Check ---
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        mean_luma = float(np.mean(gray))
        std_luma = float(np.std(gray))
        clipped_white = float(np.mean(gray > 248))
        clipped_dark = float(np.mean(gray < 12))

        quality_metrics = {
            "laplacian_variance": round(lap_var, 2),
            "mean_luminance": round(mean_luma, 2),
            "luma_std": round(std_luma, 2),
            "clipped_white_ratio": round(clipped_white, 4),
            "clipped_dark_ratio": round(clipped_dark, 4),
        }

        if lap_var < 28.0 or mean_luma < 26.0 or mean_luma > 242.0 or std_luma < 14.0 or clipped_dark > 0.78:
            return {
                "status": "POOR_IMAGE_QUALITY",
                "metrics": {**quality_metrics, "cv_stage": "quality_gate"},
            }

        # --- Stage 3: Screen / Printed Media Forensics ---
        # 3A: 2D FFT periodic grid / moire / halftone peak detection
        gray_f = np.float32(gray) - np.mean(gray)
        fft = np.fft.fftshift(np.fft.fft2(gray_f))
        mag = np.log1p(np.abs(fft))
        cy, cx = mag.shape[0] // 2, mag.shape[1] // 2
        yy, xx = np.ogrid[: mag.shape[0], : mag.shape[1]]
        dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
        # Ignore DC & low-frequency natural border cross (radius <= 24 or near-DC cardinal lines),
        # while keeping high-frequency periodic LCD/halftone spikes even along horizontal/vertical axes.
        low_cardinal = ((np.abs(yy - cy) <= 2) | (np.abs(xx - cx) <= 2)) & (dist <= 60)
        mid_high = (dist > 24) & (dist < min(cy, cx) * 0.94) & (~low_cardinal)
        band_vals = mag[mid_high]
        fft_peak_ratio = 0.0
        if band_vals.size > 0:
            band_mean = float(np.mean(band_vals))
            band_std = float(np.std(band_vals)) + 1e-6
            # Strong isolated periodic spikes in mid-high frequency indicate LCD pixel grid or print halftone
            spike_fraction = float(np.mean(band_vals > (band_mean + 4.2 * band_std)))
            fft_max_z = float((np.max(band_vals) - band_mean) / band_std)
            fft_peak_ratio = round(fft_max_z, 2)
        else:
            spike_fraction = 0.0
            fft_max_z = 0.0

        # 3B: Rectangular screen bezel / book page / frame detection
        edges = cv2.Canny(gray, 60, 160)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        img_area = float(gray.shape[0] * gray.shape[1])
        has_screen_or_page_frame = False
        largest_rect_ratio = 0.0
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < img_area * 0.22 or area > img_area * 0.94:
                continue
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
            if len(approx) == 4 and cv2.isContourConvex(approx):
                x, y, rw, rh = cv2.boundingRect(approx)
                rect_fill = area / max(1.0, float(rw * rh))
                if rect_fill > 0.86:
                    largest_rect_ratio = max(largest_rect_ratio, area / img_area)
                    has_screen_or_page_frame = True

        screen_print_metrics = {
            **quality_metrics,
            "fft_max_z": fft_peak_ratio,
            "fft_spike_fraction": round(spike_fraction, 5),
            "largest_rect_ratio": round(largest_rect_ratio, 3),
            "rectangular_frame_detected": has_screen_or_page_frame,
        }

        if (fft_max_z > 6.2 and spike_fraction > 0.0005) or (has_screen_or_page_frame and fft_max_z > 4.8):
            return {
                "status": "PRINTED_PLANT",
                "metrics": {**screen_print_metrics, "cv_stage": "screen_or_print_forensics"},
            }

        # --- Stage 4: Botanical Presence & Artificiality Forensics ---
        h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

        # Botanical green foliage mask (OpenCV H in [0..179]: green/yellow-green ~ 25..95)
        green_mask = (h_ch >= 24) & (h_ch <= 96) & (s_ch >= 28) & (v_ch >= 28)
        # Floral petal chromatic mask (warm reds/oranges/yellows/pinks/purples with clear saturation)
        floral_mask = (((h_ch <= 23) | (h_ch >= 135)) & (s_ch >= 55) & (v_ch >= 45))
        plant_mask = green_mask | floral_mask

        green_ratio = float(np.mean(green_mask))
        floral_ratio = float(np.mean(floral_mask))
        botanical_ratio = float(np.mean(plant_mask))

        # Texture & plastic forensics inside botanical mask
        specular_plastic_ratio = 0.0
        hue_std_botanical = 0.0
        foliage_texture_energy = 0.0
        if np.sum(plant_mask) > 50:
            # Close interior specular glare holes inside foliage silhouette (plastic/silk highlights)
            closed_mask = cv2.morphologyEx(
                plant_mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((45, 45), np.uint8)
            ) > 0
            glare = closed_mask & (v_ch > 228) & (s_ch < 42)
            specular_plastic_ratio = float(np.sum(glare)) / float(np.sum(closed_mask) + 1)
            hue_std_botanical = float(np.std(h_ch[plant_mask]))
            lap_abs = np.abs(cv2.Laplacian(gray, cv2.CV_64F))
            foliage_texture_energy = float(np.mean(lap_abs[plant_mask]))

        botanical_metrics = {
            **screen_print_metrics,
            "green_ratio": round(green_ratio, 4),
            "floral_ratio": round(floral_ratio, 4),
            "botanical_ratio": round(botanical_ratio, 4),
            "specular_plastic_ratio": round(specular_plastic_ratio, 4),
            "hue_std_botanical": round(hue_std_botanical, 2),
            "foliage_texture_energy": round(foliage_texture_energy, 2),
        }

        # Reject obvious non-plant images (insufficient botanical chromatic evidence)
        if botanical_ratio < 0.045:
            return {
                "status": "NON_PLANT_OBJECT",
                "metrics": {**botanical_metrics, "cv_stage": "botanical_presence"},
            }

        # Reject strongly synthetic plastic/artificial foliage:
        # glossy plastic specular glare + flat molded surface (low micro-texture) + narrow dye hue spread
        if (
            (specular_plastic_ratio > 0.015 and foliage_texture_energy < 2.6)
            or (hue_std_botanical < 4.5 and foliage_texture_energy < 3.0)
        ):
            return {
                "status": "ARTIFICIAL_PLANT",
                "metrics": {**botanical_metrics, "cv_stage": "artificial_plastic_forensics"},
            }

        # Printed fabric / wallpaper pattern check: repeating periodic color structure over whole image
        if has_screen_or_page_frame and botanical_ratio >= 0.045 and foliage_texture_energy < 9.0:
            return {
                "status": "PRINTED_PLANT",
                "metrics": {**botanical_metrics, "cv_stage": "framed_print_check"},
            }

        return {
            "status": "VALID_REAL_PLANT",
            "metrics": {**botanical_metrics, "cv_stage": "cv_passed"},
        }

    @staticmethod
    def validate_and_identify(image_path: Path, require_identification: bool = True) -> Dict[str, Any]:
        """Full validation + botanical identification + USDA verification pipeline."""
        # 1. File validation
        upload_err = PlantValidationService.validate_upload_file(image_path)
        if upload_err:
            return upload_err

        # 2-4. Dedicated local OpenCV/NumPy CV forensics
        cv_result = PlantValidationService.run_cv_forensics(image_path)
        cv_status = cv_result["status"]
        cv_metrics = cv_result["metrics"]

        if cv_status != "VALID_REAL_PLANT":
            return PlantValidationService._reject(cv_status, cv_metrics)

        # 5. Vision AI authenticity cross-check + species identification
        ai_res = AIVisionService.authenticate_and_identify_plant(image_path)
        if not ai_res.get("configured"):
            # CV pipeline passed as a real botanical image, but no Vision AI key is configured
            return {
                "valid": False if require_identification else True,
                "cv_passed": True,
                "ai_configured": False,
                "status": "VALID_REAL_PLANT",
                "message": (
                    "Image passed local computer-vision plant quality and authenticity checks, "
                    "but live species identification requires GROQ_API_KEY (or PLANTNET_API_KEY) in backend/.env."
                ),
                "cv_metrics": cv_metrics,
                "identification": None,
                "usda_verification": None,
            }

        if ai_res.get("error"):
            return {
                "valid": False,
                "cv_passed": True,
                "ai_configured": True,
                "status": "AI_SERVICE_ERROR",
                "message": f"Botanical AI service error: {ai_res['error']}",
                "cv_metrics": cv_metrics,
                "identification": None,
                "usda_verification": None,
            }

        auth_cat = ai_res.get("authenticity_category", "NON_PLANT_OBJECT")
        if auth_cat in ("ARTIFICIAL_PLANT", "PRINTED_PLANT", "NON_PLANT_OBJECT", "POOR_IMAGE_QUALITY"):
            return PlantValidationService._reject(
                auth_cat,
                {**cv_metrics, "ai_authenticity_reason": ai_res.get("authenticity_reason", "")},
            )

        # Only genuine living plants proceed beyond here
        if not require_identification:
            return {
                "valid": True,
                "cv_passed": True,
                "ai_configured": True,
                "status": "VALID_REAL_PLANT",
                "message": "Genuine living plant verified.",
                "cv_metrics": cv_metrics,
                "identification": ai_res,
                "usda_verification": None,
            }

        confidence = float(ai_res.get("confidence") or 0.0)
        sci_name = (ai_res.get("scientific_name") or "").strip()
        species_confident = bool(ai_res.get("species_confident")) and confidence >= Config.MIN_IDENTIFICATION_CONFIDENCE and bool(sci_name)

        if not species_confident:
            return PlantValidationService._reject(
                "PLANT_DETECTED_BUT_UNIDENTIFIED",
                {
                    **cv_metrics,
                    "ai_confidence": confidence,
                    "ai_authenticity_reason": ai_res.get("authenticity_reason", ""),
                },
            )

        # 6. USDA PLANTS Database Verification
        synonyms = ai_res.get("synonyms") or []
        usda = USDAService.lookup(sci_name, synonyms=synonyms)

        return {
            "valid": True,
            "cv_passed": True,
            "ai_configured": True,
            "status": "VALIDATED_AND_IDENTIFIED",
            "message": "Genuine living plant validated and species identified.",
            "cv_metrics": cv_metrics,
            "identification": {
                "provider": ai_res.get("provider"),
                "common_name": ai_res.get("common_name") or usda.get("common_name") or sci_name,
                "scientific_name": sci_name,
                "botanical_family": ai_res.get("botanical_family") or usda.get("family_name") or "Unavailable",
                "synonyms": synonyms,
                "confidence": round(confidence, 4),
                "botanical_description": ai_res.get("botanical_description") or "",
                "characteristics": ai_res.get("characteristics") or {},
            },
            "usda_verification": usda,
        }

    @staticmethod
    def analyze_soil_image(image_path: Path, plant_watering_notes: str = "") -> Dict[str, Any]:
        """Dedicated CV pipeline for soil surface visual moisture estimation (Feature 4).
        Never claims an exact moisture percentage from an ordinary photograph.
        """
        upload_err = PlantValidationService.validate_upload_file(image_path)
        if upload_err:
            return {"valid": False, "message": upload_err["message"]}

        bgr = cv2.imread(str(image_path))
        if bgr is None:
            return {"valid": False, "message": EXACT_MESSAGES["POOR_IMAGE_QUALITY"]}

        resized = cv2.resize(bgr, (384, 384), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)

        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if lap_var < 20.0:
            return {"valid": False, "message": EXACT_MESSAGES["POOR_IMAGE_QUALITY"]}

        h_ch, s_ch, v_ch = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        # Soil regions tend to be brown/dark earth tones (H in [5..32], low-medium V) or dark wet organic soil
        soil_mask = ((h_ch <= 34) & (s_ch >= 12) & (v_ch <= 215)) | (v_ch < 70)
        soil_coverage = float(np.mean(soil_mask))
        if soil_coverage < 0.15:
            return {
                "valid": False,
                "message": "No clear soil surface detected in this photograph. Please photograph the potting soil directly.",
            }

        soil_v = v_ch[soil_mask]
        soil_s = s_ch[soil_mask]
        mean_v = float(np.mean(soil_v))
        mean_s = float(np.mean(soil_s))
        # Specular wet sheen inside soil region
        wet_sheen_ratio = float(np.mean((v_ch[soil_mask] > 185) & (s_ch[soil_mask] < 45)))
        # Surface cracking/graininess via local variance
        texture_var = float(np.var(gray[soil_mask]))

        if mean_v < 72.0 or wet_sheen_ratio > 0.05:
            condition = "Wet"
            excessively_wet = mean_v < 58.0 or wet_sheen_ratio > 0.09
            evidence = (
                f"Visible soil regions appear dark (mean brightness {mean_v:.0f}/255)"
                + (f" with surface moisture sheen ({wet_sheen_ratio*100:.1f}% reflective patches)" if wet_sheen_ratio > 0.03 else "")
                + ", consistent with saturated or recently watered soil."
            )
            guidance = (
                "Do not water right now. Allow the top layer to dry out and ensure drainage holes are clear."
                if excessively_wet
                else "Hold off on watering and recheck the soil 2–3 cm below the surface before adding water."
            )
        elif mean_v < 126.0:
            condition = "Moderately Moist"
            excessively_wet = False
            evidence = (
                f"Soil shows medium-dark earth coloration (brightness {mean_v:.0f}/255, saturation {mean_s:.0f}/255) "
                "without standing surface glare, indicating partial moisture retention."
            )
            guidance = (
                "Soil appears moderately moist visually. Perform a finger-test 2–3 cm deep before deciding to water."
            )
        else:
            condition = "Dry"
            excessively_wet = False
            evidence = (
                f"Visible soil surface appears pale/light-toned (brightness {mean_v:.0f}/255, texture variance {texture_var:.0f}), "
                "characteristic of dry topsoil."
            )
            guidance = (
                "Topsoil appears dry. Verify moisture 2–3 cm beneath the surface before watering according to this species' needs."
            )

        if plant_watering_notes:
            guidance += f" Species requirement reference: {plant_watering_notes}"

        return {
            "valid": True,
            "estimated_condition": condition,
            "excessively_wet_warning": excessively_wet,
            "visual_evidence": evidence,
            "watering_guidance": guidance,
            "disclaimer": SOIL_DISCLAIMER,
            "cv_soil_metrics": {
                "soil_coverage_ratio": round(soil_coverage, 3),
                "mean_brightness": round(mean_v, 1),
                "mean_saturation": round(mean_s, 1),
                "wet_sheen_ratio": round(wet_sheen_ratio, 4),
                "texture_variance": round(texture_var, 1),
            },
        }

    @staticmethod
    def _reject(status: str, metrics: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "valid": False,
            "cv_passed": False,
            "ai_configured": AIVisionService.is_configured(),
            "status": status,
            "message": EXACT_MESSAGES.get(status, EXACT_MESSAGES["NON_PLANT_OBJECT"]),
            "cv_metrics": metrics,
            "identification": None,
            "usda_verification": None,
        }

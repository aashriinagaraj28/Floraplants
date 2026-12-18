"""Botanical Survey of India (BSI) Medicinal Plant Database integration."""
import html
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import requests

from config import Config
from db import get_connection

UNAVAILABLE_MEDICINAL_MSG = (
    "This plant is not recognised as a medicinal plant in our available verified references. "
    "Medicinal information is unavailable."
)

UNIDENTIFIED_MEDICINAL_MSG = (
    "Medicinal plant identification is unavailable because the plant species could not be "
    "confidently identified. Please upload a clearer photograph."
)


def _clean_text(fragment: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", fragment)
    txt = html.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()


def _extract_binomial(scientific_raw: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", " ", scientific_raw)
    cleaned = re.sub(r"[^A-Za-z\s-]", " ", cleaned)
    parts = [p for p in cleaned.split() if p]
    if len(parts) >= 2:
        return f"{parts[0].lower()} {parts[1].lower()}"
    return cleaned.lower().strip()


class BSIMedicinalService:
    """Integrates directly with http://bsi.gov.in/page/en/medicinal-plant-database."""

    @staticmethod
    def ensure_index_synced() -> Dict[str, Any]:
        conn = get_connection()
        try:
            count = conn.execute("SELECT COUNT(*) FROM bsi_medicinal_index").fetchone()[0]
            if count > 0:
                return {"synced": True, "count": count, "source": "cache"}
        finally:
            conn.close()

        return BSIMedicinalService.sync_from_bsi()

    @staticmethod
    def sync_from_bsi() -> Dict[str, Any]:
        try:
            resp = requests.get(
                Config.BSI_MEDICINAL_URL,
                headers={"User-Agent": "FloraBotanicalApp/1.0"},
                timeout=20,
            )
            if resp.status_code != 200:
                return {"synced": False, "count": 0, "error": f"BSI returned HTTP {resp.status_code}"}

            table_match = re.search(
                r'<table[^>]*id="selectedColumn"[^>]*>(.*?)</table>',
                resp.text,
                re.S | re.I,
            )
            if not table_match:
                return {"synced": False, "count": 0, "error": "BSI medicinal table not found."}

            tbody_match = re.search(r"<tbody>(.*?)</tbody>", table_match.group(1), re.S | re.I)
            rows_html = tbody_match.group(1) if tbody_match else table_match.group(1)
            tr_blocks = re.findall(r"<tr[^>]*>(.*?)</tr>", rows_html, re.S | re.I)

            records = []
            for tr in tr_blocks:
                tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)
                if len(tds) < 4:
                    continue
                row_num_str = _clean_text(tds[0])
                row_num = int(row_num_str) if row_num_str.isdigit() else None
                sci_raw = _clean_text(tds[1])
                if not sci_raw:
                    continue
                sci_clean = _extract_binomial(sci_raw)
                family = _clean_text(tds[2])
                common_names = _clean_text(tds[3])
                detail_url = ""
                barcode = ""
                if len(tds) >= 5:
                    href_m = re.search(r'href="([^"]+)"', tds[4], re.I)
                    if href_m:
                        detail_url = html.unescape(href_m.group(1)).strip()
                        bc_m = re.search(r"link=([A-Za-z0-9_-]+)", detail_url)
                        if bc_m:
                            barcode = bc_m.group(1)
                records.append(
                    (
                        row_num,
                        sci_raw,
                        sci_clean,
                        family,
                        common_names,
                        barcode,
                        detail_url,
                        Config.BSI_MEDICINAL_URL,
                    )
                )

            if not records:
                return {"synced": False, "count": 0, "error": "No rows parsed from BSI table."}

            conn = get_connection()
            try:
                conn.execute("DELETE FROM bsi_medicinal_index")
                conn.executemany(
                    """
                    INSERT INTO bsi_medicinal_index (
                        row_number, scientific_name_raw, scientific_name_clean,
                        family, common_names, barcode, detail_url, source_url
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    records,
                )
                conn.commit()
            finally:
                conn.close()

            return {"synced": True, "count": len(records), "source": "live"}
        except requests.RequestException as exc:
            return {"synced": False, "count": 0, "error": str(exc)}

    @staticmethod
    def lookup(scientific_name: str, synonyms: Optional[List[str]] = None) -> Dict[str, Any]:
        if not scientific_name or not scientific_name.strip():
            return {
                "medicinal_verified": False,
                "message": UNAVAILABLE_MEDICINAL_MSG,
                "source_name": "Botanical Survey of India (BSI) Medicinal Plant Database",
                "source_url": Config.BSI_MEDICINAL_URL,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            }

        sync_info = BSIMedicinalService.ensure_index_synced()
        candidates = [_extract_binomial(scientific_name)]
        for syn in synonyms or []:
            b = _extract_binomial(syn)
            if b and b not in candidates:
                candidates.append(b)

        conn = get_connection()
        try:
            row = None
            for cand in candidates:
                if not cand:
                    continue
                row = conn.execute(
                    "SELECT * FROM bsi_medicinal_index WHERE scientific_name_clean = ? LIMIT 1",
                    (cand,),
                ).fetchone()
                if row:
                    break
        finally:
            conn.close()

        if not row:
            note = UNAVAILABLE_MEDICINAL_MSG
            if not sync_info.get("synced"):
                note = (
                    f"{UNAVAILABLE_MEDICINAL_MSG} "
                    f"(Reference database connection issue: {sync_info.get('error', 'unreachable')})"
                )
            return {
                "medicinal_verified": False,
                "message": note,
                "scientific_name": scientific_name,
                "source_name": "Botanical Survey of India (BSI) Medicinal Plant Database",
                "source_url": Config.BSI_MEDICINAL_URL,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            }

        # Fetch herbarium detail page for documented traditional uses if not cached yet
        uses_text = row["uses_text"] or ""
        collector = row["collector"] or ""
        country = row["country"] or ""
        detail_url = row["detail_url"] or ""

        if not row["detail_fetched"] and detail_url:
            detail_data = BSIMedicinalService._fetch_detail(detail_url)
            uses_text = detail_data.get("uses", "")
            collector = detail_data.get("collector", "")
            country = detail_data.get("country", "")
            conn = get_connection()
            try:
                conn.execute(
                    """
                    UPDATE bsi_medicinal_index
                    SET uses_text = ?, collector = ?, country = ?, detail_fetched = 1,
                        retrieved_at = datetime('now')
                    WHERE id = ?
                    """,
                    (uses_text, collector, country, row["id"]),
                )
                conn.commit()
            finally:
                conn.close()

        return {
            "medicinal_verified": True,
            "scientific_name": row["scientific_name_raw"],
            "scientific_name_clean": row["scientific_name_clean"],
            "botanical_family": row["family"] or "Unavailable in BSI record",
            "common_names": row["common_names"] or "Unavailable in BSI record",
            "barcode": row["barcode"] or "",
            "traditional_uses": uses_text or "Listed in BSI Medicinal Plant Database; detailed uses text unavailable on herbarium sheet.",
            "native_region_country": country or "Unavailable in BSI herbarium sheet",
            "collector": collector or "Unavailable in BSI herbarium sheet",
            "source_name": "Botanical Survey of India (BSI) Medicinal Plant Database",
            "source_url": row["source_url"],
            "detail_url": detail_url,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "safety_notice": (
                "Traditional medicinal uses documented in the BSI Economic Botany Herbarium are historical/ethnobotanical "
                "records and do not constitute clinically proven medical treatments. Consult a qualified healthcare professional."
            ),
        }

    @staticmethod
    def _fetch_detail(detail_url: str) -> Dict[str, str]:
        try:
            resp = requests.get(
                detail_url,
                headers={"User-Agent": "FloraBotanicalApp/1.0"},
                timeout=15,
            )
            if resp.status_code != 200:
                return {}
            body = resp.text
            # Remove PHP warning divs if present before parsing label fields
            idx = body.find("Family:")
            snippet = body[idx:] if idx != -1 else body
            text = _clean_text(snippet)

            def _extract_field(label: str, next_labels: List[str]) -> str:
                pattern = re.escape(label) + r"\s*(.*?)(?=" + "|".join(re.escape(n) for n in next_labels) + r"|$)"
                m = re.search(pattern, text, re.I)
                return m.group(1).strip(" :-|") if m else ""

            labels = ["Collector:", "Country:", "Locality:", "Uses:", "Vernacular Name:", "Notes:", "Copyright", "Back to"]
            return {
                "collector": _extract_field("Collector:", labels),
                "country": _extract_field("Country:", labels),
                "uses": _extract_field("Uses:", ["Vernacular Name:", "Notes:", "Copyright", "Back to", "Botanical Survey of India"]),
            }
        except requests.RequestException:
            return {}

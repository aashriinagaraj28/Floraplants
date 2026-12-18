"""Shared upload and JSON serialization helpers."""
import json
import uuid
from pathlib import Path
from typing import Optional
from werkzeug.utils import secure_filename

from config import Config


def save_uploaded_image(file_storage, subdir: str = "general") -> Optional[Path]:
    """Save an uploaded Werkzeug FileStorage safely inside Config.UPLOAD_DIR."""
    if not file_storage or not file_storage.filename:
        return None
    orig = secure_filename(file_storage.filename)
    ext = Path(orig).suffix.lower() or ".jpg"
    if ext.lstrip(".") not in Config.ALLOWED_EXTENSIONS:
        ext = ".jpg"
    target_dir = Config.UPLOAD_DIR / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    dest = target_dir / filename
    file_storage.save(str(dest))
    return dest


def upload_url_for(path: Path) -> str:
    rel = path.relative_to(Config.UPLOAD_DIR).as_posix()
    return f"/uploads/{rel}"


def safe_json_loads(raw: Optional[str], default):
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default

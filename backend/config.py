"""Backend configuration loaded from environment variables."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-change-in-production-flora-secret")
    DB_PATH = Path(os.environ.get("DB_PATH", str(BASE_DIR / "flora_guard.db")))
    UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", str(BASE_DIR / "uploads")))
    MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
    ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

    # AI / Vision Services (optional — honest unavailable state when unset)
    GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
    GROQ_MODEL = os.environ.get("GROQ_MODEL", "qwen/qwen3.8-27b").strip()
    PLANTNET_API_KEY = os.environ.get("PLANTNET_API_KEY", "").strip()
    PLANT_ID_API_KEY = os.environ.get("PLANT_ID_API_KEY", "").strip()

    # External Botanical & Disease Reference Databases
    USDA_API_BASE = "https://plantsservices.sc.egov.usda.gov/api"
    USDA_SITE_URL = "https://plants.sc.egov.usda.gov"
    BSI_MEDICINAL_URL = "https://bsi.gov.in/page/en/medicinal-plant-database"
    BSI_ARCHIVE_DETAIL_URL = "https://archive.bsi.gov.in/echoHerbarium-Details/en"
    UADA_DISEASE_URL = "https://plant-diseases.uada.edu"
    KAGGLE_DISEASE_DATASET_URL = "https://www.kaggle.com/datasets/vipoooool/new-plant-diseases-dataset"

    MIN_IDENTIFICATION_CONFIDENCE = float(os.environ.get("MIN_IDENTIFICATION_CONFIDENCE", "0.65"))

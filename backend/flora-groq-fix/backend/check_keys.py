"""Live test of both API keys: python check_keys.py"""
import requests
from config import Config
from services.ai_vision_service import AIVisionService

r = AIVisionService._call_groq("Reply with the single word OK")
print("Groq:", "WORKING" if r.get("ok") else r.get("error"))
try:
    p = requests.get("https://my-api.plantnet.org/v2/projects",
                     params={"api-key": Config.PLANTNET_API_KEY}, timeout=20)
    print("Pl@ntNet:", "WORKING" if p.status_code == 200 else f"HTTP {p.status_code}: {p.text[:200]}")
except requests.RequestException as e:
    print("Pl@ntNet: network error", e.__class__.__name__)

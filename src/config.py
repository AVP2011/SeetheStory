"""Paths, settings and the zero-cost allowlist."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA = ROOT / "data"
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
OUTPUT = ROOT / "output"
CACHE = ROOT / "work" / "cache"

# ZERO-RUPEE LOCK: only models with a free tier may be listed here.
# Re-check the provider's pricing page before adding any name.
GEMINI_MODELS = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
GROQ_MODELS = ["openai/gpt-oss-120b"]
CF_IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell"

FORMATS = {"16:9": (1920, 1080), "9:16": (1080, 1920)}
FPS = 30

def _voice(name, default):
    """US or British English voices only."""
    value = os.getenv(name, default)
    return value if value.startswith(("en-US-", "en-GB-")) else default


VOICE = _voice("VOICE_EN", "en-US-AvaMultilingualNeural")
MODELS = ROOT / "models"


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()

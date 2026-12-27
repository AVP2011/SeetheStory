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

VOICES = {
    "en": os.getenv("VOICE_EN", "en-US-AvaMultilingualNeural"),
    "hi": os.getenv("VOICE_HI", "hi-IN-SwaraNeural"),
    "es": os.getenv("VOICE_ES", "es-MX-DaliaNeural"),
    "fr": os.getenv("VOICE_FR", "fr-FR-YvetteNeural"),
    "de": os.getenv("VOICE_DE", "de-DE-TanjaNeural"),
    "pt": os.getenv("VOICE_PT", "pt-BR-FranciscaNeural"),
    "verse": "hi-IN-MadhurNeural",
}

ART_SUFFIX = (
    "warm sacred Indian digital painting, soft golden divine lighting, cinematic storybook art, "
    "respectful traditional iconography, ultra-detailed, no text, no watermarks"
)


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()

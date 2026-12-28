#!/usr/bin/env python3
"""Shows what is ready and what is still missing."""
import importlib.util
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def line(ok, text):
    print(("  OK      " if ok else "  MISSING ") + text)


print("Programs")
for tool in ("ffmpeg", "ffprobe"):
    line(bool(shutil.which(tool)), tool)
print("Python packages")
for mod in ("edge_tts", "requests", "pydantic", "PIL", "playwright", "dotenv"):
    line(importlib.util.find_spec(mod) is not None, mod)

from scripts import check_secrets  # noqa: E402
from src import tts  # noqa: E402
from src.config import FONTS, env  # noqa: E402

print("Fonts")
line(any(FONTS.glob("Montserrat*.ttf")), "Montserrat")
line(any(FONTS.glob("NotoSansDevanagari*.ttf")), "Noto Sans Devanagari")
print("Keys (values are never shown)")
for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "PEXELS_API_KEY", "PIXABAY_API_KEY", "CF_ACCOUNT_ID",
          "CF_API_TOKEN", "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"):
    line(bool(env(k)), k)
print("Backup voice (optional)")
line(importlib.util.find_spec("kokoro_onnx") is not None, "kokoro-onnx package")
line(tts.KOKORO_MODEL.exists() and tts.KOKORO_VOICES.exists(), "Kokoro model files")
print("Secrets")
line(check_secrets.run(staged=False) == 0, "no secret files or keys tracked by git")

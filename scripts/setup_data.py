#!/usr/bin/env python3
"""
python scripts/setup_data.py fonts            download the two free fonts
python scripts/setup_data.py kokoro           download the backup voice (about 350 MB)
python scripts/setup_data.py gita             import the Gita from gita/gita (Unlicense)
python scripts/setup_data.py chalisa          import data/source/hanuman_chalisa.txt
python scripts/setup_data.py approve gita     after YOU have checked the text
python scripts/setup_data.py approve hanuman
"""
import json
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA, FONTS = ROOT / "data", ROOT / "assets" / "fonts"
FONT_URLS = {
    "Montserrat.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/montserrat/Montserrat%5Bwght%5D.ttf",
    "NotoSansDevanagari.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/notosansdevanagari/NotoSansDevanagari%5Bwdth%2Cwght%5D.ttf",
}
GITA_URL = "https://raw.githubusercontent.com/gita/gita/main/data/verse.json"
# Verses per chapter. Chapter 13 is 34 or 35 depending on the edition.
COUNTS = [47, 72, 43, 42, 29, 47, 30, 28, 34, 42, 55, 20, 35, 27, 20, 24, 28, 78]


def get(url):
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    return r


def save(name, source, verses):
    path = DATA / name
    path.write_text(json.dumps({"approved_by_human": False, "source": source, "verses": verses},
                               indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(verses)} entries to {path}")
    for v in (verses[0], verses[len(verses) // 2], verses[-1]):
        print(f"\n--- {v['ref']} ---\n{v['text']}")
    print("\nCompare these and several others with a trusted printed edition (e.g. Gita Press),"
          "\nthen run the approve command.")


def fonts():
    FONTS.mkdir(parents=True, exist_ok=True)
    for name, url in FONT_URLS.items():
        (FONTS / name).write_bytes(get(url).content)
        print("Downloaded", name)


def kokoro():
    base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
    folder = ROOT / "models"
    folder.mkdir(exist_ok=True)
    for name in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
        if (folder / name).exists():
            continue
        print("Downloading", name)
        part = folder / (name + ".part")
        with requests.get(base + name, stream=True, timeout=600) as r:
            r.raise_for_status()
            with open(part, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        part.replace(folder / name)
    print("Done. Now: pip install -r requirements-voice.txt")


def gita():
    rows = get(GITA_URL).json()
    key = lambda r: (int(r.get("chapter_number") or r.get("chapter_id")), int(r["verse_number"]))
    verses = []
    for row in sorted(rows, key=key):
        chapter, number = key(row)
        text = re.sub(r"\n\s*\n+", "\n", row["text"]).strip()
        if not re.search(r"[\u0900-\u097F]", text):
            raise SystemExit(f"Verse {chapter}.{number} has no Devanagari text. Import stopped.")
        verses.append({"ref": f"Bhagavad Gita {chapter}.{number}", "chapter": chapter, "text": text})
    for chapter, expected in enumerate(COUNTS, 1):
        got = sum(v["chapter"] == chapter for v in verses)
        if got != expected and not (chapter == 13 and got == 34):
            raise SystemExit(f"Chapter {chapter} has {got} verses, expected {expected}. Import stopped.")
    save("bhagavad_gita.json", GITA_URL, verses)


def chalisa():
    src = DATA / "source" / "hanuman_chalisa.txt"
    if not src.exists():
        raise SystemExit(f"Create {src} first (format is in README step 3).")
    blocks = [b.strip() for b in re.split(r"\n\s*\n", src.read_text(encoding="utf-8-sig")) if b.strip()]
    if len(blocks) != 43:
        raise SystemExit(f"Expected 43 blocks (2 dohas, 40 chaupais, 1 doha), found {len(blocks)}.")
    refs = ["Opening Doha 1", "Opening Doha 2", *[f"Chaupai {i}" for i in range(1, 41)], "Closing Doha"]
    save("hanuman_chalisa.json", "user-supplied text",
         [{"ref": f"Hanuman Chalisa, {r}", "text": b} for r, b in zip(refs, blocks)])


def approve(which):
    path = DATA / {"gita": "bhagavad_gita.json", "hanuman": "hanuman_chalisa.json"}[which]
    data = json.loads(path.read_text(encoding="utf-8"))
    if input(f"Have you checked {path.name} against a trusted edition? Type YES: ") != "YES":
        raise SystemExit("Not approved.")
    data["approved_by_human"] = True
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print("Approved.")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["approve"] and len(args) == 2 and args[1] in ("gita", "hanuman"):
        approve(args[1])
    elif len(args) == 1 and args[0] in ("fonts", "kokoro", "gita", "chalisa"):
        {"fonts": fonts, "kokoro": kokoro, "gita": gita, "chalisa": chalisa}[args[0]]()
    else:
        print(__doc__)

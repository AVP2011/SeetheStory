"""Voiceover (edge-tts) and word-highlighted .ass captions."""
import asyncio
import json
import re
import subprocess

from .config import DATA, VOICES


def run(cmd, cwd=None):
    p = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, errors="replace")
    if p.returncode:
        raise RuntimeError(f"{cmd[0]} failed:\n{p.stderr[-2000:]}")
    return p.stdout


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "default=nw=1:nk=1", path]).strip())


def fix_pronunciation(text, lang):
    if lang != "en":
        return text
    swaps = json.loads((DATA / "pronunciation_map.json").read_text(encoding="utf-8"))
    for word, spoken in swaps.items():
        text = re.sub(rf"\b{re.escape(word)}\b", spoken, text, flags=re.I)
    return text


async def _speak(text, voice, rate, out):
    import edge_tts
    try:
        com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:  # older edge-tts
        com = edge_tts.Communicate(text, voice, rate=rate)
    words = []
    with open(out, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append((start, start + chunk["duration"] / 1e7, chunk["text"]))
    return words


def speak(text, voice_key, out_wav, offline=False):
    """Writes a 48 kHz WAV and returns [(start, end, word)]."""
    if offline:
        parts = text.split()
        words = [(i * 0.33, (i + 1) * 0.33, w) for i, w in enumerate(parts)]
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000",
             "-t", f"{len(parts) * 0.33 + 0.4:.2f}", "-af", "volume=-24dB", "-ac", "2", out_wav])
        return words

    mp3 = out_wav.with_suffix(".mp3")
    rate = "-8%" if voice_key == "verse" else "+0%"
    for attempt in range(3):
        try:
            words = asyncio.run(_speak(text, VOICES[voice_key], rate, mp3))
            break
        except Exception:
            if attempt == 2:
                raise
    pad = 0.6 if voice_key == "verse" else 0.3
    run(["ffmpeg", "-y", "-i", mp3, "-af", f"loudnorm=I=-16:TP=-1.5,apad=pad_dur={pad}",
         "-ar", "48000", "-ac", "2", out_wav])
    return words


def _time(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _clean(s):
    return s.replace("{", "(").replace("}", ")").replace("\\", "/").replace("\n", "\\N")


def write_ass(path, cues, verses, size, lang):
    """cues: [(start, end, word, is_verse)]; verses: [(start, end, text)]."""
    w, h = size
    portrait = h > w
    fs = 76 if portrait else 62
    margin_v = 480 if portrait else 90
    burst_size = 3 if portrait else 4
    font = "Noto Sans Devanagari" if lang == "hi" else "Montserrat"
    style = "Style: {n},{f},{s},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,{a},80,80,{m},1"
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,"
        "Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,"
        "MarginV,Encoding",
        style.format(n="Cap", f=font, s=fs, a=2, m=margin_v),
        style.format(n="Verse", f="Noto Sans Devanagari", s=fs, a=8, m=220 if portrait else 70),
        "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
    ]
    for start, end, text in verses:
        lines.append(f"Dialogue: 0,{_time(start)},{_time(end)},Verse,,0,0,0,,{_clean(text)}")

    spoken = [c for c in cues if not c[3]]  # the verse itself is already on screen
    for i in range(0, len(spoken), burst_size):
        burst = spoken[i:i + burst_size]
        for j, (start, end, _, _) in enumerate(burst):
            stop = burst[j + 1][0] if j + 1 < len(burst) else end
            text = " ".join(
                f"{{\\c&H00D7FF&}}{_clean(c[2].upper() if portrait else c[2])}{{\\c&HFFFFFF&}}"
                if k == j else _clean(c[2].upper() if portrait else c[2])
                for k, c in enumerate(burst))
            lines.append(f"Dialogue: 1,{_time(start)},{_time(max(stop, start + 0.05))},Cap,,0,0,0,,{text}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

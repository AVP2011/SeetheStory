"""Human review. Nothing is uploaded unless a person approves it in the dashboard."""
import json
from datetime import datetime
from pathlib import Path

from . import youtube
from .config import CACHE


def read(folder):
    path = Path(folder) / "review.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"status": "pending"}


def write(folder, status, **extra):
    data = {**read(folder), "status": status, "updated": datetime.now().isoformat(timespec="seconds"), **extra}
    (Path(folder) / "review.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def reject(folder, reason=""):
    if read(folder)["status"] == "uploaded":
        raise ValueError("Already uploaded. Remove it in YouTube Studio instead.")
    write(folder, "rejected", reason=reason[:500])


def approve(folder, synthetic=None, paid=False):
    """Uploads as private. synthetic is the reviewer's answer when the video has AI pictures."""
    folder = Path(folder)
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    status = read(folder)["status"]
    if meta.get("offline"):
        raise ValueError("This is an offline test video. It cannot be uploaded.")
    if status == "rejected":
        raise ValueError("This video was rejected.")
    if status == "uploaded" or (folder / "youtube_id.txt").exists():
        raise ValueError("Already uploaded.")
    if meta.get("synthetic_auto"):
        synthetic = True
    elif meta.get("has_ai_visuals"):
        if synthetic is None:
            raise ValueError("Answer the altered or synthetic content question first.")
    else:
        synthetic = False

    write(folder, "approved", containsSyntheticMedia=synthetic, hasPaidProductPlacement=paid, error="")
    try:
        video_id, warnings = youtube.upload(folder / "video.mp4", folder / meta["thumbnail"], meta,
                                            synthetic=synthetic, paid=paid)
    except Exception as e:
        write(folder, "approved", error=str(e)[:500])
        raise
    (folder / "youtube_id.txt").write_text(video_id, encoding="utf-8")
    write(folder, "uploaded", youtube_id=video_id, warnings=warnings)
    _prune_cache()
    return video_id, warnings


def _prune_cache():
    if not CACHE.exists():
        return
    cutoff = datetime.now().timestamp() - 86400
    for p in CACHE.iterdir():
        if p.is_file() and p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)

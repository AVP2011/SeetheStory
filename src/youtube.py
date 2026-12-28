"""YouTube upload using plain HTTPS (no Google client libraries). Always private."""
from pathlib import Path

import requests

from .config import env


def access_token():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": env("YOUTUBE_CLIENT_ID"), "client_secret": env("YOUTUBE_CLIENT_SECRET"),
        "refresh_token": env("YOUTUBE_REFRESH_TOKEN"), "grant_type": "refresh_token"}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(
            f"YouTube login failed: {r.text[:300]}\nIf it says invalid_grant, set the OAuth app to "
            "'In production' and run scripts/get_youtube_token.py again.")
    return r.json()["access_token"]


def upload_body(meta, synthetic, paid):
    return {
        "snippet": {"title": meta["title"][:100], "description": meta["description"][:4900],
                    "tags": meta["tags"][:15], "categoryId": str(meta.get("category_id", "27"))},
        # Private is fixed here on purpose. Make it public yourself in YouTube Studio.
        "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": bool(synthetic)},
        "paidProductPlacementDetails": {"hasPaidProductPlacement": bool(paid)},
    }


def check_echo(response, synthetic, paid):
    """Compares what YouTube says it saved with what was sent."""
    status = response.get("status", {})
    placement = response.get("paidProductPlacementDetails", {})
    warnings = []
    if status.get("privacyStatus") != "private":
        warnings.append("YouTube did not confirm the video is private. Check it in Studio now.")
    if status.get("containsSyntheticMedia", False) != bool(synthetic):
        warnings.append("Check the altered or synthetic content setting in Studio.")
    if placement.get("hasPaidProductPlacement", False) != bool(paid):
        warnings.append("Check the paid promotion setting in Studio.")
    return warnings


def upload(video: Path, thumb: Path, meta: dict, synthetic=False, paid=False):
    token = access_token()
    auth = {"Authorization": f"Bearer {token}"}
    body = upload_body(meta, synthetic, paid)
    start = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status,paidProductPlacementDetails",
        headers={**auth, "X-Upload-Content-Type": "video/mp4",
                 "X-Upload-Content-Length": str(video.stat().st_size)}, json=body, timeout=60)
    if start.status_code != 200:
        raise RuntimeError(f"YouTube refused the upload: {start.status_code} {start.text[:500]}")
    with open(video, "rb") as f:
        done = requests.put(start.headers["Location"], headers={**auth, "Content-Type": "video/mp4"},
                            data=f, timeout=1800)
    if done.status_code not in (200, 201):
        raise RuntimeError(f"YouTube upload failed: {done.status_code} {done.text[:500]}")
    result = done.json()
    video_id = result["id"]
    warnings = check_echo(result, synthetic, paid)

    mime = "image/jpeg" if thumb.suffix == ".jpg" else "image/png"
    t = requests.post(
        f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={video_id}",
        headers={**auth, "Content-Type": mime}, data=thumb.read_bytes(), timeout=120)
    if t.status_code != 200:
        warnings.append(f"Video is up, but the thumbnail was refused ({t.status_code}). "
                        "Verify your channel by phone at youtube.com/verify.")
    for warning in warnings:
        print("  WARNING:", warning)
    return video_id, warnings

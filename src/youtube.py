"""YouTube upload using plain HTTPS (no Google client libraries)."""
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


def upload(video: Path, thumb: Path, meta: dict):
    token = access_token()
    auth = {"Authorization": f"Bearer {token}"}
    body = {
        "snippet": {"title": meta["title"][:100], "description": meta["description"][:4900],
                    "tags": meta["tags"][:15], "categoryId": str(meta.get("category_id", "27"))},
        "status": {"privacyStatus": env("YOUTUBE_PRIVACY", "private"), "selfDeclaredMadeForKids": False},
    }
    start = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={**auth, "X-Upload-Content-Type": "video/mp4",
                 "X-Upload-Content-Length": str(video.stat().st_size)}, json=body, timeout=60)
    if start.status_code != 200:
        raise RuntimeError(f"YouTube refused the upload: {start.status_code} {start.text[:500]}")
    with open(video, "rb") as f:
        done = requests.put(start.headers["Location"], headers={**auth, "Content-Type": "video/mp4"},
                            data=f, timeout=1800)
    if done.status_code not in (200, 201):
        raise RuntimeError(f"YouTube upload failed: {done.status_code} {done.text[:500]}")
    video_id = done.json()["id"]

    mime = "image/jpeg" if thumb.suffix == ".jpg" else "image/png"
    t = requests.post(
        f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={video_id}",
        headers={**auth, "Content-Type": mime}, data=thumb.read_bytes(), timeout=120)
    if t.status_code != 200:
        print(f"Video is up, but the thumbnail was refused ({t.status_code}). "
              "Verify your channel by phone at youtube.com/verify.")
    return video_id

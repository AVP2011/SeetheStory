"""Stock clips and AI art, cached, with a gradient fallback so a run never dies."""
import base64
import hashlib
import io
import time
from urllib.parse import quote

import requests
from PIL import Image

from .config import ART_SUFFIX, CACHE, CF_IMAGE_MODEL, env


def _key(*parts):
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:24]


def _download(url, path, headers=None):
    with requests.get(url, headers=headers, stream=True, timeout=180) as r:
        r.raise_for_status()
        tmp = path.with_suffix(".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        tmp.replace(path)


def _pexels(query, size):
    if not env("PEXELS_API_KEY"):
        return None
    w, h = size
    r = requests.get("https://api.pexels.com/videos/search",
                     headers={"Authorization": env("PEXELS_API_KEY")},
                     params={"query": query, "per_page": 5,
                             "orientation": "portrait" if h > w else "landscape"}, timeout=60)
    r.raise_for_status()
    for video in r.json().get("videos", []):
        files = [f for f in video["video_files"] if f.get("width") and f.get("height")]
        files.sort(key=lambda f: abs(f["width"] - w) + abs(f["height"] - h))
        if files:
            return files[0]["link"]
    return None


def _pixabay(query, size):
    if not env("PIXABAY_API_KEY"):
        return None
    short_q = " ".join(query.split()[:4])[:100]
    r = requests.get("https://pixabay.com/api/videos/",
                     params={"key": env("PIXABAY_API_KEY"), "q": short_q, "per_page": 5,
                             "safesearch": "true"}, timeout=60)
    r.raise_for_status()
    for hit in r.json().get("hits", []):
        for name in ("large", "medium"):
            url = hit["videos"].get(name, {}).get("url")
            if url:
                return url
    return None


def _cloudflare(prompt):
    if not (env("CF_ACCOUNT_ID") and env("CF_API_TOKEN")):
        return None
    r = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{env('CF_ACCOUNT_ID')}/ai/run/{CF_IMAGE_MODEL}",
        headers={"Authorization": f"Bearer {env('CF_API_TOKEN')}"},
        json={"prompt": prompt[:2000], "steps": 4}, timeout=120)
    r.raise_for_status()
    return base64.b64decode(r.json()["result"]["image"])


def _pollinations(prompt):
    if not env("POLLINATIONS_API_KEY"):
        return None
    time.sleep(16)
    r = requests.get(f"https://gen.pollinations.ai/image/{quote(prompt[:800], safe='')}",
                     params={"model": "flux", "width": 1280, "height": 720},
                     headers={"Authorization": f"Bearer {env('POLLINATIONS_API_KEY')}"}, timeout=180)
    r.raise_for_status()
    return r.content


def gradient(path, seed, size):
    colors = [((255, 153, 51), (60, 16, 66)), ((20, 90, 140), (8, 12, 40)), ((30, 120, 90), (10, 25, 35))]
    top, bottom = colors[int(_key(seed), 16) % len(colors)]
    mask = Image.linear_gradient("L").resize(size)
    Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), mask).save(path)
    return path


def ai_image(prompt, size, spiritual=False, offline=False):
    CACHE.mkdir(parents=True, exist_ok=True)
    full = (f"{prompt}, {ART_SUFFIX}" if spiritual
            else f"{prompt}, vivid cinematic editorial illustration, sharp focus on subject, no text, no watermark")
    path = CACHE / f"{_key(full, str(size))}.png"
    if offline:
        return gradient(CACHE / f"offline_{_key(prompt, str(size))}.png", prompt, size)
    if path.exists():
        return path
    for source in (_cloudflare, _pollinations):
        try:
            data = source(full)
            if data:
                Image.open(io.BytesIO(data)).convert("RGB").save(path)
                return path
        except Exception as e:
            print(f"  image source {source.__name__} failed: {type(e).__name__}")
    print("  WARNING: no AI image available, using a plain gradient")
    return gradient(CACHE / f"fallback_{_key(full, str(size))}.png", prompt, size)


def wiki_image(query, size, offline=False):
    """Fetch a free-licensed (CC/PD) portrait or photo from Wikipedia REST summary."""
    if offline:
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{_key('wiki', query, str(size))}.png"
    if path.exists():
        return path
    try:
        headers = {"User-Agent": "StoryVideoFactory/1.0"}
        s = requests.get("https://en.wikipedia.org/w/api.php", headers=headers, params={
            "action": "query", "list": "search", "srsearch": query, "srlimit": 1, "format": "json"
        }, timeout=15).json()
        hits = s.get("query", {}).get("search", [])
        if not hits:
            return None
        title = hits[0]["title"].replace(" ", "_")
        r = requests.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(title)}", headers=headers, timeout=15)
        r.raise_for_status()
        img_url = (r.json().get("originalimage") or r.json().get("thumbnail") or {}).get("source")
        if not img_url:
            return None
        img_data = requests.get(img_url, headers=headers, timeout=30)
        img_data.raise_for_status()
        Image.open(io.BytesIO(img_data.content)).convert("RGB").save(path)
        return path
    except Exception:
        return None


def stock_video(query, size, offline=False):
    if offline:
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{_key('stock', query, str(size))}.mp4"
    if path.exists():
        return path
    for source in (_pexels, _pixabay):
        try:
            url = source(query, size)
            if url:
                _download(url, path)
                return path
        except Exception as e:
            print(f"  stock source {source.__name__} failed: {type(e).__name__}")
    return None

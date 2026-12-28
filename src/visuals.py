"""Pictures and clips. Every one comes back with a licence record saved beside it."""
import base64
import hashlib
import html
import io
import json
import re
import time
from urllib.parse import quote

import requests
from PIL import Image

from .config import CACHE, CF_IMAGE_MODEL, env

HEADERS = {"User-Agent": "SeetheStory/1.0 (+https://github.com/AVP2011/seethestory)"}
AI_SUFFIX = ("flat editorial illustration, clearly hand-drawn style, not photorealistic, "
             "no recognisable real people, no text, no watermark")
# Keep False while AI_SUFFIX asks for illustration. If you change the style to look like
# real photos or footage, set True so uploads are disclosed as altered or synthetic.
AI_STYLE_REALISTIC = False


def _key(*parts):
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:24]


def _sidecar(path):
    return path.with_name(path.name + ".json")


def _cached(path):
    """A cached file is only usable if its licence record is there too."""
    if path.exists() and _sidecar(path).exists():
        return path, json.loads(_sidecar(path).read_text(encoding="utf-8"))
    return None


def _save(path, record):
    _sidecar(path).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return path, record


def _download(url, path, headers=None):
    with requests.get(url, headers=headers or HEADERS, stream=True, timeout=180) as r:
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
        if files and video.get("url"):
            return files[0]["link"], {
                "type": "stock video", "provider": "Pexels", "page_url": video["url"],
                "author": video.get("user", {}).get("name", ""), "licence": "Pexels License",
                "licence_url": "https://www.pexels.com/license/"}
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
            if url and hit.get("pageURL"):
                return url, {
                    "type": "stock video", "provider": "Pixabay", "page_url": hit["pageURL"],
                    "author": hit.get("user", ""), "licence": "Pixabay Content License",
                    "licence_url": "https://pixabay.com/service/license-summary/"}
    return None


def stock_video(query, size, offline=False):
    if offline:
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{_key('stock', query, str(size))}.mp4"
    if hit := _cached(path):
        return hit
    for source in (_pexels, _pixabay):
        try:
            found = source(query, size)
            if found:
                _download(found[0], path)
                return _save(path, found[1])
        except Exception as e:
            print(f"  stock source {source.__name__} failed: {type(e).__name__}")
    return None


def free_licence(name):
    """Public domain, CC0 and CC BY only. Share-alike, non-commercial and no-derivatives are refused."""
    return bool(re.match(r"^(public domain|pd\b|cc0\b|cc[ -]by[ -]\d)", name.strip(), re.I))


def _plain(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()


def wiki_image(query, size, offline=False):
    """Lead picture of the matching Wikipedia article, only if Wikimedia Commons shows a free licence."""
    if offline:
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{_key('wiki', query, str(size))}.png"
    if hit := _cached(path):
        return hit
    try:
        found = requests.get("https://en.wikipedia.org/w/api.php", headers=HEADERS, timeout=20, params={
            "action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": 1,
            "prop": "pageimages", "piprop": "name", "format": "json"}).json()
        name = next(iter(found["query"]["pages"].values()))["pageimage"]
        # Asked of Commons, not Wikipedia: files that are only "fair use" are not there.
        info = requests.get("https://commons.wikimedia.org/w/api.php", headers=HEADERS, timeout=20, params={
            "action": "query", "titles": f"File:{name}", "prop": "imageinfo",
            "iiprop": "url|extmetadata", "iiurlwidth": 1920, "format": "json"}).json()
        image = next(iter(info["query"]["pages"].values()))["imageinfo"][0]
        meta = {k: v.get("value", "") for k, v in image.get("extmetadata", {}).items()}
        licence = _plain(meta.get("LicenseShortName", ""))
        if not free_licence(licence):
            print(f"  Wikimedia picture skipped (licence: {licence or 'unknown'})")
            return None
        data = requests.get(image.get("thumburl") or image["url"], headers=HEADERS, timeout=60)
        data.raise_for_status()
        Image.open(io.BytesIO(data.content)).convert("RGB").save(path)
        return _save(path, {
            "type": "photo or artwork", "provider": "Wikimedia Commons", "page_url": image["descriptionurl"],
            "author": _plain(meta.get("Artist", "")), "licence": licence,
            "licence_url": meta.get("LicenseUrl", ""), "restrictions": _plain(meta.get("Restrictions", "")),
            "attribution_required": licence.lower().startswith(("cc by", "cc-by"))})
    except Exception as e:
        print(f"  no Wikimedia picture: {type(e).__name__}")
        return None


def _cloudflare(prompt):
    if not (env("CF_ACCOUNT_ID") and env("CF_API_TOKEN")):
        return None
    r = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{env('CF_ACCOUNT_ID')}/ai/run/{CF_IMAGE_MODEL}",
        headers={"Authorization": f"Bearer {env('CF_API_TOKEN')}"},
        json={"prompt": prompt[:2000], "steps": 4}, timeout=120)
    r.raise_for_status()
    return base64.b64decode(r.json()["result"]["image"]), "Cloudflare Workers AI", CF_IMAGE_MODEL


def _pollinations(prompt):
    if not env("POLLINATIONS_API_KEY"):
        return None
    time.sleep(16)
    r = requests.get(f"https://gen.pollinations.ai/image/{quote(prompt[:800], safe='')}",
                     params={"model": "flux", "width": 1280, "height": 720},
                     headers={"Authorization": f"Bearer {env('POLLINATIONS_API_KEY')}"}, timeout=180)
    r.raise_for_status()
    return r.content, "Pollinations", "flux"


def gradient(path, seed, size):
    colors = [((255, 153, 51), (60, 16, 66)), ((20, 90, 140), (8, 12, 40)), ((30, 120, 90), (10, 25, 35))]
    top, bottom = colors[int(_key(seed), 16) % len(colors)]
    mask = Image.linear_gradient("L").resize(size)
    Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), mask).save(path)
    return path, {"type": "gradient", "provider": "generated by this program", "licence": "own work"}


def ai_image(prompt, size, offline=False):
    CACHE.mkdir(parents=True, exist_ok=True)
    full = f"{prompt}, {AI_SUFFIX}"
    path = CACHE / f"{_key(full, str(size))}.png"
    if offline:
        return gradient(CACHE / f"offline_{_key(prompt, str(size))}.png", prompt, size)
    if hit := _cached(path):
        return hit
    for source in (_cloudflare, _pollinations):
        try:
            found = source(full)
            if found:
                Image.open(io.BytesIO(found[0])).convert("RGB").save(path)
                return _save(path, {"type": "AI image", "provider": found[1], "model": found[2],
                                    "prompt": full, "licence": "generated; see the provider's terms"})
        except Exception as e:
            print(f"  image source {source.__name__} failed: {type(e).__name__}")
    print("  WARNING: no AI image available, using a plain gradient")
    return gradient(CACHE / f"fallback_{_key(full, str(size))}.png", prompt, size)

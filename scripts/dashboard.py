#!/usr/bin/env python3
"""Local ₹0 Factory Dashboard: review videos, then Approve or Reject. Listens on this computer only."""
import html
import json
import re
import secrets
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import review  # noqa: E402
from src.config import CACHE, CF_IMAGE_MODEL, GEMINI_MODELS, GROQ_MODELS, OUTPUT, VOICE, env  # noqa: E402

TOKEN = secrets.token_urlsafe(32)  # new each start; other web pages cannot know it
UPLOAD_LOCK = threading.Lock()
FILES = {"video.mp4": "video/mp4", "thumbnail.png": "image/png", "thumbnail.jpg": "image/jpeg"}


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return round(total / (1024 * 1024), 2)


def collect_stats():
    videos = []
    today = datetime.now().strftime("%Y%m%d")
    built_today = 0
    uploaded_today = 0
    uploaded_total = 0

    if OUTPUT.exists():
        for folder in sorted(OUTPUT.iterdir(), reverse=True):
            meta_file = folder / "meta.json"
            if not folder.is_dir() or not meta_file.exists():
                continue
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                continue
            yt_file = folder / "youtube_id.txt"
            yt_id = yt_file.read_text(encoding="utf-8").strip() if yt_file.exists() else ""
            is_today = folder.name.startswith(today)
            if is_today and not meta.get("offline"):
                built_today += 1
            if yt_id:
                uploaded_total += 1
                if is_today:
                    uploaded_today += 1
            vid_file = folder / "video.mp4"
            size_mb = round(vid_file.stat().st_size / (1024 * 1024), 2) if vid_file.exists() else 0.0
            videos.append({
                "folder": folder.name,
                "title": meta.get("title", folder.name),
                "topic": meta.get("topic", ""),
                "meta": meta,
                "review": review.read(folder),
                "offline": bool(meta.get("offline")),
                "yt_id": yt_id,
                "size_mb": size_mb,
                "scenes": len(meta.get("script", [])),
            })

    providers = [
        ("Google Gemini", "GEMINI_API_KEY", ", ".join(GEMINI_MODELS), "Free tier (no billing)"),
        ("Groq", "GROQ_API_KEY", ", ".join(GROQ_MODELS), "Free tier (no billing)"),
        ("Pixabay", "PIXABAY_API_KEY", "Stock Video API", "Free (100 req/min)"),
        ("Cloudflare Workers AI", "CF_API_TOKEN", CF_IMAGE_MODEL, "Free plan (10k Neurons/day)"),
        ("Edge TTS", None, VOICE, "Free (no key/billing)"),
        ("YouTube Data API v3", "YOUTUBE_REFRESH_TOKEN", "OAuth Desktop", "100 uploads/day (own quota bucket)"),
    ]
    return {
        "videos": videos,
        "total_built": len(videos),
        "built_today": built_today,
        "uploaded_total": uploaded_total,
        "uploaded_today": uploaded_today,
        "output_mb": _dir_size_mb(OUTPUT),
        "cache_mb": _dir_size_mb(CACHE),
        "providers": providers,
    }


def _e(value):
    return html.escape(str(value), quote=True)


def _link(url, text=None):
    safe = url if str(url).startswith("https://") else "#"
    return f'<a target="_blank" rel="noreferrer" href="{_e(safe)}">{_e(text or url)}</a>'


def _load(folder, name, default):
    try:
        return json.loads((OUTPUT / folder / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _card(v):
    folder, meta, state = v["folder"], v["meta"], v["review"]
    status = state["status"]
    data = _load(folder, "sources.json", {"sources": [], "claims": []})
    claims = "".join(f"<li>{_e(c['claim'])}<br><small>“{_e(c['quote'])}” · {_link(c['url'], 'source')}</small></li>"
                     for c in data["claims"])
    used = "".join(
        f"<li>{_e(x.get('used_in', ''))}: {_e(x.get('provider', ''))} · {_e(x.get('licence', ''))} "
        f"{_e(x.get('author', ''))} {_link(x['page_url'], 'page') if x.get('page_url') else ''} "
        f"<small>{_e(x.get('restrictions', ''))}</small></li>" for x in _load(folder, "licences.json", []))
    notes = "".join(f"<p class='warn'>{_e(n)}</p>" for n in
                    [state.get("error"), *state.get("warnings", [])] if n)

    actions = ""
    hidden = f'<input type="hidden" name="token" value="{TOKEN}"><input type="hidden" name="folder" value="{_e(folder)}">'
    if v["offline"]:
        actions = "<p><small>Offline test video. It cannot be uploaded.</small></p>"
    elif status in ("pending", "approved"):
        if meta.get("synthetic_auto"):
            question = "<p>This will be disclosed to YouTube as altered or synthetic.</p>"
        elif meta.get("has_ai_visuals"):
            question = ("<fieldset><legend>Do any AI pictures look like a real person, place or event?</legend>"
                        "<label><input type='radio' name='synthetic' value='yes' required> Yes (disclose)</label> "
                        "<label><input type='radio' name='synthetic' value='no'> No, clearly illustration</label></fieldset>")
        else:
            question = ""
        actions = (f"<form method='post' action='/approve'>{hidden}{question}"
                   "<p><label><input type='checkbox' name='paid' value='yes'> This video has a paid promotion</label></p>"
                   "<button class='go'>Approve and upload as private</button></form>"
                   f"<form method='post' action='/reject'>{hidden}<input name='reason' placeholder='Reason (optional)'> "
                   "<button class='no'>Reject</button></form>")
    link = _link("https://youtu.be/" + v["yt_id"]) if v["yt_id"] else ""
    player = (f"<video controls preload='metadata' src='/file?f={_e(folder)}&n=video.mp4'></video>"
              if v["size_mb"] else "")
    script = "".join(f"<li>{_e(line)}</li>" for line in meta.get("script", []))
    return (f"<div class='sec'><h2>{_e(v['title'])} <span class='pill {'ok' if status == 'uploaded' else ''}'>"
            f"{_e(status.upper())}</span></h2><small>{_e(v['topic'])} · {_e(folder)} · {v['size_mb']} MB</small>"
            f"<div class='row'>{player}<img src='/file?f={_e(folder)}&n={_e(meta.get('thumbnail', ''))}' alt='thumbnail'></div>"
            f"<h3>Script</h3><ol>{script}</ol><h3>Description</h3><pre>{_e(meta.get('description', ''))}</pre>"
            f"<details><summary>Claims and sources ({len(data['claims'])})</summary><ul>{claims}</ul></details>"
            f"<details><summary>Pictures, voice and licences</summary><ul>{used}</ul></details>"
            f"{notes}{link}{actions}</div>")


def render_html(message=""):
    s = collect_stats()
    prov_rows = "".join(
        f"<tr><td>{html.escape(name)}</td>"
        f"<td><span class='pill {'ok' if (key is None or env(key)) else 'off'}'>"
        f"{'FREE / ACTIVE' if (key is None or env(key)) else 'NOT SET'}</span></td>"
        f"<td><code>{html.escape(model)}</code></td>"
        f"<td>{html.escape(note)}</td></tr>"
        for name, key, model, note in s["providers"]
    )
    videos = "".join(_card(v) for v in s["videos"][:20]) or "<div class='sec'>No videos built yet.</div>"
    banner = f"<div class='sec warn'>{_e(message)}</div>" if message else ""

    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Story Video Factory — ₹0 Dashboard</title>
<style>
body{{font-family:system-ui,-apple-system,sans-serif;background:#0b0f19;color:#e5e7eb;margin:0;padding:28px}}
.wrap{{max-width:1100px;margin:0 auto}}
h1{{margin:0 0 6px;font-size:26px}} .sub{{color:#9ca3af;margin-bottom:24px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin-bottom:24px}}
.card{{background:#131a2a;border:1px solid #1f2937;border-radius:12px;padding:16px}}
.card .k{{font-size:12px;color:#9ca3af;text-transform:uppercase}} .card .v{{font-size:26px;font-weight:700;margin-top:6px}}
.zero{{color:#34d399}}
.sec{{background:#131a2a;border:1px solid #1f2937;border-radius:12px;padding:18px;margin-bottom:20px}}
.sec h2{{margin:0 0 12px;font-size:18px}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{text-align:left;padding:10px 8px;border-bottom:1px solid #1f2937;vertical-align:top}}
th{{color:#9ca3af;font-weight:600}}
.pill{{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:#374151;color:#e5e7eb}}
.pill.ok{{background:#064e3b;color:#6ee7b7}} .pill.off{{background:#3f1d2b;color:#fda4af}}
a{{color:#60a5fa}} code{{color:#fde68a;font-size:12px}} small{{color:#9ca3af}}
ul,ol{{margin:8px 0 0;padding-left:20px;line-height:1.7}}
video,img{{max-height:480px;max-width:100%;border-radius:8px}} img{{max-height:200px}}
.row{{display:flex;gap:16px;flex-wrap:wrap;margin-top:12px}} pre{{white-space:pre-wrap;word-break:break-word}}
.warn{{color:#fda4af}} fieldset{{border:1px solid #374151;border-radius:8px;margin:12px 0}} form{{margin:12px 0}}
button{{padding:10px 18px;border:0;border-radius:8px;font-weight:700;cursor:pointer}} .go{{background:#34d399}} .no{{background:#fda4af}}
input[name=reason]{{padding:8px;width:260px}}
</style></head><body><div class="wrap">
<h1>Story Video Factory — Local Dashboard</h1>
<div class="sub">Watch, check the sources, then decide. Uploads are always private.</div>

<div class="grid">
  <div class="card"><div class="k">Billing Cost</div><div class="v zero">₹0 / $0</div></div>
  <div class="card"><div class="k">Videos Built</div><div class="v">{s['total_built']} <small>({s['built_today']} today)</small></div></div>
  <div class="card"><div class="k">Uploaded to YouTube</div><div class="v">{s['uploaded_total']} <small>({s['uploaded_today']} today)</small></div></div>
  <div class="card"><div class="k">Disk Usage</div><div class="v">{s['output_mb']} MB <small>(cache {s['cache_mb']} MB)</small></div></div>
</div>

{banner}{videos}

<div class="sec">
  <h2>Free-Tier & Zero-Billing Guardrails</h2>
  <table><thead><tr><th>Service</th><th>Status</th><th>Allowlisted Free Model / Endpoint</th><th>Free Limit</th></tr></thead>
  <tbody>{prov_rows}</tbody></table>
</div>

<div class="sec">
  <h2>Before you make a video public</h2>
  <ul>
    <li>Watch it in YouTube Studio and check the altered content and paid promotion settings.</li>
    <li>If Studio will not let you switch it to Public, your API project needs YouTube's compliance audit.</li>
    <li>Add your own angle. YouTube can refuse monetisation for templated, mass-produced videos.</li>
  </ul>
</div>
</div></body></html>"""


def _folder(name):
    """Only real build folders directly inside output/."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name or ""):
        return None
    path = OUTPUT / name
    return path if (path / "meta.json").exists() else None


class Handler(BaseHTTPRequestHandler):
    def _local(self):
        """Blocks other sites from reaching this server through a look-alike host name."""
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _page(self, message="", code=200):
        body = render_html(message).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, query):
        folder, name = _folder(query.get("f", [""])[0]), query.get("n", [""])[0]
        if not folder or name not in FILES or not (folder / name).is_file():
            return self.send_error(404)
        path = folder / name
        size = path.stat().st_size
        start, end = 0, size - 1
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if match and any(match.groups()):
            first, last = match.groups()
            if first:
                start, end = int(first), min(int(last or end), end)
            else:
                start = max(0, size - int(last))
            if start > end:
                return self.send_error(416)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", FILES[name])
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0 and (chunk := f.read(min(65536, left))):
                self.wfile.write(chunk)
                left -= len(chunk)

    def do_GET(self):
        if not self._local():
            return self.send_error(403)
        url = urlparse(self.path)
        try:
            if url.path == "/file":
                return self._file(parse_qs(url.query))
            if url.path == "/":
                return self._page()
            self.send_error(404)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the browser stopped loading the video

    def do_POST(self):
        if not self._local():
            return self.send_error(403)
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= 4096:
            return self.send_error(400)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode("utf-8", "replace")).items()}
        if not secrets.compare_digest(form.get("token", "").encode(), TOKEN.encode()):
            return self.send_error(403, "Reload the dashboard and try again")
        folder = _folder(form.get("folder"))
        if not folder or self.path not in ("/approve", "/reject"):
            return self.send_error(404)
        try:
            with UPLOAD_LOCK:
                if self.path == "/reject":
                    review.reject(folder, form.get("reason", ""))
                    message = "Rejected. It will not be uploaded."
                else:
                    synthetic = {"yes": True, "no": False}.get(form.get("synthetic"))
                    video_id, warnings = review.approve(folder, synthetic, form.get("paid") == "yes")
                    message = f"Uploaded as private: https://youtu.be/{video_id} " + " ".join(warnings)
        except Exception as e:
            return self._page(str(e)[:500], 400)
        self._page(message)

    def log_message(self, *a):
        pass


def serve(port=8787):
    url = f"http://127.0.0.1:{port}"
    print(f"Dashboard running at {url} (Ctrl+C to stop)")
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    serve()

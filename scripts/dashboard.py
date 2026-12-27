#!/usr/bin/env python3
"""Local ₹0 Factory Dashboard: billing guardrails, video stats, and monetization checklist."""
import html
import json
import sys
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import CACHE, CF_IMAGE_MODEL, GEMINI_MODELS, GROQ_MODELS, OUTPUT, VOICES, env  # noqa: E402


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
                "mode": meta.get("mode", "explainer"),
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
        ("Edge TTS", None, VOICES.get("en", ""), "Free (no key/billing)"),
        ("YouTube Data API v3", "YOUTUBE_REFRESH_TOKEN", "OAuth Desktop", f"{uploaded_today * 1650} / 10,000 units today"),
    ]
    return {
        "videos": videos,
        "total_built": len(videos),
        "built_today": built_today,
        "uploaded_total": uploaded_total,
        "uploaded_today": uploaded_today,
        "yt_quota_used": uploaded_today * 1650,
        "output_mb": _dir_size_mb(OUTPUT),
        "cache_mb": _dir_size_mb(CACHE),
        "providers": providers,
        "auto_publish": env("AUTO_PUBLISH", "false"),
        "privacy": env("YOUTUBE_PRIVACY", "private"),
        "trending": env("USE_TRENDING", "false"),
    }


def render_html():
    s = collect_stats()
    prov_rows = "".join(
        f"<tr><td>{html.escape(name)}</td>"
        f"<td><span class='pill {'ok' if (key is None or env(key)) else 'off'}'>"
        f"{'FREE / ACTIVE' if (key is None or env(key)) else 'NOT SET'}</span></td>"
        f"<td><code>{html.escape(model)}</code></td>"
        f"<td>{html.escape(note)}</td></tr>"
        for name, key, model, note in s["providers"]
    )
    vid_rows = "".join(
        f"<tr><td><code>{html.escape(v['folder'])}</code></td>"
        f"<td>{html.escape(v['title'])}<br><small>{html.escape(v['topic'])}</small></td>"
        f"<td>{v['scenes']} scenes · {v['size_mb']} MB</td>"
        f"<td>{'<span class=\"pill off\">OFFLINE TEST</span>' if v['offline'] else ('<a target=\"_blank\" href=\"https://youtu.be/' + html.escape(v['yt_id']) + '\">youtu.be/' + html.escape(v['yt_id']) + '</a>' if v['yt_id'] else '<span class=\"pill\">LOCAL ONLY</span>')}</td></tr>"
        for v in s["videos"]
    ) or "<tr><td colspan='4'>No videos built yet.</td></tr>"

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
ul{{margin:8px 0 0;padding-left:20px;line-height:1.7}}
</style></head><body><div class="wrap">
<h1>Story Video Factory — Local Dashboard</h1>
<div class="sub">Zero-Rupee Billing Guardrail · Video Stats · Monetization Readiness (refreshes on reload)</div>

<div class="grid">
  <div class="card"><div class="k">Billing Cost</div><div class="v zero">₹0 / $0</div></div>
  <div class="card"><div class="k">Videos Built</div><div class="v">{s['total_built']} <small>({s['built_today']} today)</small></div></div>
  <div class="card"><div class="k">Uploaded to YouTube</div><div class="v">{s['uploaded_total']} <small>({s['uploaded_today']} today)</small></div></div>
  <div class="card"><div class="k">YouTube Quota Today</div><div class="v">{s['yt_quota_used']} <small>/ 10,000</small></div></div>
  <div class="card"><div class="k">Disk Usage</div><div class="v">{s['output_mb']} MB <small>(cache {s['cache_mb']} MB)</small></div></div>
</div>

<div class="sec">
  <h2>Free-Tier & Zero-Billing Guardrails</h2>
  <p><small>AUTO_PUBLISH: <code>{html.escape(s['auto_publish'])}</code> · YOUTUBE_PRIVACY: <code>{html.escape(s['privacy'])}</code> · USE_TRENDING: <code>{html.escape(s['trending'])}</code></small></p>
  <table><thead><tr><th>Service</th><th>Status</th><th>Allowlisted Free Model / Endpoint</th><th>Free Limit</th></tr></thead>
  <tbody>{prov_rows}</tbody></table>
</div>

<div class="sec">
  <h2>YouTube Monetization & Shorts Checklist</h2>
  <ul>
    <li><b>Phone Verification:</b> Verify at <a target="_blank" href="https://www.youtube.com/verify">youtube.com/verify</a> so custom thumbnails are accepted.</li>
    <li><b>Public Upload Check:</b> Switch your first private upload to <b>Public</b> in YouTube Studio before setting <code>YOUTUBE_PRIVACY=public</code>.</li>
    <li><b>YouTube Partner Program (Shorts):</b> 1,000 subscribers + 10M valid public Shorts views in 90 days (or 500 subs + 3M views for fan funding).</li>
    <li><b>Originality Rule:</b> Avoid repetitive template-only uploads — keep trending hooks fresh, add your own style in <code>src/llm.py</code>, and review titles/descriptions.</li>
  </ul>
</div>

<div class="sec">
  <h2>Generated Videos ({s['total_built']})</h2>
  <table><thead><tr><th>Folder</th><th>Title & Topic</th><th>Details</th><th>YouTube</th></tr></thead>
  <tbody>{vid_rows}</tbody></table>
</div>
</div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = render_html().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def serve(port=8787):
    url = f"http://127.0.0.1:{port}"
    print(f"Dashboard running at {url} (Ctrl+C to stop)")
    webbrowser.open(url)
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    serve()

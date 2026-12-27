#!/usr/bin/env python3
"""One-time: sign in to your channel and print the refresh token."""
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import env  # noqa: E402

REDIRECT = "http://127.0.0.1:8765"
state = secrets.token_urlsafe(16)
result = {}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        q = parse_qs(urlparse(self.path).query)
        if q.get("state") == [state] and "code" in q:
            result["code"] = q["code"][0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Done. Return to the terminal.")

    def log_message(self, *a):
        pass


if not (env("YOUTUBE_CLIENT_ID") and env("YOUTUBE_CLIENT_SECRET")):
    raise SystemExit("Put YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET in .env first.")
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
    "client_id": env("YOUTUBE_CLIENT_ID"), "redirect_uri": REDIRECT, "response_type": "code",
    "scope": "https://www.googleapis.com/auth/youtube.upload", "access_type": "offline",
    "prompt": "consent", "state": state})
print("Opening your browser. If it does not open, visit:\n" + url)
server = HTTPServer(("127.0.0.1", 8765), Handler)
webbrowser.open(url)
while "code" not in result:
    server.handle_request()
r = requests.post("https://oauth2.googleapis.com/token", data={
    "code": result["code"], "client_id": env("YOUTUBE_CLIENT_ID"),
    "client_secret": env("YOUTUBE_CLIENT_SECRET"), "redirect_uri": REDIRECT,
    "grant_type": "authorization_code"}, timeout=60)
r.raise_for_status()
print("\nAdd this line to .env (keep it secret):\nYOUTUBE_REFRESH_TOKEN=" + r.json()["refresh_token"])

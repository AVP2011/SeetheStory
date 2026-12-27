"""Optional: play a finished video as a live stream to Twitch / Kick.

Run from your own computer only, not from GitHub Actions.
Label Twitch streams "Rerun". Kick may refuse verification to channels that stream recordings.
"""
import os
import subprocess

from .config import env


def stream(video):
    if os.getenv("GITHUB_ACTIONS"):
        raise SystemExit("Streaming from GitHub Actions is disabled (see README).")
    targets = []
    if env("TWITCH_STREAM_KEY"):
        targets.append(f"rtmp://live.twitch.tv/app/{env('TWITCH_STREAM_KEY')}")
    if env("KICK_STREAM_KEY"):
        if not env("KICK_RTMP_URL"):
            raise SystemExit("Copy the Stream URL from your Kick dashboard into KICK_RTMP_URL.")
        targets.append(f"{env('KICK_RTMP_URL').rstrip('/')}/{env('KICK_STREAM_KEY')}")
    if not targets:
        raise SystemExit("No stream key set.")
    tee = "|".join(f"[f=flv:onfail=ignore]{t}" for t in targets)
    p = subprocess.run([
        "ffmpeg", "-loglevel", "error", "-re", "-i", str(video), "-map", "0:v", "-map", "0:a",
        "-c:v", "libx264", "-preset", "veryfast", "-b:v", "4500k", "-maxrate", "4500k",
        "-bufsize", "9000k", "-pix_fmt", "yuv420p", "-g", "60", "-c:a", "aac", "-b:a", "128k",
        "-ar", "44100", "-flags", "+global_header", "-f", "tee", tee])
    if p.returncode:  # never echo the command: it contains stream keys
        raise SystemExit("Streaming failed.")

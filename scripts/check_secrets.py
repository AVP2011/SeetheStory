#!/usr/bin/env python3
"""Fails if git tracks (or is about to commit) a secret file or something shaped like a key.
Values are never printed. A pattern check can miss things, so still look before you push.

    python scripts/check_secrets.py            every tracked file
    python scripts/check_secrets.py --staged   only what is about to be committed
"""
import fnmatch
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BAD_NAMES = (".env", ".env.*", "*.pem", "*.key", "client_secret*.json", "credentials*.json", "token*.json")
PATTERNS = {
    "Google API key": r"AIza[0-9A-Za-z_-]{35}",
    "Google OAuth secret": r"GOCSPX-[0-9A-Za-z_-]{20,}",
    "Google token": r"(ya29\.[0-9A-Za-z_-]{20,}|1//0[0-9A-Za-z_-]{30,})",
    "Groq key": r"gsk_[0-9A-Za-z]{30,}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "filled-in key": r"(?m)^[ \t]*[A-Z0-9_]*(KEY|TOKEN|SECRET)[A-Z0-9_]*=[ \t]*[0-9A-Za-z_\-/.]{16,}[ \t]*$",
}


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def run(staged=False):
    try:
        listing = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z") if staged \
            else _git("ls-files", "-z")
    except (OSError, subprocess.CalledProcessError):
        print("check_secrets: not a git folder, or git is missing")
        return 1
    found = []
    for name in filter(None, listing.decode("utf-8", "replace").split("\0")):
        base = name.rsplit("/", 1)[-1]
        if base != ".env.example" and any(fnmatch.fnmatch(base, p) for p in BAD_NAMES):
            found.append(f"{name}: secret file")
        if staged:
            data = _git("show", f":{name}")
        else:
            path = ROOT / name
            data = path.read_bytes() if path.is_file() else b""
        if b"\0" in data[:2000]:
            continue
        text = data.decode("utf-8", "replace")
        found += [f"{name}: looks like a {label}" for label, p in PATTERNS.items() if re.search(p, text)]
    for item in found:
        print("SECRET CHECK FAILED -", item)
    return 1 if found else 0


if __name__ == "__main__":
    code = run("--staged" in sys.argv)
    print("Secret check passed." if code == 0 else "Remove these before committing.")
    sys.exit(code)

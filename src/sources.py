"""Fetches the source pages for a story and checks every claim against them."""
import re
import unicodedata
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import requests

# US and UK reference sources only. Add a domain here only if you trust its editing.
ALLOWED_SUFFIXES = (".gov", ".gov.uk", ".ac.uk", ".edu")
ALLOWED_DOMAINS = (
    "britannica.com", "bbc.co.uk", "bbc.com", "sciencefocus.com", "sciencemuseum.org.uk",
    "sciencemuseumgroup.org.uk", "rmg.co.uk", "bl.uk", "nationalarchives.gov.uk", "si.edu", "loc.gov",
    "history.com", "nationalgeographic.com", "rnib.org.uk", "invent.org", "smithsonianmag.com",
    "computerhistory.org",
)
HEADERS = {"User-Agent": "SeetheStory/1.0 (+https://github.com/AVP2011/seethestory)"}
MAX_BYTES = 3_000_000
MIN_TEXT = 500
MIN_QUOTE = 20


def allowed(url):
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host or parts.username:
        return False
    if host.endswith(ALLOWED_SUFFIXES):
        return True
    return any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS)


class _Text(HTMLParser):
    SKIP = {"script", "style", "nav", "header", "footer", "aside", "noscript", "form", "svg"}
    KEEP = {"p", "li", "h1", "h2", "h3", "blockquote", "td", "figcaption"}

    def __init__(self):
        super().__init__()
        self.skip = self.keep = 0
        self.parts, self.title, self._in_title = [], "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.KEEP:
            self.keep += 1
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.KEEP:
            self.keep = max(0, self.keep - 1)
            self.parts.append("\n")
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self.keep and not self.skip:
            self.parts.append(data)


def extract(page_html):
    parser = _Text()
    parser.feed(page_html)
    lines = (re.sub(r"\s+", " ", line).strip() for line in "".join(parser.parts).split("\n"))
    return parser.title.strip(), "\n".join(line for line in lines if line)


def fetch(url):
    """Returns {url, title, text}. Every redirect must stay on an allowed site."""
    for _ in range(6):
        if not allowed(url):
            raise ValueError(f"not an allowed US/GB source: {url}")
        with requests.get(url, headers=HEADERS, timeout=30, stream=True, allow_redirects=False) as r:
            if r.status_code in (301, 302, 303, 307, 308):
                url = urljoin(url, r.headers.get("Location", ""))
                continue
            r.raise_for_status()
            if "html" not in r.headers.get("Content-Type", ""):
                raise ValueError("source is not a web page")
            body = b""
            for chunk in r.iter_content(65536):
                body += chunk
                if len(body) > MAX_BYTES:
                    break
            encoding = r.encoding if "charset" in r.headers.get("Content-Type", "").lower() else "utf-8"
        title, text = extract(body.decode(encoding or "utf-8", errors="replace"))
        if len(text) < MIN_TEXT:
            raise ValueError("too little readable text on the page")
        return {"url": url, "title": title or url, "text": text}
    raise ValueError("too many redirects")


def fetch_all(urls, per_source=7000, total=14000):
    """Reads what it can. Raises if not one source is usable."""
    sources, errors = [], []
    for url in urls:
        try:
            src = fetch(url)
            src["text"] = src["text"][:min(per_source, total - sum(len(s["text"]) for s in sources))]
            if src["text"]:
                sources.append({"id": len(sources) + 1, **src})
        except (requests.RequestException, ValueError) as e:
            errors.append(f"{url}: {str(e)[:150]}")
    for error in errors:
        print("  source skipped:", error)
    if not sources:
        raise SourceError("No usable source.\n" + "\n".join(errors))
    return sources


class SourceError(RuntimeError):
    pass


def normalise(text):
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                                         "\u2013": "-", "\u2014": "-", "\u00ad": None}))
    return re.sub(r"\s+", " ", text).strip().casefold()


def numbers(text):
    return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def check_plan(plan, sources):
    """Mechanical checks. Returns a list of problems; empty means it passed."""
    problems = []
    by_id = {s["id"]: normalise(s["text"]) for s in sources}
    everything = " ".join(by_id.values())
    known_numbers = numbers(everything)

    total = 0
    for i, scene in enumerate(plan.scenes, 1):
        if scene.role not in ("hook", "question") and not scene.claims:
            problems.append(f"scene {i} has no supporting claim")
        for claim in scene.claims:
            total += 1
            quote = normalise(claim.quote).strip(' ."\'')
            if len(quote) < MIN_QUOTE:
                problems.append(f"scene {i}: quote too short: {claim.quote!r}")
            elif quote not in by_id.get(claim.source, ""):
                problems.append(f"scene {i}: quote is not in source {claim.source}: {claim.quote[:80]!r}")
    if total < 3:
        problems.append("fewer than 3 sourced claims")

    shown = [plan.title, plan.description, plan.thumbnail_headline, plan.thumbnail_badge,
             *[s.narration for s in plan.scenes]]
    for text in shown:
        for n in sorted(numbers(text) - known_numbers):
            problems.append(f"number {n} is not in any source")
        for quoted in re.findall(r'["\u201c]([^"\u201d]+)["\u201d]', text):
            if len(quoted.split()) >= 3 and normalise(quoted).strip(" .,!?") not in everything:
                problems.append(f"quotation not found in sources: {quoted[:80]!r}")

    for role in ("beginning", "turning_point", "result"):
        if not any(s.role == role for s in plan.scenes):
            problems.append(f"story has no {role}")
    return problems


def claim_records(plan, sources):
    urls = {s["id"]: s["url"] for s in sources}
    return [{"scene": i, "claim": c.text, "quote": c.quote, "url": urls.get(c.source, "")}
            for i, scene in enumerate(plan.scenes, 1) for c in scene.claims]

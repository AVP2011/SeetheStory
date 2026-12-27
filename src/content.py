"""Picks the next topic or verse and tracks progress."""
import datetime
import json
import xml.etree.ElementTree as ET

import requests

from .config import DATA, env

ROTATION = ["explainer", "gita", "hanuman"]
FILES = {"gita": "bhagavad_gita.json", "hanuman": "hanuman_chalisa.json"}
HEADERS = {"User-Agent": "StoryVideoFactory/1.0"}


def _read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def load_state():
    return _read("state.json")


def save_state(state):
    (DATA / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")


def next_mode(state):
    last = state.get("last_mode")
    start = ROTATION.index(last) + 1 if last in ROTATION else 0
    order = [ROTATION[(start + i) % 3] for i in range(3)]
    # Skip spiritual modes until their dataset is imported and approved.
    for mode in order:
        if mode == "explainer" or dataset_ready(mode):
            return mode
    return "explainer"


def dataset_ready(mode):
    path = DATA / FILES[mode]
    return path.exists() and json.loads(path.read_text(encoding="utf-8")).get("approved_by_human") is True


def _from_google_trends(used_set):
    ns = {"ht": "https://trends.google.com/trending/rss"}
    for geo in ("IN", "US", "GB"):
        try:
            r = requests.get(f"https://trends.google.com/trending/rss?geo={geo}", timeout=15)
            r.raise_for_status()
            root = ET.fromstring(r.text)
            for item in root.findall("./channel/item"):
                title = (item.findtext("title") or "").strip()
                if title and title.isascii() and title.lower() not in used_set:
                    news = [n.text.strip() for n in item.findall("ht:news_item/ht:news_item_title", ns) if n.text]
                    ctx = " | ".join(news[:3])
                    return f"Why is '{title}' trending right now? Tell the story simply.", ctx
        except Exception:
            continue
    return None


def _from_wikipedia(used_set):
    try:
        d = (datetime.date.today() - datetime.timedelta(days=1)).strftime("%Y/%m/%d")
        r = requests.get(f"https://en.wikipedia.org/api/rest_v1/feed/featured/{d}", headers=HEADERS, timeout=15)
        r.raise_for_status()
        for art in r.json().get("mostread", {}).get("articles", []):
            title = (art.get("normalizedtitle") or "").strip()
            if not title or title.lower().startswith("main page") or ":" in title:
                continue
            topic = f"The real story behind '{title}' and why everyone is searching it"
            if title.isascii() and topic.lower() not in used_set and title.lower() not in used_set:
                extract = (art.get("extract") or "").strip()
                return topic, extract[:500]
    except Exception:
        pass
    return None


def _from_hacker_news(used_set):
    try:
        ids = requests.get("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=15).json()[:15]
        for sid in ids:
            item = requests.get(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json", timeout=10).json()
            title = (item.get("title") or "").strip()
            if not title or title.lower().startswith(("ask hn:", "show hn:")):
                continue
            topic = f"Tech & Gen Z story: {title}"
            if title.isascii() and topic.lower() not in used_set:
                return topic, (item.get("url") or "")
    except Exception:
        pass
    return None


def _from_llm_topic(used_set):
    """Generate a fresh Gen Z / informative story topic dynamically via Gemini/Groq."""
    try:
        from .llm import generate_topic
        t = generate_topic(used_set)
        return (t, "") if t else None
    except Exception:
        return None


def fetch_trending_topic(used, source_index=0):
    """Fetch a fresh dynamic topic + context rotating Google Trends, Wikipedia, Hacker News, and LLM."""
    used_set = {u.lower() for u in used}
    sources = [_from_google_trends, _from_wikipedia, _from_hacker_news]
    for offset in range(len(sources)):
        idx = (source_index + offset) % len(sources)
        res = sources[idx](used_set)
        if res:
            topic, ctx = res
            return topic, ctx, (idx + 1) % len(sources)
    res = _from_llm_topic(used_set)
    if res:
        return res[0], res[1], source_index
    return None, "", source_index


def pick(mode, state, offline=False):
    if mode == "explainer":
        if not offline and env("USE_TRENDING").lower() == "true":
            used = state.get("used_trending", [])
            trending, ctx, next_src = fetch_trending_topic(used, state.get("trending_source_index", 0))
            if trending:
                return {"mode": mode, "trending": trending, "next_source": next_src,
                        "topic": trending, "context": ctx}
        topics = _read("topics_queue.json")
        i = state.get("explainer_index", 0)
        if i >= len(topics):
            raise SystemExit("Topic queue is finished. Add new topics to data/topics_queue.json.")
        return {"mode": mode, "index": i, "topic": topics[i]}

    if not dataset_ready(mode):
        raise SystemExit(f"{FILES[mode]} is missing or not approved. See README step 3.")
    verses = _read(FILES[mode])["verses"]
    i = state.get(f"{mode}_index", 0)
    if i >= len(verses):
        raise SystemExit(f"All {mode} verses are done.")
    v = verses[i]
    return {"mode": mode, "index": i, "topic": v["ref"], "verse": v["text"]}


def advance(item):
    state = load_state()
    if "trending" in item:
        used = state.get("used_trending", [])
        used.append(item["trending"])
        state["used_trending"] = used[-100:]
        state["trending_source_index"] = item.get("next_source", 0)
    else:
        state[f"{item['mode']}_index"] = item["index"] + 1
    state["last_mode"] = item["mode"]
    save_state(state)

"""Chooses the next story and keeps history so topics, openings and structures vary."""
import difflib
import json
from datetime import datetime

from .config import DATA

HOOKS = {
    "question": "open with a direct question the video then answers",
    "surprising_fact": "open with the most surprising sourced fact",
    "scene": "open inside one concrete moment from the story",
    "assumption": "open with what most people assume, then turn it over",
    "problem": "open with the problem someone faced",
    "ending_first": "open with the result, then ask how it came about",
}
STRUCTURES = {
    "chronological": "tell it in the order it happened",
    "problem_breakthrough": "problem, attempts, breakthrough, result",
    "mystery": "pose a puzzle and reveal the reason near the end",
    "rewind": "start at today's result, rewind to the beginning, return",
    "journey": "follow the thing or process step by step",
    "before_after": "show life before, the change, then life after",
}
HISTORY = DATA / "history.json"
SIMILAR = 0.75


def load_history():
    return json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []


def record(entry):
    history = load_history()
    history.append({"date": datetime.now().isoformat(timespec="seconds"), **entry})
    tmp = HISTORY.with_suffix(".part")
    tmp.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(HISTORY)


def similar(a, b, threshold=SIMILAR):
    return difflib.SequenceMatcher(None, a.casefold(), b.casefold()).ratio() > threshold


def _least_recent(options, used):
    """The option used longest ago; never-used ones come first."""
    last = {value: i for i, value in enumerate(used)}
    return min(options, key=lambda o: last.get(o, -1))


def topics():
    return json.loads((DATA / "topics_queue.json").read_text(encoding="utf-8"))


def pick(history=None, skip=()):
    history = load_history() if history is None else history
    done = [h["topic"] for h in history]
    fresh = [t for t in topics()
             if t["topic"] not in skip and not any(similar(t["topic"], d) for d in done)]
    if not fresh:
        raise SystemExit("No unused topics left. Add new ones to data/topics_queue.json.")
    made = [h for h in history if h.get("status") != "failed"]
    kind = _least_recent(list(dict.fromkeys(t["kind"] for t in fresh)), [h.get("kind") for h in made])
    item = dict(next(t for t in fresh if t["kind"] == kind))
    item["hook"] = _least_recent(list(HOOKS), [h.get("hook") for h in made])
    item["structure"] = _least_recent(list(STRUCTURES), [h.get("structure") for h in made])
    return item


def recent_openings(history, count=30):
    return [h["opening"] for h in history if h.get("opening")][-count:]

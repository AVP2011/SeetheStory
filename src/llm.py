"""Script writer: Gemini free tier, then Groq free tier."""
import json
import time

import requests
from pydantic import BaseModel, Field, ValidationError

from .config import GEMINI_MODELS, GROQ_MODELS, env


class Scene(BaseModel):
    role: str
    narration: str = Field(min_length=3)
    visual_query: str = Field(min_length=3)
    visual_type: str = "stock"  # "ai" for specific people/objects/concepts, "stock" for generic scenes
    verse: str = ""  # filled by code from the dataset, never by the model


class Plan(BaseModel):
    title: str = Field(min_length=5)
    description: str
    tags: list[str]
    category_id: str = "24"
    thumbnail_headline: str
    thumbnail_badge: str
    thumbnail_prompt: str
    scenes: list[Scene] = Field(min_length=3, max_length=10)


SHAPE = (
    '{"title": str (under 60 chars, curiosity-driven), "description": str (SEO summary + #Shorts + hashtags), '
    '"tags": [str] (10-15 high-search tags), '
    '"category_id": str ("24"=Entertainment, "28"=Science&Tech, "17"=Sports, "22"=People&Blogs, "27"=Education), '
    '"thumbnail_headline": str (2-4 punchy high-CTR words, e.g. "THE REAL REASON"), '
    '"thumbnail_badge": str (1-2 urgent words, e.g. "TRENDING" or "EXPLAINED"), '
    '"thumbnail_prompt": str (dramatic high-contrast visual featuring the key people/objects on the right side, '
    'expressive emotion/action, cinematic rim lighting, dark negative space on left, no text), '
    '"scenes": [{"role": str, "narration": str, "visual_query": str, "visual_type": "ai"|"stock"|"wiki"}]}'
)


LANG_NAMES = {
    "en": "natural, conversational English (warm human tone, no robotic intros)",
    "hi": "simple spoken Hindi in Devanagari (warm, conversational human tone)",
    "es": "natural, conversational Spanish (warm human tone)",
    "fr": "natural, conversational French (warm human tone)",
    "de": "natural, conversational German (warm human tone)",
    "pt": "natural, conversational Portuguese (warm human tone)",
}


def build_prompt(item, lang):
    language = LANG_NAMES.get(lang, LANG_NAMES["en"])
    common = (
        f"Write narration in {language}. visual_query must always be in English. "
        f"Return ONLY JSON of this shape: {SHAPE}"
    )
    if item["mode"] == "explainer":
        ctx = f"\nVerified context/facts to use: {item['context']}" if item.get("context") else ""
        return (
            f"You write viral, high-retention 45-second YouTube Shorts for Gen Z and curious minds. Topic: {item['topic']}{ctx}\n"
            "Write like a real human storyteller talking to a friend — warm, punchy, zero robotic phrases like 'In today's video'.\n"
            "5-7 short scenes (total narration under 110 words so it fits under 55 seconds): "
            "a scroll-stopping hook under 10 words, a vivid mini-story or real-world twist naming the key people/facts, "
            "3 crisp takeaways, then a relatable closing question. "
            "Include #Shorts and 3-5 relevant hashtags in the description, and 10-15 high-CTR tags. "
            "Do not invent statistics, prices or rules you are unsure of. "
            "visual_query: 6-10 words describing the EXACT person, object, or action in that scene's narration "
            "(for 'wiki', use the exact person/place/film name like 'Shah Rukh Khan' so a free-licensed photo can be found). "
            'visual_type: "wiki" for famous real people/places/films, "ai" for custom concepts/scenes, '
            '"stock" only for generic real-world footage.\n' + common
        )
    return (
        f"Explain one line of scripture ({item['topic']}). The exact verified text is:\n{item['verse']}\n"
        "The video already recites this line first, so do not quote or rewrite it in Devanagari. "
        "4-6 scenes: word-by-word meaning, who is speaking and the story context, one practical "
        "lesson for modern life, a short closing. Say so plainly where traditions differ. "
        "Do not invent events or quotations. "
        "visual_query: a respectful devotional illustration description.\n" + common
    )


def _gemini(model, prompt):
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": env("GEMINI_API_KEY")},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8},
        },
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _groq(model, prompt):
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {env('GROQ_API_KEY')}"},
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
        },
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def generate_topic(avoid):
    """Generate a single fresh Gen Z / informative story topic as JSON."""
    prompt = (
        "Give ONE fresh, curiosity-driven YouTube Shorts topic for Gen Z "
        "(psychology, tech, hidden history, or everyday science). "
        f"Avoid these recent topics: {', '.join(list(avoid)[-10:]) or 'none'}. "
        'Return ONLY JSON: {"topic": "..."}'
    )
    providers = []
    if env("GEMINI_API_KEY"):
        providers += [(_gemini, m) for m in GEMINI_MODELS]
    if env("GROQ_API_KEY"):
        providers += [(_groq, m) for m in GROQ_MODELS]
    for call, model in providers:
        try:
            data = json.loads(call(model, prompt))
            t = (data.get("topic") or "").strip()
            if t and t.lower() not in avoid:
                return t
        except Exception:
            continue
    return None


def write_plan(item, lang) -> Plan:
    prompt = build_prompt(item, lang)
    providers = []
    if env("GEMINI_API_KEY"):
        providers += [(_gemini, m) for m in GEMINI_MODELS]
    if env("GROQ_API_KEY"):
        providers += [(_groq, m) for m in GROQ_MODELS]
    if not providers:
        raise SystemExit("Set GEMINI_API_KEY or GROQ_API_KEY in .env (or use --offline to test).")

    errors = []
    for call, model in providers:
        for attempt in (1, 2):
            try:
                return Plan.model_validate(json.loads(call(model, prompt)))
            except (requests.RequestException, KeyError, IndexError, ValueError, ValidationError) as e:
                errors.append(f"{model} try {attempt}: {type(e).__name__}: {str(e)[:200]}")
                time.sleep(5)
    raise RuntimeError("All script providers failed:\n" + "\n".join(errors))


def offline_plan(item) -> Plan:
    """Fixed sample so the render path can be tested with no keys and no internet."""
    lines = [
        ("hook", "This is an offline test video for your factory."),
        ("step", "Each scene gets its own picture, voice and captions."),
        ("takeaway", "If you can watch this, the video pipeline works."),
    ]
    return Plan(
        title=f"TEST: {item['topic']}"[:60], description="Offline test.", tags=["test"],
        thumbnail_headline="IT WORKS", thumbnail_badge="TEST RUN", thumbnail_prompt="sunrise",
        scenes=[Scene(role=r, narration=t, visual_query="abstract background") for r, t in lines],
    )

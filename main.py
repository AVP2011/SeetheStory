#!/usr/bin/env python3
"""
python main.py build            make the next video into output/ (nothing is posted)
python main.py dashboard        watch it, then Approve (uploads as private) or Reject
python main.py check-sources    test that every topic's source pages can be read
python main.py stream <folder>  optional Twitch/Kick rerun of an approved video
"""
import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

from src import content, llm, review, sources, thumbnail, tts, video, visuals
from src.config import FORMATS, OUTPUT


def plan_story(offline):
    """Picks a topic and writes a checked script. Moves on once if a topic cannot be supported."""
    if offline:
        item = {"topic": "offline sample", "kind": "thing", "hook": "question", "structure": "journey"}
        plan, found = llm.offline_plan(), [llm.OFFLINE_SOURCE]
        if problems := sources.check_plan(plan, found):
            raise SystemExit("Offline sample failed its own check: " + "; ".join(problems))
        return item, plan, found
    history, skip = content.load_history(), []
    for _ in range(2):
        item = content.pick(history, skip)
        print(f"Topic: {item['topic']}")
        try:
            found = sources.fetch_all(item["sources"])
            return item, llm.write_plan(item, found, history), found
        except (sources.SourceError, llm.FactCheckError) as e:
            print(f"  dropped: {str(e)[:400]}")
            # A source can be down for a day; only a failed fact check retires the topic.
            if isinstance(e, llm.FactCheckError):
                content.record({"topic": item["topic"], "kind": item["kind"], "status": "failed"})
            skip.append(item["topic"])
    raise SystemExit("No video today: two topics failed their checks. Nothing was made.")


def pick_visual(scene, item, size, offline):
    if scene.visual_type == "wiki":
        found = visuals.wiki_image(scene.visual_query, size, offline)
        if found:
            return found
        if item["kind"] == "person":
            return visuals.ai_image(f"objects and places from the story of {item['topic']}", size, offline)
    if scene.visual_type != "ai":
        found = visuals.stock_video(scene.visual_query, size, offline)
        if found:
            return found
    return visuals.ai_image(scene.visual_query, size, offline)


def build_description(body, sources_used, licences, portrait):
    """Sources and required credits are never cut off; the body is shortened instead."""
    tail = "\n\nSources:\n" + "\n".join(s["url"] for s in sources_used)
    credits = []
    for x in licences:
        if x.get("attribution_required") or x.get("type") == "music" and x.get("attribution"):
            credits.append(x.get("attribution") or
                           f"{x.get('author') or 'Unknown'}, {x['licence']} {x.get('licence_url', '')}, "
                           f"{x['page_url']} (cropped)")
    if credits:
        tail += "\n\nCredits:\n" + "\n".join(dict.fromkeys(credits))
    if portrait and "#shorts" not in (body + tail).lower():
        tail += "\n\n#Shorts"
    text = body.strip()[:max(0, 4800 - len(tail))] + tail
    return text.replace("<", "(").replace(">", ")")  # YouTube rejects angle brackets


def build(args):
    item, plan, found = plan_story(args.offline)
    size = FORMATS[args.format]
    out = OUTPUT / f"{datetime.now():%Y%m%d-%H%M%S}"
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)

    print("  voice")
    wavs = [work / f"voice{i}.wav" for i in range(len(plan.scenes))]
    spoken, voice = tts.narrate([tts.fix_pronunciation(s.narration) for s in plan.scenes], wavs, args.offline)

    segments, cues, licences, offset = [], [], [], 0.0
    for i, (scene, wav, words) in enumerate(zip(plan.scenes, wavs, spoken)):
        print(f"  scene {i + 1}/{len(plan.scenes)}")
        visual, record = pick_visual(scene, item, size, args.offline)
        licences.append({"used_in": f"scene {i + 1}", **record})
        seg = work / f"seg{i}.mkv"
        length = video.segment(visual, wav, size, seg, i)
        cues += [(offset + a, offset + b, w, False) for a, b, w in words]
        segments.append(seg)
        offset += length

    tts.write_ass(work / "captions.ass", cues, [], size, "en")
    print("  rendering final video")
    music = video.music_record()
    video.finish(work, segments, out / "video.mp4", bool(music))
    shutil.rmtree(work, ignore_errors=True)
    if music:
        licences.append({"used_in": "background", **music})

    print("  thumbnail")
    hero, record = visuals.ai_image(plan.thumbnail_prompt, (1280, 720), args.offline)
    licences.append({"used_in": "thumbnail", **record})
    thumb = thumbnail.render(plan.thumbnail_headline, plan.thumbnail_badge, hero, out / "thumbnail.png")
    licences.append({"used_in": "captions and thumbnail", "type": "font", "provider": "Montserrat",
                     "licence": "SIL Open Font License 1.1", "page_url": "https://github.com/google/fonts"})
    licences.append({"used_in": "narration", "type": "voice", "provider": voice})

    claims = sources.claim_records(plan, found)
    has_ai = any(x.get("type") == "AI image" for x in licences)
    meta = {
        "title": plan.title,
        "description": build_description(plan.description, found, licences, args.format == "9:16"),
        "tags": plan.tags, "category_id": plan.category_id, "thumbnail": thumb.name,
        "topic": item["topic"], "kind": item["kind"], "offline": args.offline,
        "script": [s.narration for s in plan.scenes],
        "has_ai_visuals": has_ai, "synthetic_auto": has_ai and visuals.AI_STYLE_REALISTIC,
    }
    for name, data in (("meta.json", meta),
                       ("sources.json", {"sources": [{k: s[k] for k in ("id", "url", "title")} for s in found],
                                         "claims": claims}),
                       ("licences.json", licences)):
        (out / name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    review.write(out, "pending")

    if not (args.dry_run or args.offline):
        content.record({"topic": item["topic"], "kind": item["kind"], "hook": item["hook"],
                        "structure": item["structure"], "opening": plan.scenes[0].narration,
                        "status": "built", "folder": out.name})
    print(f"Done: {out}\nReview it with: python main.py dashboard")


def check_sources():
    bad = 0
    for item in content.topics():
        print(item["topic"])
        for url in item["sources"]:
            try:
                print(f"  OK   {len(sources.fetch(url)['text']):>6} chars  {url}")
            except Exception as e:
                bad += 1
                print(f"  FAIL {url}  ({str(e)[:100]})")
    print(f"{bad} source page(s) failed.")


def main():
    for stream_ in (sys.stdout, sys.stderr):
        stream_.reconfigure(errors="replace")  # Windows logs cannot take every character
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--mode", choices=["explainer"], default="explainer", help=argparse.SUPPRESS)
    b.add_argument("--format", choices=list(FORMATS), default="9:16")
    b.add_argument("--dry-run", action="store_true", help="do not record the topic as used")
    b.add_argument("--offline", action="store_true", help="test with no keys or internet")
    sub.add_parser("dashboard")
    sub.add_parser("check-sources")
    sub.add_parser("stream").add_argument("folder")
    args = p.parse_args()

    if args.cmd == "build":
        build(args)
    elif args.cmd == "dashboard":
        from scripts.dashboard import serve
        serve()
    elif args.cmd == "check-sources":
        check_sources()
    else:
        from src import rtmp
        if review.read(args.folder)["status"] not in ("approved", "uploaded"):
            raise SystemExit("Only approved videos can be streamed. Approve it in the dashboard first.")
        rtmp.stream(Path(args.folder) / "video.mp4")


if __name__ == "__main__":
    sys.exit(main())

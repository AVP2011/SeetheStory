#!/usr/bin/env python3
"""
python main.py build --mode auto            make the next video into output/ (nothing is posted)
python main.py publish output/<folder>      upload after you have watched it
python main.py stream  output/<folder>      optional Twitch/Kick rerun
"""
import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

from src import content, llm, thumbnail, tts, video, visuals, youtube
from src.config import CACHE, FORMATS, OUTPUT, env


def build(args):
    state = content.load_state()
    mode = content.next_mode(state) if args.mode == "auto" else args.mode
    if args.offline and mode != "explainer" and not content.dataset_ready(mode):
        mode = "explainer"
    item = content.pick(mode, state, args.offline)
    spiritual = mode != "explainer"
    size = FORMATS[args.format]
    print(f"Building {mode}: {item['topic']}")

    plan = llm.offline_plan(item) if args.offline else llm.write_plan(item, args.lang)
    for s in plan.scenes:
        s.verse = ""  # only the dataset may supply scripture text
    if spiritual:
        plan.scenes.insert(0, llm.Scene(role="verse", narration=item["verse"], verse=item["verse"],
                                        visual_query=plan.thumbnail_prompt))

    out = OUTPUT / f"{datetime.now():%Y%m%d-%H%M%S}-{mode}"
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)

    segments, cues, verses, offset = [], [], [], 0.0
    for i, scene in enumerate(plan.scenes):
        print(f"  scene {i + 1}/{len(plan.scenes)}")
        is_verse = bool(scene.verse)
        wav = work / f"voice{i}.wav"
        voice = "verse" if is_verse else args.lang
        spoken = scene.narration if is_verse else tts.fix_pronunciation(scene.narration, args.lang)
        words = tts.speak(spoken, voice, wav, args.offline)
        vtype = getattr(scene, "visual_type", "stock")
        if spiritual:
            visual = None
        elif vtype == "wiki":
            visual = visuals.wiki_image(scene.visual_query, size, args.offline) or visuals.stock_video(scene.visual_query, size, args.offline)
        elif vtype == "ai":
            visual = None
        else:
            visual = visuals.stock_video(scene.visual_query, size, args.offline)
        visual = visual or visuals.ai_image(scene.visual_query, size, spiritual, args.offline)
        seg = work / f"seg{i}.mkv"
        length = video.segment(visual, wav, size, seg, i)
        cues += [(offset + a, offset + b, w, is_verse) for a, b, w in words]
        if is_verse:
            verses.append((offset, offset + length, scene.verse))
        segments.append(seg)
        offset += length

    tts.write_ass(work / "captions.ass", cues, verses, size, args.lang)
    print("  rendering final video")
    video.finish(work, segments, mode, out / "video.mp4")
    shutil.rmtree(work, ignore_errors=True)

    print("  thumbnail")
    hero = visuals.ai_image(plan.thumbnail_prompt, (1280, 720), spiritual, args.offline)
    thumb = thumbnail.render(plan.thumbnail_headline, plan.thumbnail_badge, hero,
                             out / "thumbnail.png", spiritual)

    desc = plan.description
    if args.format == "9:16" and "#shorts" not in desc.lower():
        desc = (desc.rstrip() + "\n\n#Shorts").strip()
    meta = {"title": plan.title, "description": desc, "tags": plan.tags,
            "category_id": plan.category_id, "thumbnail": thumb.name, "mode": mode,
            "topic": item["topic"], "offline": args.offline,
            "script": [s.narration for s in plan.scenes]}
    (out / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    if not (args.dry_run or args.offline):
        content.advance(item)
    print(f"Done: {out}")
    if env("AUTO_PUBLISH").lower() == "true" and not (args.dry_run or args.offline):
        publish(out)
    else:
        print("Watch it, then run: python main.py publish " + str(out.relative_to(Path.cwd()) if out.is_relative_to(Path.cwd()) else out))


def publish(folder):
    folder = Path(folder)
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    if meta.get("offline"):
        raise SystemExit("This is an offline test video. Not uploading it.")
    if (folder / "youtube_id.txt").exists():
        raise SystemExit("Already uploaded.")
    video_id = youtube.upload(folder / "video.mp4", folder / meta["thumbnail"], meta)
    (folder / "youtube_id.txt").write_text(video_id, encoding="utf-8")
    shutil.rmtree(folder / "work", ignore_errors=True)
    if CACHE.exists():
        cutoff = datetime.now().timestamp() - 86400
        for p in CACHE.iterdir():
            if p.is_file() and p.stat().st_mtime < cutoff:
                p.unlink(missing_ok=True)
    print(f"Uploaded: https://youtu.be/{video_id}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--mode", choices=["auto", "explainer", "gita", "hanuman"], default="auto")
    b.add_argument("--format", choices=list(FORMATS), default="16:9")
    b.add_argument("--lang", choices=["en", "hi", "es", "fr", "de", "pt"], default=env("DEFAULT_LANG", "en"))
    b.add_argument("--dry-run", action="store_true", help="do not advance the queue or upload")
    b.add_argument("--offline", action="store_true", help="test with no keys or internet")
    sub.add_parser("publish").add_argument("folder")
    sub.add_parser("stream").add_argument("folder")
    sub.add_parser("dashboard")
    args = p.parse_args()

    if args.cmd == "build":
        build(args)
    elif args.cmd == "publish":
        publish(args.folder)
    elif args.cmd == "dashboard":
        from scripts.dashboard import serve
        serve()
    else:
        from src import rtmp
        rtmp.stream(Path(args.folder) / "video.mp4")


if __name__ == "__main__":
    sys.exit(main())

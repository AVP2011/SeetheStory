"""FFmpeg assembly: one segment per scene, then captions and music."""
import shutil

from .config import ASSETS, FONTS, FPS
from .tts import duration, run

ENC = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS)]


def segment(visual, audio_wav, size, out, index):
    w, h = size
    seconds = round(duration(audio_wav) * FPS) / FPS
    fill = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    if visual.suffix == ".mp4":
        inputs = ["-stream_loop", "-1", "-i", visual]
        vf = f"{fill},fps={FPS},setsar=1"
    else:
        frames = int(seconds * FPS)
        step = 0.12 / max(frames, 1)
        zoom = f"1+{step}*on" if index % 2 == 0 else f"1.12-{step}*on"
        inputs = ["-i", visual]
        # Upscaling first removes the jitter zoompan shows at native size.
        vf = (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
              f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={FPS},setsar=1")
    run(["ffmpeg", "-y", *inputs, "-i", audio_wav, "-map", "0:v", "-map", "1:a", "-vf", vf,
         "-t", f"{seconds:.3f}", *ENC, "-preset", "veryfast", "-crf", "18",
         "-c:a", "pcm_s16le", out])
    return duration(out)


def finish(workdir, segments, mode, out):
    (workdir / "list.txt").write_text("".join(f"file '{s.name}'\n" for s in segments), encoding="utf-8")
    shutil.copytree(FONTS, workdir / "fonts", dirs_exist_ok=True)
    music = ASSETS / "music" / ("explainer_lofi.mp3" if mode == "explainer" else "devotional_flute.mp3")

    # Relative names plus cwd avoid Windows path escaping problems in the ass filter.
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt"]
    if music.exists():
        cmd += ["-stream_loop", "-1", "-i", music.resolve(), "-filter_complex",
                "[0:v]ass=captions.ass:fontsdir=fonts[v];[1:a]volume=-22dB[m];"
                "[0:a][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
                "-map", "[v]", "-map", "[a]"]
    else:
        cmd += ["-vf", "ass=captions.ass:fontsdir=fonts", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11"]
    cmd += [*ENC, "-preset", "medium", "-crf", "21", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", out.resolve()]
    run(cmd, cwd=workdir)

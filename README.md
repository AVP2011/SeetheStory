# SeetheStory: the story behind it (₹0)

Makes a short narrated video about one thing, person, process or "why", using only what its
US/UK source pages say. You watch it, check the sources, then Approve or Reject.
Nothing is uploaded without you, and uploads are always private.

## 1. Install (Windows)
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    playwright install chromium
    winget install Gyan.FFmpeg
    python scripts/setup_data.py fonts
    git config core.hooksPath .githooks
    python scripts/doctor.py
    python -m unittest discover -s tests
    python main.py build --offline      (test video, no keys needed; the sound is a test tone)

## 2. Free keys (copy .env.example to .env)
Do not add a card anywhere. If a site insists on one, skip that service.

| Key | Where | Needed? |
|---|---|---|
| GEMINI_API_KEY | aistudio.google.com | yes (or Groq) |
| GROQ_API_KEY | console.groq.com | backup |
| PEXELS_API_KEY | pexels.com/api | for real footage |
| PIXABAY_API_KEY | pixabay.com/api/docs | backup footage |
| CF_ACCOUNT_ID, CF_API_TOKEN | Cloudflare dashboard > Workers AI (free plan) | for AI art |

Then: `python main.py build --dry-run`

Free tiers may use your prompts to improve their models. Do not put private information in topics.

## 3. Make and review a video
    python main.py check-sources     (are the source pages readable from your PC?)
    python main.py build             (makes a vertical video; add --format 16:9 for wide)
    python main.py dashboard         (watch, open the sources, Approve or Reject)

Each `output/<folder>` keeps `sources.json` (every claim with the sentence it came from) and
`licences.json` (pictures, clips, music, fonts, voice). Required credits go into the description.

A script is rejected if a quote is not word for word in its source, a number is not in any
source, or a second model pass finds an unsupported statement. These checks reduce mistakes but
cannot prove a story is right, so read the claims before approving. A source can itself be wrong.

**Add topics** in `data/topics_queue.json` (`kind`: thing, person, process or why). Only settled
stories, public or historical people, and sites listed in `src/sources.py`. The starter list
lasts about 11 videos. History is kept in `data/history.json` so topics do not repeat.

Gita and Chalisa modes are switched off.

## 4. Music (optional)
Put `explainer_lofi.mp3` in `assets/music/` with a note beside it, `explainer_lofi.json`:

    {"title": "Track name", "source_url": "https://...", "licence": "YouTube Audio Library",
     "attribution": "only if the licence asks for a credit"}

Without the note the music is left out.

## 5. YouTube
1. console.cloud.google.com: new project, **no billing account**. Enable *YouTube Data API v3*.
2. OAuth consent screen: External. Set publishing status to **In production**
   (in "Testing" your login expires every 7 days). An "unverified app" warning on your own
   sign-in is expected.
3. Credentials: OAuth client ID, type *Desktop app*. Put ID and secret in `.env`.
4. `python scripts/get_youtube_token.py`, then paste the printed line into `.env`.
5. Verify your channel at youtube.com/verify, or custom thumbnails are refused.
6. `python main.py dashboard`, then Approve.

**Disclosures.** The dashboard asks whether AI pictures look like a real person, place or event,
and whether there is a paid promotion. Your answers are sent as `containsSyntheticMedia` and
`hasPaidProductPlacement`. Check both in YouTube Studio before making a video public.

Uploads are private. Test one early: check in YouTube Studio that you can switch it to Public.
If YouTube has locked it, your API project needs YouTube's free compliance audit.

## 6. Backup voice (optional)
If the main voice fails, the whole video is spoken by Kokoro on your own PC (free, Apache 2.0).

    pip install -r requirements-voice.txt
    python scripts/setup_data.py kokoro     (about 350 MB, once)

Caption timing is estimated with this voice, so watch for drift.

## 7. Daily run (Windows)
    powershell -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1

Runs at 08:00. A missed run starts once the PC is next available, while you are signed in.
This replaces any earlier task called `VideoFactory`. Log: `work\daily.log`.

## GitHub Actions (optional)
GitHub's terms limit its hosted runners to work on the software project in the repository.
A daily video factory is a doubtful fit, so the workflow runs only by hand and cannot upload.

## Getting monetised
YouTube does not pay for repetitive, template-made videos. Add something that is yours, such as
your own angle or voice. No setup can promise views or income.

## Twitch / Kick (optional)
`python main.py stream output/<folder>` for an approved video. Put "Rerun" in the Twitch title.

## Known weak points
- `edge-tts` uses Microsoft's voice service unofficially. It is free but can break.
- Some source sites block automated readers. `check-sources` shows which.
- Free tiers and model names change often. `src/config.py` is the place to update them.

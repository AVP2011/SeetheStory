# Story & Spiritual Video Factory (₹0)

Builds a narrated, captioned video with a thumbnail. You watch it, then upload it with one command.

## 0. Start in Antigravity
Unzip, open the folder in Antigravity and say:
> Read AGENTS.md and README.md, then set this project up. Ask me before each account step.

## 1. Install (Antigravity can do this)
    python -m venv .venv
    .venv\Scripts\activate          (Mac/Linux: source .venv/bin/activate)
    pip install -r requirements.txt
    playwright install chromium
FFmpeg: Windows `winget install Gyan.FFmpeg` · Mac `brew install ffmpeg` · Ubuntu `sudo apt install ffmpeg`
(on Mac, check `ffmpeg -filters` lists `ass`).

    python scripts/setup_data.py fonts
    python scripts/doctor.py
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

Then: `python main.py build --mode explainer --dry-run`

Free tiers may use your prompts to improve their models. Do not put private information in topics.

## 3. Scripture text (needed only for gita / hanuman)
Gita: `python scripts/setup_data.py gita`

Hanuman Chalisa: copy the text from a source you trust into `data/source/hanuman_chalisa.txt`,
with one blank line between entries: 2 opening dohas, 40 chaupais, 1 closing doha (43 blocks).
Then `python scripts/setup_data.py chalisa`.

Read the text yourself against a printed edition, then:
`python scripts/setup_data.py approve gita` / `approve hanuman`

## 4. Music (optional)
Put `explainer_lofi.mp3` and `devotional_flute.mp3` in `assets/music/`.
Use YouTube Audio Library, and keep a note of each track's licence.

## 5. YouTube
1. console.cloud.google.com: new project, **no billing account**. Enable *YouTube Data API v3*.
2. OAuth consent screen: External. Set publishing status to **In production**
   (in "Testing" your login expires every 7 days). An "unverified app" warning on your own
   sign-in is expected.
3. Credentials: OAuth client ID, type *Desktop app*. Put ID and secret in `.env`.
4. `python scripts/get_youtube_token.py`, then paste the printed line into `.env`.
5. Verify your channel at youtube.com/verify, or custom thumbnails are refused.
6. `python main.py publish output/<folder>`

Uploads start as `private`. Check in YouTube Studio that you can switch one to public.
If YouTube has locked it, your API project needs YouTube's free compliance audit.

## 6. Daily routine (on your own computer)
Windows (run once, inside the project folder, in Command Prompt):

    schtasks /Create /SC DAILY /ST 08:00 /TN VideoFactory /TR "\"%CD%\scripts\run_daily.bat\""

Mac/Linux: add with `crontab -e` (use your real path):

    0 8 * * * cd /path/to/story-video-factory && .venv/bin/python main.py build >> work/daily.log 2>&1

The computer must be on and awake at that time. Each morning: watch, fix the title if needed, publish.

## GitHub Actions (optional)
GitHub's terms limit its hosted runners to work on the software project in the repository.
A daily video factory is a doubtful fit, so the included workflow runs only by hand and never streams.
Adding the schedule is your own risk; the account could be restricted.

## Getting monetised
YouTube does not pay for repetitive, template-made videos. Before publishing, add something that is
yours: your own example, your reflection on the verse, or your own voice. Change the script
prompt in `src/llm.py` to your style. No setup can promise views or income.

## Twitch / Kick (optional)
`python main.py stream output/<folder>` from your own computer. Put "Rerun" in the Twitch title.
Kick can refuse verification or Partner status to channels that stream recordings.

## Known weak points
- `edge-tts` uses Microsoft's voice service unofficially. It is free but can break;
  try `pip install -U edge-tts` first.
- Free tiers and model names change often. `src/config.py` is the place to update them.

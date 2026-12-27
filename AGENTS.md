# Instructions for the coding agent (Antigravity)

## The locked rule: zero rupees
- Never add a paid service, paid model, trial that needs a card, or a billing account.
- Never enable billing on Google Cloud, Cloudflare, Groq, GitHub or any other provider.
- Models are allowlisted in `src/config.py`. Change them only to a name you have confirmed is
  free on the provider's pricing page today, and tell the user.
- If something cannot be done for free, stop and say so. Do not substitute a paid option.

## Safety rules
- Never print, commit or paste anything from `.env`.
- Never write Sanskrit or Awadhi scripture text yourself, and never let a model generate it.
  It comes only from `data/`, and only the user may approve it.
- Do not set `AUTO_PUBLISH=true` or `YOUTUBE_PRIVACY=public` unless the user asks.
- Do not add a cron schedule or streaming to GitHub Actions.

## Your job: setup
1. Check Python 3.11+ and FFmpeg (built with libass). Install if missing.
2. Create `.venv`, `pip install -r requirements.txt`, `playwright install chromium`.
3. `python scripts/setup_data.py fonts`, then `python scripts/doctor.py`.
4. `python main.py build --offline` must produce `output/*/video.mp4`.
5. Guide the user through the keys in README.md, one service at a time.
6. `python main.py build --mode explainer --dry-run`, and ask the user to watch the result.
7. Only then help with YouTube sign-in and the daily schedule.

When something fails, read the error, fix the smallest thing, and rerun the same command.

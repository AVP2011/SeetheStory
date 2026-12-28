# Instructions for the coding agent (Antigravity)

## The locked rule: zero rupees
- Never add a paid service, paid model, trial that needs a card, or a billing account.
- Never enable billing on Google Cloud, Cloudflare, Groq, GitHub or any other provider.
- Models are allowlisted in `src/config.py`. Change them only to a name you have confirmed is
  free on the provider's pricing page today, and tell the user.
- If something cannot be done for free, stop and say so. Do not substitute a paid option.

## Safety rules
- Never print, commit or paste anything from `.env`.
- Never add an auto-publish path or a way to upload as public. Only the user approves, in the dashboard.
- Never weaken the source allowlist, quote checks or licence checks to make a build pass.
- Niche: "the story behind it". One settled subject per video. No news, gossip, trending names or
  living private people. US/GB sources and English only.
- Gita and Chalisa modes are switched off. Never let a model write scripture text.
- Do not add a cron schedule or streaming to GitHub Actions.

## Your job: setup
1. Check Python 3.11+ and FFmpeg (built with libass). Install if missing.
2. Create `.venv`, `pip install -r requirements.txt`, `playwright install chromium`.
3. `python scripts/setup_data.py fonts`, then `python scripts/doctor.py`.
4. `git config core.hooksPath .githooks` (secret check before every commit).
5. `python -m unittest discover -s tests` and `python main.py build --offline`.
6. Guide the user through the keys in README.md, one service at a time.
7. `python main.py check-sources`, then `python main.py build --dry-run`, and ask the user to review it.
8. Only then help with YouTube sign-in and the daily schedule.

When something fails, read the error, fix the smallest thing, and rerun the same command.

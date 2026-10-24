# Putting Kisan Desk on a server (Render free plan)

What you get: one web address anyone with the link can open. Public visitors see news, schemes, searches, topic groups, the content plan and the Farm press tab. Our Instagram numbers, the "Account over time" snapshots, logging posts, Refresh now and the Claude buttons need the team password.

**Refreshing.** Every morning at 9:00 India time the GitHub Actions workflow (`.github/workflows/refresh.yml`) starts the same refresh as **Refresh now** (Home > Refresh data) and waits for it; it needs the two secrets in step 4. A signed-in team member can also refresh at any time.

Free-plan limits: Render's free web service sleeps after about 15 minutes without visitors, so the first visit after a quiet spell takes up to a minute. Free databases and plans change; check the current terms of Render and Neon.

## One-time setup (about 30 minutes)

1. **Database.** Create a free Postgres database at neon.tech (or supabase.com) and copy its connection string. Render's own free database expires, so do not use it for real data.
2. **Code on GitHub.** A private repository with this folder. Every push to `main` redeploys Render (about a minute).
3. **Render.** New > Blueprint > pick the repository; it reads `render.yaml`. Set:
   - `DATABASE_URL`: the Neon connection string (required: without it the server will not start on Render)
   - `ADMIN_PASSWORD`: the team password
   - `IMPORT_TOKEN`: a long random string (30+ characters)
   - optional: `YOUTUBE_API_KEY` (YouTube evidence for the top 40 search groups), `APIFY_TOKEN` (Google results for top questions, about $0.09 a refresh), `IG_ACCESS_TOKEN` (our Instagram), `SARVAM_API_KEY` (dashboard.sarvam.ai: used first for scripts and the Hindi voice), `GEMINI_API_KEY` (free key from aistudio.google.com: turns on the reel script writer and the other AI buttons) (fallback when Sarvam fails), `GEMINI_MODEL`, `ANTHROPIC_API_KEY` (alternative to Gemini), `CLAUDE_MODEL`, `CLAUDE_MODEL_QUICK`, `SAMPLE_DAILY_LIMIT`
   The optional keys are not in `render.yaml`; add them in the Render dashboard (Environment).
4. **For the 9 AM run:** GitHub repository Settings > Secrets and variables > Actions > New repository secret: `SITE_URL` (the Render address, no trailing slash) and `IMPORT_TOKEN` (the same value as on Render). No other keys go to GitHub; the refresh runs on Render with Render's keys. Test it with Actions > Morning refresh > Run workflow.
5. **First data.** Open the site, sign in, Updates > **Refresh now**.

Never paste keys into chat, files or the page. They live only in Render's (and GitHub's) secret settings.

## Who sees what
- Public: news, schemes, searches, topic groups, content plan, Farm press, logged posts of other accounts.
- Team sign-in: our account numbers and snapshots, posting and editing, Refresh now, Claude buttons.
- The page tells search engines not to index it, but anyone with the link can open it.

## If something looks wrong
- Page is empty: no refresh has run yet. Sign in and press Refresh now.
- Refresh now says another run is going: only one runs at a time. A run that stops making progress for 30 minutes (server restarted) is released automatically.
- Claude buttons missing after sign-in: `ANTHROPIC_API_KEY` is not set on Render. If Claude errors, set `CLAUDE_MODEL` (and `CLAUDE_MODEL_QUICK`) to a model your key can use.
- Krishak Doot did not update: the morning refresh reads a new issue with Gemini (`GEMINI_API_KEY`). If Gemini could not read it (the refresh status says so), ask Claude Code to "read this week's Krishak Doot"; it is pushed and loaded on the next deploy.
- The 9 AM run did not happen: check the repository's Actions tab (Morning refresh). A red run shows the reason; a missing run usually means GitHub started it late or the secrets are not set. Home warns when no refresh has finished for 30 hours.
- Krishak Jagat headlines: first page of six public category pages, 2 seconds apart, obeying its robots.txt. If robots.txt cannot be read, the step is skipped and the refresh status says so.

## Running it on your own machine for testing
```
pip install -r server/requirements.txt
python3 page/build.py && python3 server/build_site.py
ADMIN_PASSWORD=choose-one IMPORT_TOKEN=at-least-twenty-characters-long python3 server/app.py
```
Open http://127.0.0.1:8000

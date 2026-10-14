# Putting Kisan Desk on a server (Render free plan)

What you get: one web address anyone with the link can open. Public visitors see news, searches, trends, topic groups and the Farm press tab. Our Instagram numbers, the "Account over time" snapshots, logging posts, and the Claude buttons need the team password. The data refreshes itself every day on GitHub's free servers, so nothing runs on your computer.

Free-plan limits to know: Render's free web service goes to sleep after about 15 minutes without visitors, so the first visit after a quiet spell takes up to a minute. The daily job wakes it first. Free databases and plans change; check the current terms of Render and Neon.

## One-time setup (about 30 minutes)

1. **Database.** Create a free Postgres database at neon.tech (or supabase.com). Copy its connection string. Render's own free database expires, so do not use that one for real data.
2. **Code on GitHub.** Create a private repository and upload everything in this folder (the zip's contents).
3. **Render.** New > Blueprint > pick the repository. It reads `render.yaml`. Fill in:
   - `DATABASE_URL`: the Neon connection string
   - `ADMIN_PASSWORD`: the team password
   - `IMPORT_TOKEN`: a long random string (30+ characters)
   - `ANTHROPIC_API_KEY`: optional, turns on the Claude buttons for signed-in team members
   Open the address Render gives you; the page loads with the schemes, ideas and posts that were already saved.
4. **GitHub secrets** (repository Settings > Secrets and variables > Actions): `SITE_URL` (the Render address, no trailing slash), `IMPORT_TOKEN` (same value as on Render), and optionally `YOUTUBE_API_KEY`, `IG_ACCESS_TOKEN`, `ANTHROPIC_API_KEY` (the last one lets the weekly Krishak Doot PDF be read automatically).
5. **First run.** GitHub > Actions > "Daily refresh" > Run workflow. After a few minutes the site shows fresh data. It then runs by itself every day at 09:00 India time.

Never paste keys into chat, files or the page. They live only in Render's and GitHub's secret settings.

## Who sees what
- Public: news, schemes, searches, trends, topic groups, Farm press, logged posts of other accounts.
- Hidden until team sign-in: our own account numbers and snapshots, posting and editing, Claude buttons, manual import.
- The page tells search engines not to index it, but anyone with the link can open it.

## If something looks wrong
- Page opens but is empty: the first daily run has not happened yet, run it by hand (step 5).
- Claude buttons missing after sign-in: `ANTHROPIC_API_KEY` is not set on Render. If Claude errors, set `CLAUDE_MODEL` (and `CLAUDE_MODEL_QUICK`) on Render to a model name your key can use.
- Krishak Doot did not update: it needs `ANTHROPIC_API_KEY` as a GitHub secret, and only runs when the PDF changed. The job log shows why.
- Krishak Jagat headlines read only the first page of six public category pages, 2 seconds apart, and obey its robots.txt (the e-paper PDFs are not read).

## Running it on your own machine for testing
```
pip install -r server/requirements.txt
python3 page/build.py && python3 server/build_site.py
ADMIN_PASSWORD=choose-one IMPORT_TOKEN=at-least-twenty-characters-long python3 server/app.py
```
Open http://127.0.0.1:8000

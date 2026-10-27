# Kisan Desk

Content intelligence for an Instagram account that explains government schemes and farming to **Madhya Pradesh farmers**.
Live at <https://kisan-desk.onrender.com> (not indexed by search engines; anyone with the link can open it).

It answers four questions that used to be answered by hand-reviewing reels:

1. **What is happening?** MP farm and scheme news, newest first.
2. **What do farmers want to know?** The questions people type into Google and YouTube, in Hindi, grouped by what the farmer wants to do.
3. **What makes content perform?** Our posts compared with other accounts' posts by *who is on screen, the hook, the topic and the feeling*, not only follower and view counts.
4. **Why is our own content not reaching its potential?** Diagnostics from our own Instagram analytics, plus topics people want that we have not covered.

Content (a reel, carousel or post) is made on the **Create** tab: Hindi script and caption, with an English version.

---

## How it fits together

```
                         Render (Docker, free plan)                       Postgres (Neon)
 ┌───────────────────────────────────────────────────────────────┐      ┌──────────────┐
 │ server/app.py (Flask + gunicorn)                              │      │ docs table:  │
 │  • serves the page (server/static/index.html)                 │ ───▶ │ collection / │
 │  • JSON document API  /api/col, /api/doc                      │      │ id -> JSON   │
 │  • team sign-in, Claude proxy (/api/sample)                   │      └──────────────┘
 │  • Refresh now  ->  server/refresher.py runs, as child jobs:  │
 │      refresh.py   news, searches, clusters, YouTube, (own IG) │
 │      jobs/jagat.py  Krishak Jagat headlines                   │
 │      jobs/serp.py   Google results for top questions (Apify)  │
 │    and imports their output (server/importer.py)              │
 └───────────────────────────────────────────────────────────────┘
```

**When data refreshes.** Only when a signed-in team member presses **Refresh now** (Home > Refresh data, or Research > News & schemes; a few minutes), or when something posts to `/api/refresh` with the import token. **Every morning at 9:00 India time** the GitHub Actions workflow `.github/workflows/refresh.yml` (Morning refresh) does the same as Refresh now: it wakes the site, starts the refresh with the import token and checks every 30 seconds until it ends (which also keeps the free server awake). GitHub can start scheduled runs some minutes late when it is busy; **Run workflow** on the repository's Actions tab starts one by hand, and GitHub emails the repository owner when a run fails. It needs the repository secrets `SITE_URL` and `IMPORT_TOKEN`; every other key stays on Render. The paid Google-results lookup (Apify, about $0.09) runs in the morning run once a week, when the stored results are 7 or more days old (so a missed day is made up the next morning); Refresh now always includes it. Its chip turns amber after 8 days.

**What one refresh does, in order:** news and farmer searches (with YouTube numbers when the key is set, measured at most once in 20 hours so extra refreshes never use up the next morning's quota; in between, each search group keeps its last numbers), Krishak Jagat headlines, Google results (weekly in the morning run, always with Refresh now), the weekly Krishak Doot paper when a new issue is out (read page by page with Gemini, or Claude if only that key is set; a PDF already read is skipped by its fingerprint), then **Since the last refresh** (new headlines, new questions farmers typed and new press issues, stored in `meta/since` and shown on Home) and **first drafts** for today's and tomorrow's calendar topics that still have a format to make (`server/autodraft.py`, same brief as the page in `page/brief.txt`, at most 4 a run, each counted in `SAMPLE_DAILY_LIMIT`, saved as `scripts/auto-<calendar id>-<format>` and shown as **Open draft** on the calendar and "First draft" in Saved scripts). A topic already drafted is not drafted again. Home shows a warning when the last refresh failed or none has finished for 30 hours, and flags scheme deadlines due within 3 days or passed in the last 7.

**Deploying.** Every push to `main` on GitHub redeploys Render automatically (about a minute). See [DEPLOY.md](DEPLOY.md).

## Where the data comes from

| Source | What we take | Needs |
|---|---|---|
| Google News RSS (17 searches, last 3 days, incl. Dainik Bhaskar MP coverage) | Headline, source, date, link. Kept only if it names MP or an MP district as a whole word | nothing |
| Krishak Jagat category pages | Headlines only, first page of six categories, 2 s apart, obeys robots.txt | nothing |
| Google and YouTube autocomplete | What people type, for 10 topics plus "discovered" searches outside them | nothing |
| SearchFit keyword clusters | Searches grouped by intent (`data/skill_clusters/`), demand recomputed on every refresh | nothing |
| YouTube Data API | For the **top 40** search groups by demand: Hindi videos from the last 90 days, views, age, length | `YOUTUBE_API_KEY` |
| Google results for top questions | First sites and "People also ask" for about 20 top questions, through Apify (about $0.09 a run) | `APIFY_TOKEN` |
| Krishak Doot weekly PDF | Headlines and our own summaries, read by Claude Code on request (see Farm press below) | nothing on the server |
| Our Instagram account | Posts and insights from Meta's official API | `IG_ACCESS_TOKEN` |
| Other accounts' posts | Logged by hand, or imported from an Apify Instagram reel/post scraper file, under Performance > Add posts | nothing (Apify runs are separate and costed) |

**Instagram is never scraped by the server.** Public posts of accounts or hashtags can be pulled only through the `kisan-instagram-scraper` skill (Apify), small and costed, confirmed each run; results go to `instagram_scrape_<date>.json`, never to the database.

The 10 topics: Bhavantar, MSP procurement and e-Uparjan, PM-Kisan, mandi prices, crop insurance, soybean, wheat and rabi sowing, fertiliser (DAP, urea), irrigation and machinery subsidy, MP Kisan portal and land records.

## The page, tab by tab

Four tabs follow the team's day: **Home** (what to do today), **Create** (make it), **Research** (where facts and ideas come from: Farmer searches, News & schemes, Farm press) and **Performance** (how posts did: Our account, Compare accounts, Add posts). Research and Performance have a row of section buttons at the top; each tab remembers the section last opened. Freshness chips at the top show how old each source is (News, Searches, Our account); a chip turns amber after 2 days, and clicking it opens where that source is updated.

### Home
- **Quick actions:** Write a script, Refine my script, Story series episode, Content calendar, Add a post, Refresh data. Each opens the right place with the cursor in the first field.
- **Due on the calendar** (team only): today and the next three days, with Write this.
- **Farmers are asking:** the three biggest groups of searched questions, with Write about this.
- **MP news now.** The newest MP farm headlines, Dainik Bhaskar first within a day.
- **Deadlines to post about.** Schemes with a deadline, soonest first, with the action a farmer must take. Always check the official notice before posting.

### Create
- **Content calendar** (team only). The team's posting plan by date, from its Excel sheet: today and the next two weeks first, then Later and Earlier. Each entry shows its formats (planned, or ✓ made) and **Write this** fills in the writer with the topic and the next format still to make. **Import a month (.xlsx)** reads a new sheet (`server/calendar_xlsx.py`: any sheet with a Date column and a Topic or Short Video column; columns named reel / short video, static post or carousel mark formats, "done" means made, "-" means not planned) and shows what it found before saving; re-importing the same sheet updates it. Dates Excel stored month-first (1 Sep saved as 9 Jan) are read the way that fits the sheet's other dates; impossible dates (a typo year) are skipped and listed. The October 2026 sheet is loaded from `data/calendar/` on deploy.
The content writer (AI, team sign-in). The content speaks for Madhya Pradesh's agriculture and rural development department: informative, factual and specific, in a respectful officer's voice, with no greeting, no invented facts and no promised outcomes.
- **Write new or Refine my script.** Write new: type or pick a topic (searched questions, open schemes, news) and list the team's **points to cover**, one per line; every point must appear with its numbers unchanged, and the page asks the AI once more for any missing point and shows anything still missing. Refine my script: paste the team's own script; the AI keeps its facts, numbers, dates and intent and improves the hook, the flow and the Hindi, adding no new facts. **Back to your original** brings back the pasted text (Undo returns to the refined one). Under the script, a **numbers and dates check** (done by the page, no AI) compares every number and month in the refined script and caption with your original and lists anything dropped, changed or new; it updates as you edit. The AI is also asked to list under "check" anything in your script that differs from the scheme data on the site (as fresh as the last Refresh). Neither catches a wrong fact that was already in your original: check against the official notice before posting.
- **Format:** reel (a Hindi voiceover in timed beats, `0:00–0:04 | …`, 30 to 60 s or fitted to the points), carousel (5 to 8 slides), post (80 to 120 words) or **story series episode**.
- **Story series** (a short drama reel series, 30–45 s an episode): give the series a name, its characters (a crop, a vegetable, a pest, a farmer family, and how they talk) and what it is about. Each episode is told by the characters, teaches one true farming lesson, and ends on a hook for the next. Pressing **Save changes** on an episode adds it to the series (private `series` collection) with a one-line summary, so the next episode knows what happened before. A new series is stored with its first saved episode. Each has one flow, hook then body then call to action, and ends by asking people to save it or share it with a farmer, because Instagram shows saved and shared posts to more people.
- **What you get:** the script (editable), an Instagram **caption** with **Copy caption** (caption plus hashtags), on-screen lines for reels, an English version, a "check before posting" list for anything the AI could not confirm, and hashtags from the measured list (each with its post count; tags the AI adds are marked "not measured"). "Written with …" shows which AI wrote it.
- **Editing:** Undo, Redo and Reset; **Save changes** keeps the script with its edits in the private `scripts` collection, **Saved scripts** reopens any of the last 30, the last one reopens by itself, and the browser warns before leaving unsaved edits. **Revise** rewrites it with reviewer feedback (or a general polish).
- **Online research** (on by default, needs `GEMINI_API_KEY`): before writing, Gemini searches Google for the topic and writes a fact sheet of at most 12 specific, current facts, each with its source, preferring official MP and central government sites, ICAR, the state agriculture universities, KVKs and IMD, plus a line of what is uncertain (`/api/research`, about 15–30 s, counted in `SAMPLE_DAILY_LIMIT`; Google's free search allowance applies). The writer uses those facts with their numbers exactly and lists anything uncertain under "check before posting". In Refine mode it fact-checks the pasted script instead (each claim CONFIRMED, DIFFERENT with the current value, or NOT FOUND); differences are listed under check, never changed silently. The card shows **Online research** with the facts, source links and the searches made. Overnight calendar drafts are researched the same way. Web pages are treated as data, and a person should still open the official source before posting a date, amount or dose.
- **Listen** (every format; the times, beat labels, slide labels and speaker names are not read out). Natural delivery comes from how the voice is directed, not from speeding it up: Google's expressive voices get a performance direction (emotion that follows the words: curious, concerned, reassuring, warm; smooth and continuous with no long pauses; a series is performed as an audio drama), and Sarvam Bulbul v3 runs warmer (`SARVAM_TEMPERATURE`, default 0.75) at a natural pace (`SARVAM_PACE`, default 1.0). Line breaks and "…" are turned into one flowing paragraph before speaking, because they make voices pause. Pick a voice next to Listen; **Compare voices** reads the first lines in five voices and **Use for the team** makes one the default for everyone (`meta/voice`). If the chosen voice fails, the other provider reads it and the player says so.
- **What the brief asks for:** principles taken from the team's best-performing reels (a hook that is a question farmers wonder about, a surprising why or a costly mistake; one topic; each line answering the last and raising the next; the why behind the practice; at least one concrete step worth saving; a closing line that sums it up), applied as principles rather than wording to copy. Scheme facts come only from the team's points and the desk's data; farming numbers the AI adds go under "check before posting".
- **Team style notes:** the AI gets a short fixed brief plus these notes as its system message. Ticking "Remember this for future scripts" under Revise stores that feedback (private `feedback` collection); "Suggest updated notes" turns new feedback into at most 10 general notes, shown against the current ones, and nothing changes until someone presses Apply (each version kept in the private `style` collection; Restore brings back an earlier one).

### Research: News & schemes
- **Refresh data.** The **Refresh now** button (team sign-in) and its live status.
- **Schemes.** Status and deadline; open schemes first, closed ones after.
- **News.** Grouped by topic (`newstags.py`, whole-word Hindi and English keywords, the topic word that comes first in the headline wins): procurement, schemes & insurance, inputs & machinery, pests & diseases, weather, market & prices, water & power, livestock & fisheries, farming practice; a farm headline with no topic word is **other farm news**, and MP news the search brought in that is not about farming (transfers, exams, politics) is **not about farming**, listed last and left off Home. Every import re-tags the stored headlines, so a change to the word lists reaches old news too. **new** marks items added in the last day.

### Research: Farmer searches
- What people in MP type into Google and YouTube, filterable by topic, questions only, source (in both Google and YouTube is a stronger signal) and text.
- **Topic groups.** Each topic's searches in intent clusters, with demand and, for the top 40 groups, YouTube evidence (videos, median views, Shorts vs longer).
- **Content plan.** Every group placed in Quick win / Keep going / Fill-in / Skip for now by relative demand (100 = the biggest group) and whether we posted on it lately, plus a 4-week calendar. Demand only: deadlines do not move a group up.
- **On Google for top questions.** First sites and "People also ask" for the top questions (Apify).
- **Write about this** (per group) opens the Create tab with the group's top question as the topic and its searches as the note to the writer. **Write brief** (AI, per group) writes a content brief.
- Autocomplete shows *what people type*, not *how many*.

### Performance: Compare accounts and Add posts
Our account against other MP accounts, from posts **logged by hand** or **imported from an Apify file**. Adding posts (Import an Apify file, Log a post, Logged posts) has its own section, **Add posts**.
- **Import an Apify file** (team sign-in): pick the JSON from Apify's Instagram reel or post scraper, type each account's followers from its profile, tick "This is our account" where it applies, and Import. Each post becomes a logged post (`ap-<code>`, plays count as views). Importing the same posts again updates their numbers and keeps tags added on the page. Commenters, tagged people, owner names and media links are not saved. Captions that ask to "comment a word" are flagged automatically.
- **By account**: posts, followers, median views, views per follower (the fair comparison between big and small accounts), likes and comments per view, and how many posts ask to comment a word.
- **Performance index**: views divided by that account's median views, so big and small accounts compare fairly.
- **What breakout posts have in common**, **content factors vs performance**, **words in hooks and captions**, **median views by format, hashtag and audio**.
- **Explain with Claude**: hypotheses, other explanations to rule out, and three tests to run.
- **Log a post**, with **Auto-tag with Claude** from the caption (check the tags before saving).
- Sample sizes everywhere; results are marked early below 10 posts per side.

### Research: Farm press
Krishak Doot weekly issues: topic counts (ads left out) and the items, by issue. Counts are what the paper prints, not what farmers need.

### Performance: Our account (team sign-in)
- **KPIs**: followers, median reach, share of reach from non-followers, shares and saves per reach, skip rate, watch time.
- **What the numbers say**: rule-of-thumb findings, each with the number of posts behind it.
- **Topics people want vs what we posted**: gap, quiet or covered per topic.
- **Why is reach low?** (Claude), **Tag untagged posts** (Claude, from captions), **Account over time** (snapshots), **Our posts**.

### Sign-in and safety
- One team password. Each address gets 6 tries per 5 minutes; when wrong passwords pile up from many addresses (over 200 in an hour), every address drops to one try per 10 minutes, so the team can still sign in while guessing stays slow. Changing `ADMIN_PASSWORD` on Render signs everyone out.
- The public refresh status shows only whether a refresh is running, done or failed; its details (which can name private numbers or a provider's error) are for the team and the 9 AM run. The team's notes on other accounts' posts are not shown to the public.
- Uploaded calendar files are read with a proper XML parser, at most 5,000 rows a sheet.

## Who sees what
- Public: news, schemes, searches, topic groups, content plan, Farm press, logged posts of other accounts.
- Team sign-in: our account numbers and snapshots, posting and editing, Refresh now, Claude buttons.

## Claude

- **AI buttons on the page** (content writer, briefs, explain, diagnose, tagging) go through the server, only for signed-in team members. **Order:** Sarvam AI first when `SARVAM_API_KEY` is set (`SARVAM_MODEL`, default sarvam-105b, reasoning off unless `SARVAM_REASONING` is set; made for Indian languages), then Gemini, then Claude; when one fails or is out of credits the next answers, and each script shows "Written with …". **Voice:** the team's chosen voice (Compare voices, saved in `meta/voice`; default Google's lively Sadachbia), then the other provider if it fails. Google speech models are picked automatically from the key's list (`GEMINI_VOICE` is the Google voice used when a Sarvam voice is chosen but fails); Sarvam uses `SARVAM_TTS_MODEL` (default bulbul:v3), `SARVAM_VOICE` (default shubh), `SARVAM_PACE` (default 1.0) and `SARVAM_TEMPERATURE` (default 0.75). The player shows which voice read it. **Research:** `/api/research` uses Gemini with Google Search (no Sarvam equivalent). With `GEMINI_API_KEY` set on Render they use Google Gemini (free tier; `GEMINI_MODEL`, default gemini-2.5-flash; the key is sent in a header, never in a URL). Otherwise `ANTHROPIC_API_KEY` uses Claude (`CLAUDE_MODEL`, `CLAUDE_MODEL_QUICK`). Without either, the buttons are greyed out. At most `SAMPLE_DAILY_LIMIT` AI calls a day (default 150), counted in the database so both server workers and restarts share one count; writing, research, voice and the overnight drafts all count. Each AI request stops within about 2 minutes however many providers are slow. On Gemini's free tier Google may use prompts to improve its models, so only public farm information is sent.
- **Hashtags** are not invented by the AI: they are ranked from posts logged or imported under Performance > Add posts (`A.hashtagStats`: posts, accounts, median performance index, tags with 3+ posts), so they get better as more Apify files are imported.
- **Without an API key**, Claude Code does the work and pushes the result (steps in CLAUDE.md):
  - "read this week's Krishak Doot" writes `data/press/krishakdoot_<date>.json` (only needed if the morning run could not read an issue);
  - a scheme change (an extended deadline, a new status) found in an official notice goes in `data/schemes/schemes_<date>.json` as `{"schemes": {"<id>": {changed fields}}}`; each entry is merged into the stored scheme once, a changed entry is applied again, and an update for a scheme the desk does not have needs a `name`. The page cannot edit schemes;
  The server loads new files from `data/press` and `data/schemes` on the next deploy. Anything deleted on the page stays deleted.

## How text is matched

Keywords match **whole words** (`textmatch.py`), so "धान" (paddy) does not match प्रधानमंत्री and "बीज" (seed) does not match बीजेपी. Common endings still match (किसान → किसानों, farmer → farmers). Text is Unicode-normalised first, so ड़ typed either way is the same.

The MP filter matches place names strictly ("धार" is Dhar, not आधार or धारा), ignores "दो गुना" (twice) and "Kerala MP" (member of parliament), and counts "भावांतर" alone as MP only when no other state is named. A misspelled place name is missed.

## Project layout

| Path | What it is |
|---|---|
| `refresh.py` | Data collector: news, autocomplete, clusters, YouTube evidence, own Instagram. Writes `refresh_YYYY-MM-DD.json`. |
| `textmatch.py` | Whole-word Hindi/English matching shared by the collectors. |
| `cluster.py`, `skill_clusters.py` | Intent clustering: word rules, or the SearchFit skill's saved clusters. |
| `yt_evidence.py` | YouTube evidence per search group. |
| `jobs/` | `jagat.py` (Krishak Jagat), `serp.py` (Google results via Apify), `press_krishakdoot.py` (weekly PDF, needs an API key). |
| `server/` | `app.py` (web server and API), `store.py` (database), `importer.py`, `refresher.py` (Refresh now), `build_site.py`, `shim.js`, `seed.json`, `static/` (built page). |
| `page/` | `page.template.html` (the page source), `analysis.js` (pure analysis functions), `build.py`. |
| `dist/page.html` | Built page, input to `server/build_site.py`. |
| `data/` | `skill_clusters/`, `press/`, `schemes/`, `calendar/` (loaded on deploy). |
| `tests/` | See below. |
| `Dockerfile`, `render.yaml` | Render deployment. The Dockerfile copies top-level `.py` files by name: add a new module there. |
| `.claude/` | `agents/refresh-agent.md`. |

## Changing the page

Edit `page/page.template.html` and `page/analysis.js`, never the built files. Then:

```bash
python3 page/build.py           # writes dist/page.html
python3 server/build_site.py    # writes server/static/index.html (what Render serves)
```

Commit all three outputs; Render does not rebuild the page.

## Running it on your machine

```bash
pip install -r server/requirements.txt
python3 page/build.py && python3 server/build_site.py
ADMIN_PASSWORD=choose-one IMPORT_TOKEN=at-least-twenty-characters-long python3 server/app.py
```

Open <http://127.0.0.1:8000>. Without `DATABASE_URL` it uses a local SQLite file (on Render a missing `DATABASE_URL` stops startup instead). To load data, run `python3 refresh.py --prev examples/refresh_2026-10-13.json` and post the file to `/api/import` with the import token, or sign in and press Refresh now.

`refresh.py` flags: `--out DIR`, `--prev PATH` (earlier file, for first-seen dates and "new" flags), `--quick` (news only), `--skill-clusters DIR`, `--yt` and `--yt-max N`, `--ig`, `--ig-refresh-token`.

## Tests

```bash
pip install -r server/requirements.txt
python3 tests/test_server.py      # API, sign-in, privacy, import, seeding
python3 tests/test_security.py    # API key never printed; login rate limit
python3 tests/test_fixes.py       # refresh lock, seeding keeps deletions, news clean-up, sorting, YouTube lengths
python3 tests/test_textmatch.py   # whole-word matching, tags, MP filter, clustering
python3 tests/test_mp_filter.py   # MP place filter on headlines
python3 tests/test_discovery.py   # discovered searches (fake autocomplete)
python3 tests/test_serp.py        # Google results job
python3 tests/test_ig.py          # Instagram parsing, token never leaks
python3 tests/test_page_syntax.py # the served page script is valid JavaScript (run after build_site.py)
python3 tests/test_calendar.py    # the Excel calendar reader, upload (team only) and seeding
python3 tests/test_autodraft.py   # overnight calendar drafts, "since the last refresh", the scheduled refresh, Gemini press reading
python3 tests/test_budget.py      # the daily AI limit: shared by both server workers, kept across restarts, no call uncounted
node tests/test_analysis.js       # page maths on synthetic rows
python3 tests/ui_test.py          # headless page test, needs Playwright
```

## Connecting our Instagram (one-time setup)

Uses Meta's official **Instagram API with Instagram Login**; the account must be a **Business or Creator** account.

1. Create an app at <https://developers.facebook.com> and add **Instagram API with Instagram Login**.
2. Add the account and generate a **long-lived access token** with the insights permission (check the exact permission name on the screen).
3. Set it as `IG_ACCESS_TOKEN` in Render's environment. Refresh now then adds our posts and a daily snapshot.
4. The token lasts 60 days: extend it with `python3 refresh.py --ig-refresh-token` (needs a token at least 24 hours old) and update Render.

The token lives only in the environment. It is never printed, written to the output file, sent to the page or to Claude.

**Collected per post:** reach, views, likes, comments, shares, saves, interactions, average and total watch time, estimated skip rate, caption, hook (first caption line), hashtags, permalink. **Per account:** followers, reach from followers vs non-followers (28 days), follows, top cities. Stories are skipped.

## Data stored

| Collection / doc | Contents |
|---|---|
| `news/<id>` | title, source, date, tag, url, added. Items with a date older than 75 days are removed on import |
| `queries/<topic>` | seeds, updated, items (q, kind, src, rank, first, last, days), up to 220 per topic |
| `clusters/<topic>` | intent groups: primary search, support, n, demand, demand100, YouTube evidence |
| `schemes/<id>` | name, status, deadline, action, url |
| `calendar/<id>` | date, topic, formats ({reel/post/carousel: planned or done}), sheet (team only) |
| `series/<id>` | name, characters, premise, episodes [{n, title, summary, scriptId}] (team only) |
| `ideas/<id>` | older content ideas (no longer shown on the page; kept in the database) |
| `reels/<id>` | logged posts, Apify imports (`ap-<code>`, with `followers`, `postedTime` in IST, `source: "apify"`) and our API posts (`ig-<mediaId>`, `own: true`) |
| `press/<issue date>` | one Krishak Doot issue |
| `snapshots/<date>` | our account over time (team only) |
| `scripts/<id>` | content writer work: topic, format, mode, caption, pasted original (refine), generated and edited text, alt hooks, on-screen lines, English, hashtags with evidence, check list, savedAt (team only) |
| `meta/run`, `meta/own`, `meta/serp`, `meta/refresh_run` | last refresh, our account summary (team only), Google results, Refresh now status |

Internal: `_seeded` (which files were loaded on deploy) and `_lock` (one refresh at a time). Never store names, phone numbers, Aadhaar or bank details.

## Honest limits

- **Not real time.** Data is as fresh as the last Refresh now, and Instagram insights lag up to 48 hours.
- **Search data shows what people type, not how many.**
- **YouTube evidence covers the top 40 groups only**, is YouTube not Instagram, and "Shorts" means up to 3 minutes by length (the API has no Shorts flag).
- **Instagram step** was built against Meta's documentation with canned responses; expect to adjust metric names on first real use. Missing metrics stay empty, not 0. Carousels have no insights from the API.
- **Small samples mislead.** A pattern in 5 posts is a lead, not a finding. Confounds the tool cannot see: account size, timing, collaborations, paid boosts.
- **The content plan ranks by search demand only**, not by deadlines.
- **Render's free plan sleeps** after about 15 minutes idle, so the first visit can take up to a minute.

## Not built yet

- A scheduled daily refresh (needs the workflow pushed, or a scheduler).
- Linking an idea to the post published from it, and per-topic, per-hashtag and per-visual results for our posts.
- Topic spike alerts and mention-volume trends per topic.

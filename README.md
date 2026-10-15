# Kisan Desk

Content intelligence for an Instagram account that explains government schemes and farming to **Madhya Pradesh farmers**.

It answers four questions that were previously answered by hand-reviewing reels:

1. **What is happening?** MP farm and scheme news, and what is trending in MP right now.
2. **What do farmers want to know?** The questions people type into Google and YouTube, in Hindi.
3. **What actually makes content perform?** A comparison of our posts and other accounts' posts that looks at *who is on screen, the hook, the topic and the feeling*, not only follower and view counts.
4. **Why is our own content not reaching its potential?** Diagnostics from our own Instagram analytics, plus topics people want that we have not covered.

Content ideas (hook + script for a reel, carousel or post) are produced in **English and Hindi**, English first.

---

## How it fits together

```
 your computer                                   Claude Artifact (hosted page)
┌──────────────────────┐   refresh_DATE.json    ┌─────────────────────────────┐
│ refresh.py           │ ─────────────────────▶ │  Kisan Desk page            │
│  • Google News RSS   │   (drop on the page)   │  • reads/writes shared DB   │
│  • Google/YouTube    │                        │  • analysis.js (pure maths) │
│    autocomplete      │                        │  • "Claude" buttons (sample)│
│  • Google Trends RSS │                        └─────────────────────────────┘
│  • Instagram API     │
│    (optional, own    │   Competitor posts are logged by hand on the page.
│    account only)     │   Instagram is never scraped.
└──────────────────────┘
```

The page has **no network access of its own** (Artifact sandbox). So data collection runs on your computer in `refresh.py`, and you hand the result to the page by dropping a JSON file on it. This also keeps your Instagram token off the page entirely.

## Project layout

| Path | What it is |
|---|---|
| `refresh.py` | One-command data collector. Writes `refresh_YYYY-MM-DD.json`. |
| `page/page.template.html` | The page (HTML, CSS, JS) with a marker where the analysis code goes. |
| `page/analysis.js` | Pure analysis functions (no DOM). The "brain" of the Compare and Our account tabs. |
| `page/build.py` | Inlines `analysis.js` into the template and writes `dist/page.html`. |
| `dist/page.html` | The built file that is published as the Artifact. |
| `tests/test_analysis.js` | Node test of the maths using synthetic rows. |
| `tests/test_ig.py` | Tests Instagram parsing with canned responses. Asserts the token never appears in output. |
| `tests/ui_test.py` | Headless-browser test of the page against a mock database. Needs Playwright. |
| `examples/refresh_2026-10-13.json` | A real sample of what `refresh.py` produces (no Instagram data). |
| `CLAUDE.md` | Notes for Claude Code when working in this repo. |

## Quick start

```bash
pip install requests
python3 refresh.py --prev examples/refresh_2026-10-13.json   # takes about a minute
```

Then open the page, go to **Updates → Refresh data**, choose the new `refresh_*.json` and press **Import**.

Options:

| Flag | Effect |
|---|---|
| `--out DIR` | Where to write the file (default: current folder). |
| `--prev PATH` | An earlier refresh file (or a folder of per-topic files). Lets queries show first-seen dates and "new" flags. Always pass your previous file. |
| `--quick` | News and trends only, about 20 seconds. Skips the autocomplete step. |
| `--ig` | Also pull our own Instagram posts and insights (see below). |
| `--ig-refresh-token` | Extends the Instagram token's 60-day life and saves it to `ig_token.txt`. |

## The page, tab by tab

A row of freshness chips at the top shows how old each source is (News, Searches, Trends, Our account). A chip turns amber after 2 days.

### Today
- **Trending in MP now.** Google Trends for Madhya Pradesh. Farm-related items come first and are marked; most trends are not about farming, so the page shows 4 and offers "Show all".
- **Deadlines to post about.** Schemes with a deadline, soonest first, with the action a farmer must take. Dates come from the sources linked in each scheme; always check the official notice before posting.
- **Content ideas.** Saved hooks and scripts, English first and Hindi below (switch with the language selector: English + Hindi, English only, Hindi only). Each has a "Copy script" button.
- **Draft ideas now** (Claude). Asks Claude for 3 ideas based only on the schemes, news and logged posts in the database. It is told not to invent dates, amounts or eligibility and to end each idea with a next step for the farmer and a note that the department decides.

### Updates
- **Refresh data.** Import a `refresh_*.json` file. It writes news, search topics, trends, the run status and (if present) our Instagram posts. Your manual tags on existing posts are not overwritten. Needs Contributor access.
- **Schemes.** Table of schemes with status and deadline.
- **News.** MP farm news from Google News, tagged (procurement, scheme, inputs, pest, weather, market, other) and filterable. A **new** pill marks items added in the last day.

### Searches
What people in MP type into Google and YouTube, collected from the public autocomplete endpoints across 10 topics (Bhavantar, MSP procurement, PM-Kisan, mandi prices, crop insurance, soybean, wheat/rabi, fertiliser, irrigation and subsidy, MP kisan portal).
- Filter by topic, by questions vs all queries, by source (in both Google and YouTube is a stronger signal) and by text.
- **Words that keep showing up** and a count of question words.
- **Turn top questions into ideas** (Claude). Builds ideas that answer the top searched questions using only facts already in the database; where the facts do not answer a question it makes a "what to check" idea.
- Limit to know: autocomplete shows *what people type*, not *how many*. Google's "People also ask" boxes are not collected because there is no legitimate way to scrape them.

### Compare
Our account against other MP accounts, built from posts **you log by hand** (copy the numbers from a reel; nothing is fetched from Instagram).
- **Performance index.** A post's views divided by that account's median views. 1.0x is a normal post for that account, so big and small accounts can be compared fairly.
- **What breakout posts have in common.** Posts above a threshold (default 50,000 views, editable) are compared with the rest to see which factors are over-represented. This is where the "politician clip speaking about a scheme gets high views and shares" observation gets tested.
- **Content factors vs performance.** Median index with a factor vs without it (who is on screen, language, hook type, feeling, scheme named, amount, date, place, text overlay, call to action, format).
- **Words in hooks and captions** by performance with the word vs without it.
- **Median views by format, hashtag and audio**, and top posts.
- **Explain with Claude.** Gives Claude the numbers and asks for hypotheses, other explanations to rule out (account size, timing, tagged accounts, paid boosts, small samples), and three tests to run next.
- **Log a post.** The form for adding posts. **Auto-tag with Claude** fills in who is on screen, language, hook type and feeling from the caption; check the tags before saving.
- Everything shows the sample size and warns when there are fewer than 10 posts per side.

### Our account
Our own Instagram analytics (needs `--ig`, see below).
- **KPIs:** followers, median reach per post, share of reach from non-followers, shares and saves per reach, estimated skip rate and average watch time.
- **What the numbers say.** Rule-based findings, each with the number of posts it rests on: reach mostly from followers, reach below follower count, many plays skipped at once, shares lower than other accounts, saves vs shares, format differences, too few posts in 4 weeks, and best vs weakest hooks. The thresholds are rules of thumb, not Meta rules, and the page says so.
- **Topics people want vs what we posted.** For each search topic: questions searched, news in the last 3 days, our posts in the last 14 days. Status: *gap* (demand and no post from us), *quiet*, or *covered*.
- **Diagnose with Claude.** Claude reads the findings, post numbers, topic gaps and farm-related trends and gives likely reasons (labelled hypotheses), what is working, and five changes in priority order, with an English and Hindi hook for each gap.
- **Tag untagged posts.** Batch-tags our imported posts so they count in the Compare patterns. Never overwrites existing tags.
- **Our posts.** Table of recent posts with reach, views, shares/reach, saves/reach, skip rate and hook.

## Connecting our Instagram (one-time setup)

Uses Meta's official **Instagram API with Instagram Login**. No Facebook Page is needed, but the account must be a **Business or Creator** (professional) account.

1. Create an app at <https://developers.facebook.com> and add the product **Instagram API with Instagram Login**.
2. Add the Instagram professional account to the app and generate a **long-lived access token** with the insights permission. *(Check the exact permission name on the screen; it was not verified when this was written.)*
3. Run:
   ```bash
   export IG_ACCESS_TOKEN="your-token"
   python3 refresh.py --ig --prev refresh_<last>.json
   ```
4. Drop the new file on **Updates → Refresh data**.
5. The token lasts 60 days. Before it expires, run `python3 refresh.py --ig-refresh-token` (the token must be at least 24 hours old).

**Security.** The token is read only from the `IG_ACCESS_TOKEN` environment variable. It is never printed, never written to the output file, and never sent to the page or to Claude. `ig_token.txt` (created only by `--ig-refresh-token`) is chmod 600 and git-ignored.

**What is collected:** for each recent reel/post: reach, views, likes, comments, shares, saves, interactions, average watch time, total watch time, estimated skip rate, caption, hook (first caption line), hashtags and permalink. For the account: followers, reach split between followers and non-followers (28 days), follows/unfollows, and top cities (needs 100+ followers). Stories are skipped.

## Honest limits

- **Not truly real time.** Instagram insights lag by up to 48 hours, so the newest posts look smaller than they will end up. News and searches refresh each time you run `refresh.py`; nothing is scheduled.
- **Instagram step is untested against a real account.** It was tested with canned responses shaped like Meta's documentation. Expect to adjust metric names or the permission name on first real use. Metrics Meta does not return are left empty, not shown as 0.
- **Carousels have no insights** from the API.
- **Other accounts** are never fetched. Their numbers are logged by hand. Instagram is not scraped.
- **Small samples mislead.** The Compare tab labels results as early until there are enough posts. A pattern in 5 posts is a lead, not a finding. Confounds the tool cannot see: account size, topic timing, tagged or collaborating accounts, paid boosts.
- **Search data shows what people type, not how many.**
- **Claude buttons** run on the viewer's Claude account and need the viewer to grant access the first time.

## Data stored on the page (Artifact database)

| Collection / doc | Contents |
|---|---|
| `news/<id>` | title, source, date, tag, url, added |
| `queries/<topic>` | topic, seeds, updated, items (q, kind, src, rank, first, last, days) |
| `schemes/<id>` | name, status, deadline, action |
| `ideas/<id>` | format, hook, script, hook_en, script_en, keywords, hashtags, basis, date |
| `reels/<id>` | logged posts (other accounts, own manual posts) and imported own posts (`ig-<mediaId>`, `source: "api"`, `own: true`) |
| `meta/run`, `meta/trends`, `meta/own` | last refresh status, trends list, own account summary |

Do not store names, phone numbers, Aadhaar or bank details in any of these.

## Building, testing and publishing

```bash
python3 page/build.py                     # writes dist/page.html
node tests/test_analysis.js               # maths on synthetic rows
python3 tests/test_ig.py                  # Instagram parsing, token never leaks
pip install playwright && playwright install chromium
python3 tests/ui_test.py                  # headless UI test with a mock database
```

Publish `dist/page.html` with the Claude **Artifact** tool using the same file path each time to keep the same URL. Capabilities the page needs: `db`, `user`, `sample`. The file has no doctype/head/body because the Artifact tool adds them.

## Not built yet (ideas)

- **Scheduling** the refresh (deliberately left out for now).
- **Topic spike alerts** and a **mention-volume trend per topic** from the news and search data already collected.
- **Sentiment/feeling labels on news and comments** (worry, anger, hope) using Claude.
- **Screenshot import** of a competitor reel's stats (needs the `sample` capability with images).

## Update: clusters, folding UI, refresh agent

- **cluster.py** (stdlib only): groups every searched query into intent clusters inside 10 topic pillars, using the SearchFit keyword-clustering method (one cluster = one piece of content, one primary keyword, 3-15 queries, tiny clusters merged into "general"). `refresh.py` writes the result under `clusters` in the refresh JSON and the page stores it in the `clusters/<topic>` collection.
- **Folding UI**: panels and cluster rows open and close on click. Long explanations are hidden until you turn on **Explain** in the header.
- **On Google for top questions**: a panel that appears when a refresh file contains `serp` data (first sites and "People also ask"), stored in `meta/serp`.
- **Refresh agent**: `.claude/agents/refresh-agent.md` is a Claude Code subagent that runs `refresh.py --prev`, validates the file and reports. Nothing is scheduled.
- Word-rule clustering is a starting point: check labels against the queries.
- **Content plan** (Searches tab): SearchFit content-strategy priority matrix (Quick win / Keep going / Fill-in / Skip for now) over all clusters, plus a 4-week calendar. Rule-based on relative demand and our own coverage.
- **Write brief** (per cluster, needs Claude access): SearchFit content-brief structure, with Hindi/Hinglish/English wording localised rather than translated word for word (content-translation principles).

## Evidence, not guesses (YouTube step)
- Format labels (carousel, post, reel) are no longer guessed from question wording. `cluster.py` still groups searches by question words, which is a starting point you should check.
- `python3 refresh.py --prev <file> --yt` (needs `YOUTUBE_API_KEY` in your environment, never in files) fetches, for the top clusters (`--yt-max`, default 25, about 100 quota units each), the Hindi videos from the last 90 days for each cluster's main search. It records views, age, length and channel, and compares Shorts (60 seconds or less) with longer videos using views per day. The page shows these numbers, the sample sizes and the top three videos, and says when there are too few videos to compare. No recommendation is made.
- Limits: this is YouTube, not Instagram. Views per day adjust for age only; channel size and topic also move views. Instagram evidence comes from `--ig` (our own posts) and posts you log on the Compare tab.
- `tests/` use canned YouTube responses. The step has not been run against the real API.

## Clusters made by the SearchFit skill (current default)
- The grouping now comes from running the installed `searchfit-seo:keyword-clustering` skill in Claude on each topic's queries. Results are saved in `data/skill_clusters/<topic>.json` (clusters, orphans, and queries set aside as noise or other states, each with a reason).
- `python3 refresh.py --prev <file> --skill-clusters data/skill_clusters` recomputes demand from fresh autocomplete data (the model never writes demand numbers), drops what the skill set aside, and puts searches the skill has not seen into "New searches, not yet reviewed". Without the flag, `cluster.py` word rules are used.
- Re-run the skill on a topic when its "not yet reviewed" group grows. Skill output varies between runs, and about 5% of what it sets aside is a real farmer query (mostly searches that belong to another topic), so spot-check the reasons.

## Account over time (own page only)
Own tab > "Account over time": followers, posts in the last 30 days, average likes/comments/views, and engagement rate = (avg likes + avg comments per post, last 30 days) / followers, with trend lines. History lives in the `snapshots` collection (one doc per date, `source` = ig-api or manual). A snapshot is written automatically when a refresh made with `--ig` is imported, or by hand with "Save today's snapshot" (type followers, optionally paste likes, comments, views per post from the profile). A trend needs 2+ snapshots on different days; under 5 posts the rate is marked "not enough yet". No competitor data is used.

## Discovered searches (outside our topics)
The fixed topics only find what their starting phrases lead to. So each refresh also asks Google and YouTube autocomplete with broad roots (किसान, खेती, मध्य प्रदेश किसान) followed by each Hindi letter, with words that recur in 3+ of the day's MP farm headlines (places and filler words left out), and with the previous run's strongest discovered searches. Results land in the "discovered" topic on the Searches tab, each tagged with the nearest of our topics when one fits; brands, films and songs are dropped. It is still autocomplete: it shows popular searches, not a complete list and not search counts. The discovered topic is not used for "Biggest gap".

## Farm press (Krishak Doot weekly)
`data/press/krishakdoot_YYYY-MM-DD.json` holds one issue read from the public weekly PDF (https://krishakdoot.org/weekly-news-paper/): headline as printed, page, type (news/advisory/editorial/event/advertorial/ad), topics, place, and a summary in our own words. No article text is copied. Import the file on the Updates tab; the "Farm press" tab shows topic counts (ads left out) and the items. Counts are what the paper prints, not what farmers need.
Without an Anthropic API key on the server: ask Claude Code to "read this week's Krishak Doot". It reads the PDF page images, writes `data/press/krishakdoot_<issue date>.json` in the format above, and pushes it; the server loads any issue in that folder it does not have yet when Render redeploys.

## Hosting
See DEPLOY.md. server/ = web server and database API, jobs/ = Krishak Jagat headlines and the weekly Krishak Doot reader, .github/workflows/refresh.yml = the daily refresh.

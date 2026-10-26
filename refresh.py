#!/usr/bin/env python3
"""Kisan Desk: one-command data refresh.

Collects, from public sources (no scraping of Instagram):
  1. News: Google News RSS for MP farm and scheme topics, last 3 days, MP-relevant only.
  2. Searches: Google and YouTube autocomplete, expanded with Hindi question words.
  2b. Clusters: the searches grouped by what the farmer wants to do (cluster.py, no network).
  3. Your own account (optional, --ig): analytics from Meta's official "Instagram API with Instagram Login".
     Needs an Instagram Business or Creator account and a long-lived access token in the IG_ACCESS_TOKEN
     environment variable. The token is only used by this script. It is never written to the output file.
Writes refresh_YYYY-MM-DD.json. Drop that file onto the "Refresh data" panel in the page.

Usage:  python3 refresh.py [--out DIR] [--prev PATH] [--quick] [--ig] [--ig-refresh-token]
  --prev   an earlier refresh_*.json, or a folder of per-topic query files, so queries get first-seen dates and 'new' flags
  --quick  skip the autocomplete step (news only, about 20 seconds)
  --ig     also pull your own account's posts and insights
  --ig-refresh-token  extend the token's 60-day life (needs a token at least 24 hours old); saves it to ig_token.txt
Needs: Python 3.8+ and `pip install requests`."""
import argparse, datetime as dt, hashlib, html, json, os, re, sys, time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yt_evidence  # measured YouTube evidence per cluster (needs YOUTUBE_API_KEY)
import skill_clusters  # clusters made by the SearchFit skill, with demand recomputed here
import cluster  # keyword clustering (SearchFit method), see cluster.py
import textmatch as TM  # whole-word Hindi/English keyword matching

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TODAY = dt.datetime.now(IST).date().isoformat()
H = {"User-Agent": "Mozilla/5.0"}

NEWS_QUERIES = [
    ("भावांतर योजना", "hi"), ("सोयाबीन मंडी भाव मध्य प्रदेश", "hi"), ("मध्य प्रदेश किसान योजना", "hi"),
    ("मध्य प्रदेश एमएसपी खरीदी पंजीयन", "hi"), ("मध्य प्रदेश गेहूं बुवाई खाद डीएपी", "hi"),
    ("मध्य प्रदेश फसल बीमा किसान", "hi"), ("मध्य प्रदेश कृषि मंत्री किसान", "hi"),
    ("मध्य प्रदेश मौसम फसल बारिश", "hi"), ("मध्य प्रदेश सोयाबीन रोग कीट", "hi"),
    ("मध्य प्रदेश मंडी भाव आज", "hi"), ("Madhya Pradesh farmers scheme", "en"),
    ("Madhya Pradesh soybean mandi price", "en"), ("Madhya Pradesh agriculture news", "en"),
    # Dainik Bhaskar's MP coverage, read through Google News (headline + link only). bhaskar.com itself is not
    # fetched: its robots.txt blocks AI crawlers. The MP filter below drops its stories from other states.
    ("site:bhaskar.com मध्य प्रदेश किसान", "hi"), ("site:bhaskar.com मध्यप्रदेश किसान", "hi"),
    ("site:bhaskar.com मध्य प्रदेश मंडी भाव", "hi"), ("site:bhaskar.com मध्य प्रदेश खेती फसल", "hi"),
]
MP_TERMS = ["मध्य प्रदेश", "मध्यप्रदेश", "एमपी", "मप्र", "म.प्र.", "म. प्र.", "म.प्र", "madhya pradesh", "mp", "m.p.", "मोहन यादव", "भावांतर",
            # all districts (Hindi), including old and new names
            "भोपाल", "इंदौर", "उज्जैन", "जबलपुर", "ग्वालियर", "रीवा", "नीमच", "मंदसौर", "सीहोर", "विदिशा", "रतलाम", "देवास", "हरदा",
            "नर्मदापुरम", "होशंगाबाद", "छिंदवाड़ा", "बैतूल", "खरगोन", "खंडवा", "धार", "झाबुआ", "सतना", "कटनी", "शिवपुरी", "गुना",
            "अशोकनगर", "टीकमगढ़", "छतरपुर", "दमोह", "बालाघाट", "शाजापुर", "मुरैना", "राजगढ़", "सिवनी", "मंडला", "भिंड", "दतिया",
            "शहडोल", "सिंगरौली", "उमरिया", "अनूपपुर", "डिंडोरी", "डिंडौरी", "नरसिंहपुर", "रायसेन", "आगर मालवा", "बड़वानी", "अलीराजपुर",
            "बुरहानपुर", "श्योपुर", "निवाड़ी", "मैहर", "पांढुर्णा", "मऊगंज", "मालवा", "निमाड़", "बुंदेलखंड", "चंबल",
            # English spellings used in English and Hinglish headlines
            "indore", "bhopal", "ujjain", "jabalpur", "gwalior", "dewas", "ratlam", "mandsaur", "neemuch", "sehore", "vidisha",
            "hoshangabad", "narmadapuram", "chhindwara", "betul", "khargone", "khandwa", "rewa", "satna", "katni", "shivpuri",
            "morena", "bhind", "datia", "shajapur", "rajgarh", "raisen", "damoh", "chhatarpur", "tikamgarh", "balaghat", "seoni",
            "mandla", "shahdol", "singrauli", "umaria", "anuppur", "dindori", "narsinghpur", "harda", "barwani", "burhanpur",
            "jhabua", "alirajpur", "sheopur", "niwari", "maihar", "ashoknagar", "malwa"]
# Strict whole words (no endings): "धार" must not match "आधार", "धार्मिक" or "धारा", nor "एमपी" inside "एमपीएल".
_MP_RE = TM.compile_words(MP_TERMS, endings=False)
# Names that are also everyday words count only when used as a place: "सागर" (sea, a first name), "सीधी" (straight, as in
# सीधी बुवाई), "पन्ना" (page), "आगर", "sagar". As a place they are followed by में / जिले / की मंडी / संभाग / a comma, or
# another MP place is named.
_PLACE_ONLY = TM.compile_words(["सागर", "सीधी", "पन्ना", "आगर", "sagar", "sidhi", "panna", "dhar"], endings=False)
_AS_PLACE = re.compile(r"\s*(?:में|जिले|जिला|जिल|के किसान|की मंडी|मंडी|संभाग|शहर|के |की |का |[:,।|-]|"
                       r"district|distt|dist\b|mandi|division|farmers?|kisan|collector|administration|police|city|town|village|"
                       r"tehsil|block|krishi|agri|soybean|wheat|garlic|onion|cotton|crop)", re.I)
# English place names that are also surnames ("Dhar"): as a place they also come after "in / at / from / near".
_BEFORE_PLACE = re.compile(r"(?:\b(?:in|at|from|near|of)\s+)$", re.I)
# Words that are also ordinary words, removed before matching: "दो गुना" (twice), "Kerala MP" (member of parliament).
# ("UP MP" is not removed: it names both states.)
_NOT_PLACE = re.compile(r"(?:दो|तीन|चार|पांच|पाँच|दस|सौ|कई|\d+)\s*गुना|"
                        r"\b(?:bjp|congress|aap|tmc|dmk|bsp|ncp|rjd|jdu|lok sabha|rajya sabha|former|ex|sitting|local|"
                        r"kerala|punjab|bihar|rajasthan|gujarat|maharashtra|karnataka|haryana|delhi|odisha|assam|bengal)[\s-]+mp\b", re.I)
# Bhavantar alone also names Haryana's scheme, and Malwa, Nimar, Bundelkhand and Chambal reach into Punjab, Rajasthan or UP:
# these count for MP only if no other state is named.
_SHARED = {"भावांतर", "मालवा", "निमाड़", "बुंदेलखंड", "चंबल", "malwa"}
_OTHER_STATE = TM.compile_words(["हरियाणा", "राजस्थान", "गुजरात", "महाराष्ट्र", "पंजाब", "बिहार", "उत्तर प्रदेश", "छत्तीसगढ़",
                                 "haryana", "rajasthan", "gujarat", "maharashtra", "punjab", "bihar", "uttar pradesh", "chhattisgarh"])


def is_mp(text):
    """True if the text names Madhya Pradesh, an MP district or MP-only terms as a whole word."""
    t = _NOT_PLACE.sub(" ", TM.norm(text))
    hits = {m.group(0).lower() for m in _MP_RE.finditer(t)}
    if hits and hits <= _SHARED and _OTHER_STATE.search(t):   # Bhavantar or a region that spans states, with another state named
        return False
    if hits:
        return True
    # a place name that is also an everyday word: only as a place, and not when another state is named
    return any(_AS_PLACE.match(t, m.end()) or _BEFORE_PLACE.search(t[:m.start()]) for m in _PLACE_ONLY.finditer(t)) \
        and not _OTHER_STATE.search(t)


from newstags import tag_of   # topic tags, shared with jobs/jagat.py and the server (which re-tags stored news)


from newstags import news_key   # shared with the server, which drops duplicate stored headlines






def norm(s): return " ".join(str(s).split()).strip()


def get(url, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, headers=H, timeout=20)
            if r.status_code == 200:
                return r.text
        except Exception:
            pass
        time.sleep(1 + i)
    return None


# ---------------- news ----------------
def fetch_news():
    seen, out, failed = {}, [], 0
    def one(q):
        hl, ceid = ("hi", "IN:hi") if q[1] == "hi" else ("en-IN", "IN:en")
        url = f"https://news.google.com/rss/search?q={quote(q[0] + ' when:3d')}&hl={hl}&gl=IN&ceid={ceid}"
        return get(url)
    with ThreadPoolExecutor(max_workers=4) as ex:
        texts = list(ex.map(one, NEWS_QUERIES))
    for text in texts:
        if not text:
            failed += 1
            continue
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            failed += 1
            continue
        for it in root.iter("item"):
            title = html.unescape(it.findtext("title") or "")
            src = (it.find("source").text if it.find("source") is not None else "") or ""
            if src and title.endswith(" - " + src):
                title = title[: -len(src) - 3]
            title = norm(TM.norm(title))
            if not title or not is_mp(title):
                continue
            try:
                d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(IST).date().isoformat()
            except Exception:
                d = TODAY
            key = news_key(title)
            if key in seen:
                continue
            tag = tag_of(title)
            doc = {"title": title, "source": src, "date": d, "tag": tag, "url": it.findtext("link") or "", "added": TODAY}
            seen[key] = True
            out.append((d + "-" + hashlib.sha1(key.encode()).hexdigest()[:10], doc))
    out.sort(key=lambda x: x[0], reverse=True)
    return [dict(id=i, **d) for i, d in out[:80]], failed


# ---------------- autocomplete ----------------
SEEDS = {
    "bhavantar": ["भावांतर योजना", "सोयाबीन भावांतर"],
    "msp-procure": ["एमएसपी पंजीयन", "ई उपार्जन पंजीयन", "धान खरीदी मध्य प्रदेश"],
    "pm-kisan": ["पीएम किसान", "पीएम किसान ई केवाईसी"],
    "mandi-price": ["सोयाबीन मंडी भाव", "गेहूं मंडी भाव", "चना मंडी भाव", "मध्य प्रदेश मंडी भाव"],
    "crop-insurance": ["फसल बीमा", "फसल बीमा क्लेम"],
    "soybean": ["सोयाबीन", "सोयाबीन रोग", "सोयाबीन कटाई"],
    "wheat-rabi": ["गेहूं बुवाई", "गेहूं की किस्म", "चना बुवाई"],
    "fertiliser": ["डीएपी खाद", "यूरिया खाद", "डीएपी की कमी"],
    "irrigation-subsidy": ["ड्रिप सिंचाई सब्सिडी", "कृषि यंत्र अनुदान", "किसान ट्रैक्टर सब्सिडी"],
    "kisan-portal": ["एमपी किसान पोर्टल", "किसान कल्याण योजना मध्य प्रदेश", "भूलेख खसरा खतौनी"],
}
EXPAND = ["", " क्या है", " कैसे", " कब", " कितना", " कहाँ", " क्यों", " ऑनलाइन", " लिस्ट", " आवेदन", " हेल्पलाइन", " नंबर",
          " आज", " अंतिम तारीख", " mp", " मध्य प्रदेश", " क", " म", " स", " प"]
QWORDS = ["क्या", "कैसे", "कब", "कितना", "कितने", "कहाँ", "कहां", "क्यों", "कौन", "किसे", "कैसा"]
Q_RX = TM.compile_words(QWORDS, endings=False)   # "कब" is a question word; "कबड्डी" and "कबाड़" are not


def is_question(q):
    return "?" in q or TM.has(Q_RX, q)

# ---------------- discovered searches: not limited to the topic list above ----------------
# Starting points that do not depend on our guesses: broad roots with each letter (what autocomplete offers for
# "किसान क...", "खेती ब..."), words that recur in today's MP farm headlines, and the strongest searches the last run found.
ROOTS = ["किसान", "खेती", "मध्य प्रदेश किसान"]
LETTERS = list("अआइउएओकखगघचछजझटडतथदधनपफबभमयरलवशसह")
QEXP = ["", " क्या है", " कैसे", " कब"]
COMMON = set(("के की का में से को और पर है हैं ने लिए एवं तथा भी तक कर करें किया गया गई गए होगा होगी नहीं अब आज साथ बाद "
              "योजना किसान किसानों मध्य प्रदेश मध्यप्रदेश एमपी भाव मंडी कृषि फसल पीएम कमी सरकार जिले जिलों दिन साल लाख करोड़ "
              "अक्टूबर नवंबर दिसंबर जनवरी बड़ी बड़ा नई नया खबर अपडेट जानें जानिए अलर्ट बदलेगा बदला होंगे मिलेगा मिलेगी संघ आसार करवा करवाएं करवाना करवाया करवाने करवाते कराएं कराना कराया कराने कराते मिलेगा मिलेगी मिलेंगे मिलेंगी सकते सकती सकता रहे रही रहा जाएगा जाएगी जाएंगे होंगे होगी").split())
# MP district and city names: common in headlines, but "<city> क्या है" finds city searches, not farm ones
PLACES = set(("भोपाल इंदौर उज्जैन जबलपुर ग्वालियर सागर रीवा सतना कटनी सीहोर विदिशा रायसेन रतलाम देवास हरदा नर्मदापुरम होशंगाबाद बैतूल "
              "छिंदवाड़ा सिवनी बालाघाट मंडला डिंडोरी शहडोल उमरिया अनूपपुर सीधी सिंगरौली पन्ना छतरपुर टीकमगढ़ निवाड़ी दमोह नरसिंहपुर "
              "खंडवा खरगोन बुरहानपुर बड़वानी धार झाबुआ अलीराजपुर शाजापुर आगर मंदसौर नीमच राजगढ़ गुना अशोकनगर शिवपुरी दतिया भिंड मुरैना "
              "श्योपुर मैहर पांढुर्णा मऊगंज चंबल मालवा निमाड़ बुंदेलखंड महाकौशल").split())
# autocomplete for "किसान ..." also returns brands, films and songs; these words mark results that are not farm searches
NOT_FARM = set("चटनी जैम सॉस केचप मूवी फिल्म गाना गाने सॉन्ग शायरी गेम कविता निबंध ड्राइंग भाषण कहानी शायरी बहुरिया चौथ पूजा पूजन व्रत कथा आरती मुहूर्त मेहंदी रंगोली त्योहार त्यौहार करवाचौथ भजन गीत लोकगीत डांस कॉमेडी जोक्स चुटकुले कार्टून फलन परिभाषा कक्षा".split())
ALIASES = {"pm-kisan": ["सम्मान निधि"]}   # topics whose seed words are all common words
DEV = re.compile(r"[\u0900-\u097F]+")


JUNK_PHRASE = re.compile(r"नंबर\s*(?:वन|1|एक)\b|number\s*(?:one|1)\b|\bno\.?\s*1\b|ringtone|रिंगटोन|whatsapp|व्हाट्सएप स्टेटस|status video|"
                         r"किसे कहते|प्रश्न उत्तर|question answer|\bmcq\b|\bclass\s*\d|\bpdf\b|\bnotes\b|\bbhajan\b|\bsongs?\b|\bmovie\b|\bmp[34]\b|\bvideo song|\bdj\b|\bremix\b", re.I)   # YouTube's generic endings
# "बारिश क्या है", "बारिश कैसे होती है": one word asked about in general, a school question rather than a farmer's
DEFINITION = re.compile(r"^\S+\s+(?:क्या है|क्या होता है|क्या होती है|कैसे होती है|कैसे होता है|कैसे बनता है|कैसे बनती है|किसे कहते हैं)$")
OTHER_PLACES = TM.compile_words(["यूपी", "दिल्ली", "delhi", "up", "u.p.", "बिहार", "राजस्थान", "हरियाणा", "पंजाब", "गुजरात", "महाराष्ट्र",
                                 "छत्तीसगढ़", "उत्तर प्रदेश", "bihar", "rajasthan", "haryana", "punjab", "gujarat", "maharashtra",
                                 "chhattisgarh", "uttar pradesh", "jharkhand", "झारखंड", "odisha", "ओडिशा"], endings=False)


def junk_query(q, topic):
    """An autocomplete result not worth keeping, for any topic: a film, song or story ("फसल बीमा क्लेम मूवी"), a
    "नंबर वन" filler, a search cut off mid-word ("कितना ह"), or one about another state and not MP ("यूपी भूलेख").
    Discovered searches must also be about farming at all."""
    ws = q.split()
    if NOT_FARM & set(words(q)) or JUNK_PHRASE.search(q):
        return True
    if ws and DEV.fullmatch(ws[-1]) and len(ws[-1]) == 1:   # one letter at the end: cut off mid-word ("कितना ह", "आज क")
        return True
    if OTHER_PLACES.search(TM.norm(q)) and not is_mp(q):
        return True
    return topic == "discovered" and (tag_of(q) == "not-farm" or bool(DEFINITION.match(q.strip())))


def not_farm_search(q):
    """A discovered search that is not about farming: a festival or film word, or no farm word at all (newstags' lists:
    किसान, खेती, crops, schemes, inputs, weather...). Searches under our own topics are farm searches by their seed."""
    return bool(NOT_FARM & set(words(q))) or tag_of(q) == "not-farm"


def words(text):
    return [w for w in DEV.findall(str(text)) if len(w) >= 3]


# farm words too general to start a search from: "उत्पादन क्या है", "बारिश क्या है" find school questions, not farmers'
GENERIC = set("उत्पादन उपज फसल फसलों खेती किसान किसानों कृषि बारिश वर्षा मौसम मिट्टी मृदा प्रशिक्षण रबी खरीफ पानी सिंचाई खेत खेतों".split())


def news_terms(news, n=8, min_headlines=3):
    """Farm words found in at least `min_headlines` of today's headlines, minus common words and words our topics already use.
    A headline word with no farm meaning ("परियोजना", "हजार", a name) only finds searches about other things."""
    seen_words = {w for seeds in SEEDS.values() for s in seeds for w in words(s)} | {w for r in ROOTS for w in words(r)}
    cnt = {}
    for item in news:
        for w in set(words(item.get("title", ""))):
            if w not in COMMON and w not in PLACES and w not in seen_words and w not in GENERIC and tag_of(w) != "not-farm":   # specific farm words only
                cnt[w] = cnt.get(w, 0) + 1
    return [w for w, c in sorted(cnt.items(), key=lambda x: (-x[1], x[0])) if c >= min_headlines][:n]


def snowball(prev_doc, n=5):
    """The last run's strongest discovered searches (suggested by both Google and YouTube), used as starting points this time."""
    items = [i for i in (prev_doc or {}).get("items", []) if i.get("kind") == "search" and len(i.get("src", [])) > 1 and 2 <= len(i.get("q", "").split()) <= 4]
    items.sort(key=lambda i: i.get("rank", 9))
    return [i["q"] for i in items if i["q"] not in ROOTS][:n]


def near_topic(q):
    """Which of our topics a discovered search belongs to, if any (whole words, ignoring common words)."""
    ws, best, top = set(words(q)), "", (0, 0)
    for t, seeds in SEEDS.items():
        for s in seeds + ALIASES.get(t, []):
            sw = [w for w in words(s) if w not in COMMON]
            hit = sum(1 for w in sw if w in ws)
            score = (hit / len(sw) if sw else 0, hit)   # the seed phrase most fully present wins, then the one with more words matched
            if hit and score > top:
                best, top = t, score
    return best


def suggest(q, src):
    if src == "google":
        url = f"https://suggestqueries.google.com/complete/search?client=firefox&hl=hi&gl=IN&q={quote(q)}"
    else:
        url = f"https://suggestqueries.google.com/complete/search?client=youtube&ds=yt&hl=hi&gl=IN&q={quote(q)}"
    text = get(url, tries=2)
    if not text:
        return None
    try:
        if src == "google":
            return json.loads(text)[1]
        t = text.strip()
        return [s[0] for s in json.loads(t[t.find("(") + 1:t.rfind(")")])[1]]
    except Exception:
        return None



# ---------------- own Instagram account (official API) ----------------
IG = "https://graph.instagram.com/v23.0"


def ig_get(path, token, **params):
    """Return (json, error_message). The token is never printed: errors show Meta's message only."""
    try:
        r = requests.get(f"{IG}/{path}", params=dict(params, access_token=token), timeout=25)
        data = r.json()
    except Exception as exc:
        return None, type(exc).__name__
    if r.status_code != 200 or "error" in data:
        return None, (data.get("error", {}).get("message") or f"HTTP {r.status_code}")
    return data, None


def metric_values(data):
    out = {}
    for m in (data or {}).get("data", []):
        v = m.get("values")
        out[m["name"]] = (v[0].get("value") if v else None) if v is not None else (m.get("total_value", {}) or {}).get("value")
    return out


def ist_day(ts):
    """Instagram timestamps are UTC ('2026-10-13T20:00:00+0000'); a post made late at night in India belongs to the next day."""
    try:
        return dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S%z").astimezone(IST).date().isoformat()
    except (TypeError, ValueError):
        return (ts or "")[:10]

def fetch_instagram(token, days=90):
    """Own account snapshot plus per-post insights. Unavailable metrics come back as None, never 0."""
    me, err = ig_get("me", token, fields="user_id,username,followers_count,media_count,account_type")
    if err:
        return None, "profile: " + err
    handle = "@" + (me.get("username") or "")
    cutoff = (dt.datetime.now(IST) - dt.timedelta(days=days)).date().isoformat()
    posts, url_params, notes = [], {"fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count", "limit": 50}, []
    path = "me/media"
    for _ in range(4):  # up to 200 recent posts
        page, err = ig_get(path, token, **url_params)
        if err:
            notes.append("media: " + err)
            break
        for m in page.get("data", []):
            if ist_day(m.get("timestamp", "")) < cutoff:
                page["paging"] = {}
                break
            posts.append(m)
        nxt = (page.get("paging") or {}).get("next")
        if not nxt:
            break
        # follow paging by cursor so the token is not copied out of Meta's URL
        cur = ((page.get("paging") or {}).get("cursors") or {}).get("after")
        if not cur:
            break
        url_params = dict(url_params, after=cur)
    docs = []
    core = {"REELS": "reach,views,likes,comments,shares,saved,total_interactions", "FEED": "reach,views,likes,comments,shares,saved,total_interactions"}
    for m in posts:
        ptype = m.get("media_product_type", "FEED")
        fmt = "reel" if ptype == "REELS" else "carousel" if m.get("media_type") == "CAROUSEL_ALBUM" else "post"
        if ptype == "STORY":
            continue
        ins, ierr = ig_get(f"{m['id']}/insights", token, metric=core.get(ptype, core["FEED"]))
        vals = metric_values(ins)
        if ierr and fmt != "carousel":
            notes.append(f"insights {m['id'][-6:]}: {ierr}")
        extra = {}
        if ptype == "REELS":  # estimated or in-development metrics are requested separately so one failure cannot hide the rest
            for name in ("ig_reels_avg_watch_time", "ig_reels_video_view_total_time", "reels_skip_rate"):
                d, e = ig_get(f"{m['id']}/insights", token, metric=name)
                if not e:
                    extra.update(metric_values(d))
        cap = m.get("caption") or ""
        docs.append({"id": "ig-" + m["id"], "account": handle, "own": True, "source": "api", "mediaId": m["id"], "url": m.get("permalink", ""),
                     "format": fmt, "postedAt": ist_day(m.get("timestamp", "")),
                     "views": vals.get("views"), "reach": vals.get("reach"),
                     "likes": vals.get("likes", m.get("like_count")), "comments": vals.get("comments", m.get("comments_count")),
                     "shares": vals.get("shares"), "saves": vals.get("saved"), "interactions": vals.get("total_interactions"),
                     "avgWatchSec": (extra.get("ig_reels_avg_watch_time") / 1000.0) if extra.get("ig_reels_avg_watch_time") else None,
                     "totalWatchSec": (extra.get("ig_reels_video_view_total_time") / 1000.0) if extra.get("ig_reels_video_view_total_time") else None,
                     "skipRate": extra.get("reels_skip_rate"),
                     "caption": cap[:1500], "hook": cap.strip().split("\n")[0][:140],
                     "hashtags": re.findall(r"#[^\s#,.!?;:()]+", cap)[:15], "fetchedAt": TODAY})
        time.sleep(0.2)
    # account level: reach split by follower vs non-follower over the last 28 days
    since = int((dt.datetime.now(IST) - dt.timedelta(days=28)).timestamp())
    acct = {"username": me.get("username"), "followers": me.get("followers_count"), "mediaCount": me.get("media_count"), "type": me.get("account_type"), "fetched": TODAY}
    d, e = ig_get("me/insights", token, metric="reach", period="day", metric_type="total_value", breakdown="follow_type", since=since)
    if e:
        notes.append("reach split: " + e)
    else:
        for m in d.get("data", []):
            for br in (m.get("total_value", {}).get("breakdowns") or []):
                for r in br.get("results", []):
                    acct.setdefault("reach28", {})[(r.get("dimension_values") or ["?"])[0].lower()] = r.get("value")
    d, e = ig_get("me/insights", token, metric="follows_and_unfollows", period="day", metric_type="total_value", breakdown="follow_type", since=since)
    if not e:
        for m in d.get("data", []):
            for br in (m.get("total_value", {}).get("breakdowns") or []):
                for r in br.get("results", []):
                    acct.setdefault("follows28", {})[(r.get("dimension_values") or ["?"])[0].lower()] = r.get("value")
    d, e = ig_get("me/insights", token, metric="follower_demographics", period="lifetime", metric_type="total_value", breakdown="city", timeframe="this_month")
    if not e:
        for m in d.get("data", []):
            for br in (m.get("total_value", {}).get("breakdowns") or []):
                acct["cities"] = [{"city": (r.get("dimension_values") or ["?"])[0], "n": r.get("value")} for r in br.get("results", [])[:10]]
    return {"account": acct, "posts": docs, "notes": notes[:10]}, None


def refresh_ig_token(token):
    try:
        r = requests.get("https://graph.instagram.com/refresh_access_token", params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=25)
        data = r.json()
    except Exception as exc:
        return None, type(exc).__name__
    if r.status_code != 200 or "error" in data:
        return None, (data.get("error", {}).get("message") or f"HTTP {r.status_code}")
    return data, None


def carry_evidence(clusters, prev_path):
    """A refresh that does not measure YouTube (it was measured in the last day) keeps the last numbers: each new group
    takes the evidence of the stored group with the same topic and main search. Returns how many groups got some."""
    try:
        old = {(p.get("topic"), c.get("primary")): c.get("evidence") for p in json.load(open(prev_path, encoding="utf-8")).get("clusters", [])
               for c in p.get("clusters", []) if c.get("evidence")}
    except (OSError, ValueError):
        return 0
    n = 0
    for p in clusters:
        for c in p.get("clusters", []):
            ev = old.get((p.get("topic"), c.get("primary")))
            if ev and not c.get("evidence"):
                c["evidence"] = ev; n += 1
    return n


def load_prev(path):
    prev = {}
    if not path or not os.path.exists(path):
        return prev
    if os.path.isdir(path):
        for f in os.listdir(path):
            if f.endswith(".json"):
                d = json.load(open(os.path.join(path, f), encoding="utf-8"))
                prev[d.get("topic", f[:-5])] = d
    else:
        for d in json.load(open(path, encoding="utf-8")).get("queries", []):
            prev[d["topic"]] = d
    return prev


def fetch_queries(prev, news=()):
    jobs = [(t, s, ex, src) for t, seeds in SEEDS.items() for s in seeds for ex in EXPAND for src in ("google", "youtube")]
    from_news, from_last = news_terms(news), snowball(prev.get("discovered"))
    disc = [(r, " " + l) for r in ROOTS for l in [""] + LETTERS] + [(w, e) for w in from_news + from_last for e in QEXP]
    jobs += [("discovered", s, ex, src) for s, ex in disc for src in ("google", "youtube")]
    topics = dict(SEEDS, discovered=ROOTS + from_news + from_last)
    def run(j):
        return j, suggest(j[1] + j[2], j[3])
    found, failures = {t: {} for t in topics}, 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        for (t, s, e, src), res in ex.map(run, jobs):
            if res is None:
                failures += 1
                continue
            for rank, q in enumerate(res, 1):
                q = norm(q)
                if q and not junk_query(q, t):
                    d = found[t].setdefault(q, {"q": q, "src": [], "rank": rank})
                    if src not in d["src"]:
                        d["src"].append(src)
                    d["rank"] = min(d["rank"], rank)
    docs = []
    for t, seeds in topics.items():
        old = {i["q"]: i for i in prev.get(t, {}).get("items", [])}
        items = []
        for q, d in found[t].items():
            o = old.get(q, {})
            items.append({"q": q, "kind": "question" if is_question(q) else "search", "src": d["src"], "rank": d["rank"],
                          "first": o.get("first", TODAY), "last": TODAY, "days": o.get("days", 0) + (0 if o.get("last") == TODAY else 1)})
            if t == "discovered":
                items[-1]["near"] = near_topic(q)
        for q, o in old.items():
            if q not in found[t] and not junk_query(q, t):   # also clears ones kept from earlier runs
                items.append(o)
        items.sort(key=lambda x: (-len(x["src"]), x["rank"]))
        doc = {"topic": t, "seeds": seeds, "updated": TODAY, "items": items[:220]}
        if t == "discovered":
            doc["from"] = {"roots": ROOTS, "news": from_news, "last_run": from_last}
        docs.append(doc)
    return docs, failures, len(jobs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=".")
    ap.add_argument("--prev")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--ig", action="store_true")
    ap.add_argument("--skill-clusters", default="", help="folder of saved SearchFit skill clusters (data/skill_clusters); falls back to cluster.py word rules")
    ap.add_argument("--yt", action="store_true", help="add measured YouTube evidence to clusters (YOUTUBE_API_KEY in env)")
    ap.add_argument("--yt-max", type=int, default=25)
    ap.add_argument("--ig-refresh-token", action="store_true")
    a = ap.parse_args()
    token = os.environ.get("IG_ACCESS_TOKEN", "")
    if a.ig_refresh_token:
        if not token:
            sys.exit("Set IG_ACCESS_TOKEN first.")
        data, err = refresh_ig_token(token)
        if err:
            sys.exit("Could not refresh the token: " + err)
        with open("ig_token.txt", "w") as f:
            f.write(data["access_token"])
        os.chmod("ig_token.txt", 0o600)
        sys.exit(f"Token refreshed, valid {data.get('expires_in', 0) // 86400} more days. Saved to ig_token.txt. Use it as IG_ACCESS_TOKEN from now on.")
    t0 = time.time()
    news, nfail = fetch_news()
    print(f"news: {len(news)} MP items ({nfail} feeds failed)")
    queries, qfail, qjobs = [], 0, 0
    if not a.quick:
        queries, qfail, qjobs = fetch_queries(load_prev(a.prev), news)
        print(f"searches: {sum(len(d['items']) for d in queries)} queries, {qfail} of {qjobs} requests failed")
    clusters = (skill_clusters.build_clusters(queries, a.skill_clusters) if a.skill_clusters else cluster.build_clusters(queries)) if queries else []
    if clusters:
        print(f"clusters: {sum(len(p['clusters']) for p in clusters)} intent clusters across {len(clusters)} topics")
    own = None
    if a.ig:
        if not token:
            print("instagram: skipped, IG_ACCESS_TOKEN is not set")
        else:
            own, err = fetch_instagram(token)
            if err:
                print("instagram: failed,", err)
                own = None
            else:
                print(f"instagram: {len(own['posts'])} posts, followers {own['account'].get('followers')}" + (f", notes: {len(own['notes'])}" if own["notes"] else ""))
                for n in own["notes"][:5]:
                    print("   ", n)
    notes = f"{len(news)} news, {sum(len(d['items']) for d in queries)} queries"
    status = "ok" if not (nfail or qfail) else "partial"
    if a.yt and clusters:
        d, f = yt_evidence.attach(clusters, max_clusters=a.yt_max)
        print(f"youtube evidence: {d} clusters measured, {f} skipped")
    elif clusters and a.prev and os.path.isfile(a.prev):
        print(f"youtube evidence: {carry_evidence(clusters, a.prev)} clusters kept from the last measurement")
    out = {"generated": dt.datetime.now(IST).isoformat(timespec="minutes"), "date": TODAY, "news": news, "queries": queries, "clusters": clusters,
           "own": own, "run": {"at": TODAY, "status": status, "notes": notes + (f", {len(own['posts'])} own posts" if own else "") + f" in {int(time.time() - t0)}s"}}
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, f"refresh_{TODAY}.json")
    json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    print("wrote", path, f"({os.path.getsize(path)//1024} KB)")


if __name__ == "__main__":
    main()

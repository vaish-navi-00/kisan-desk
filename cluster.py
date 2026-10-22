"""Keyword clustering for Kisan Desk, following the SearchFit SEO "keyword-clustering" method:
clean and de-duplicate -> group by topic pillar -> group by search-intent modifier -> pick a primary keyword
-> map each cluster to a content format. Stdlib only, deterministic, no network.

Input : the per-topic query documents from refresh.py ({topic, seeds, items:[{q, src, rank, ...}]}).
Output: one document per pillar: {topic, label_en, label_hi, clusters:[{id, label_en, label_hi, intent, funnel,
        format, primary, support, n, demand}], kept, dropped}.
Clusters are a reading aid built from autocomplete text. They are not search volumes."""
import os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textmatch as TM  # whole-word Hindi/English matching (stdlib only)

PILLARS = {
    "bhavantar": ("Bhavantar scheme", "भावांतर योजना"),
    "msp-procure": ("MSP procurement and e-Uparjan", "एमएसपी खरीदी और ई-उपार्जन"),
    "pm-kisan": ("PM-Kisan", "पीएम किसान"),
    "mandi-price": ("Mandi prices", "मंडी भाव"),
    "crop-insurance": ("Crop insurance", "फसल बीमा"),
    "soybean": ("Soybean farming", "सोयाबीन खेती"),
    "wheat-rabi": ("Wheat and rabi sowing", "गेहूं और रबी बुवाई"),
    "fertiliser": ("Fertiliser (DAP, urea)", "खाद (डीएपी, यूरिया)"),
    "irrigation-subsidy": ("Irrigation and machinery subsidy", "सिंचाई और यंत्र अनुदान"),
    "kisan-portal": ("MP Kisan portal and land records", "एमपी किसान पोर्टल और भूलेख"),
    "discovered": ("Discovered searches (outside our topics)", "नई खोजें (हमारे विषयों से बाहर)"),
}

# Ordered rules: the first match wins. (id, English, Hindi, intent, funnel, content format, regex)
RULES = [
    ("helpline", "Helpline and contact", "हेल्पलाइन और संपर्क", "navigational", "BOFU", "post",
     r"हेल्पलाइन|टोल फ्री|helpline|toll free|\bnumber\b|नंबर"),
    ("shortage", "Shortage and availability", "कमी और उपलब्धता", "informational", "MOFU", "reel",
     r"नहीं मिल|नहीं मिलती|कमी|क्यों नहीं|बंद है|कहां मिलेगा|कहाँ मिलेगा|kahan se|kaha se|kyon band|उपलब्ध"),
    ("status", "Check status or list", "स्टेटस या लिस्ट देखें", "transactional", "BOFU", "reel",
     r"चेक|स्टेटस|status|लिस्ट|\blist\b|सूची|देखें|निकाल|check|पॉलिसी नंबर"),
    ("money", "When will the money come", "पैसा कब आएगा", "informational", "BOFU", "reel",
     r"किस्त|पैसा|पैसे|राशि|मुआवजा|कब आएगा|कब आएगी|कब मिलेगा|कब मिलेगी|कब डालेगा|कब डालेगी|कब तक आएगा|kitna paisa|kab milega"),
    ("deadline", "Dates and deadlines", "तारीख और अंतिम तिथि", "informational", "BOFU", "post",
     r"अंतिम तारीख|अंतिम दिनांक|antim|last date|कब तक|कब से|कब है|कब शुरू|कब खुलेगा|कब होगी|कब चलेगी|kab se"),
    ("apply", "Register or apply", "पंजीयन या आवेदन", "transactional", "BOFU", "carousel",
     r"पंजीयन|पंजीकरण|आवेदन|apply|registration|panjiyan|फॉर्म|\bform\b|aavedan|login|लॉगिन|ऑनलाइन|online|केवाईसी|kyc|बुक"),
    ("price", "Prices and rates", "भाव और रेट", "informational", "MOFU", "post",
     r"भाव(?!ांतर)|रेट|\brate\b|bhav(?!antar)|दाम|कीमत|कितने की|कितना है|price"),
    ("timing", "Right time to sow or apply", "सही समय", "informational", "MOFU", "carousel",
     r"सही समय|कब बोया|कब करें|कब डालें|कब से शुरू करें|बुवाई का समय|बुवाई कब|buvai|कब बोएं|कब बोते|कब dale"),
    ("disease", "Disease and pests", "रोग और कीट", "informational", "MOFU", "reel",
     r"रोग|कीट|इल्ली|मोजेक|बीमारी|दवा"),
    ("machine", "Machines and equipment", "मशीन और यंत्र", "commercial", "MOFU", "post",
     r"मशीन|यंत्र|रीपर|ट्रैक्टर|वीडर|ड्रिप सिस्टम|प्रोजेक्ट"),
    ("variety", "Varieties and seed", "किस्म और बीज", "commercial", "MOFU", "carousel",
     r"किस्म|किस्में|बीज|वैरायटी"),
    ("what", "What it is and benefits", "क्या है और फायदे", "informational", "TOFU", "carousel",
     r"क्या है|क्या होता|क्या होती|kya hai|जानकारी|फायदे|नुकसान|काम करता|पहचान|योजना क्या"),
    ("how", "How to do it", "कैसे करें", "informational", "MOFU", "reel",
     r"कैसे|kaise|तरीका|विधि|कौन सा|खेती"),
]
GENERAL = ("general", "Broad searches", "सामान्य खोज", "navigational", "TOFU", "post")

# Searches that are not about farming in MP. Whole words, so "खाना" (food) is junk but "कारखाना" (factory) is not.
# Not here on purpose: "बनाते" (जैविक खाद कैसे बनाते हैं is a farm search) and "कोटा" (also means a fertiliser quota).
JUNK_WORDS = TM.compile_words([
    "mp3", "गाना", "गाने", "मूवी", "सॉन्ग", "song", "पिक्चर", "कबड्डी", "कबूतर", "कैसेट", "कहानी", "नंबर वन", "लिस्टर", "आवेदनाथ",
    "आजा", "आजचा", "आजचे", "कबाब", "रेसिपी", "खाएं", "खाना", "प्रोटीन", "protein", "kyu nahi khana", "सीतापुर",
    "मैनपुरी", "राजस्थान", "rajasthan", "gujarat", "गुजरात", "उत्तर प्रदेश", "यूपी", "delhi", "दिल्ली", "maharashtra",
    "महाराष्ट्र", "bihar", "बिहार", "हरियाणा", "पंजाब", "प्रतापगढ़", "क्योंकि", "आवेदना", "न्यूज़", "ताजा खबर", "समाचार",
    "आज का न्यूज़", "नंबरी", "karnataka", "कर्नाटक", "birsa", "भामाशाह"])
# Kitchen and shopping words that are junk only when nothing in the search is about farming ("सब्जी रेसिपी" is junk,
# "सब्जी की खेती" is not; "फ्री बिजली किसान" is a farm search).
KITCHEN_WORDS = TM.compile_words(["सब्जी", "मसाला", "फ्री", "free"])
FARM_WORDS = TM.compile_words(["खेती", "किसान", "फसल", "बुवाई", "बीज", "खाद", "मंडी", "सिंचाई", "बिजली", "योजना", "kheti", "kisan",
                               "farming", "farmer", "crop", "seed"])
JUNK_PATTERNS = re.compile(r"नंबर\s?\d|\d+\s?नंबर")


def _junk(q):
    if JUNK_WORDS.search(q) or JUNK_PATTERNS.search(q):
        return True
    return bool(KITCHEN_WORDS.search(q)) and not FARM_WORDS.search(q)


MONEY_TOPICS = {"bhavantar", "pm-kisan", "crop-insurance", "kisan-portal", "msp-procure", "irrigation-subsidy"}
NUM = re.compile(r"\d{3,}")
# Real short words that can end a search; other 1-2 letter endings are cut-off autocomplete ("किसान क").
OK_TAIL = {"है", "हैं", "हो", "का", "की", "के", "कब", "तक", "से", "को", "ने", "पर", "में", "ही", "भी", "जी", "दो", "या", "व"}
STOP = {"का", "की", "के", "में", "से", "को", "है", "हैं", "kya", "ka", "ki", "ke", "me", "mein", "mp", "एमपी", "मध्य", "प्रदेश", "मध्यप्रदेश"}
DEV = re.compile(r"[ऀ-ॿ]")


def _norm(q):
    q = TM.norm(q)
    q = re.sub(r"[^\w\sऀ-ॿ]", " ", q.lower())
    q = q.replace("soyabean", "soybean").replace("gehu", "गेहूं")
    return " ".join(q.split())


def _key(q):
    return " ".join(sorted(t for t in _norm(q).split() if t not in STOP))


def _truncated(q):
    t = _norm(q).split()
    if not t:
        return True
    last = t[-1]
    return bool(DEV.search(last)) and len(last) <= 2 and last not in OK_TAIL


def _weight(it):
    both = 2.0 if len(it.get("src", [])) > 1 else 1.0
    return both / (1 + 0.1 * max(0, int(it.get("rank", 5)) - 1))


RULE_RX = {r[0]: TM.word_start(r[6]) for r in RULES}   # word start: "भाव" not in "प्रभाव", "रोग" not in "आरोग्य"
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def classify(q, topic=""):
    for rid, en, hi, intent, funnel, fmt, rx in RULES:
        if RULE_RX[rid].search(q):
            if rid == "money" and topic not in MONEY_TOPICS and topic != "discovered":  # "when will it come" only makes sense for payments
                return None if topic != "fertiliser" else next(r[:6] for r in RULES if r[0] == "shortage")
            return rid, en, hi, intent, funnel, fmt
    return GENERAL


def cluster_topic(doc):
    seen, kept, dropped = {}, [], 0
    seeds = [_norm(s) for s in doc.get("seeds", [])]
    for it in doc.get("items", []):
        q = " ".join(TM.norm(it.get("q", "")).split())
        years_ok = all(re.fullmatch(r"20[2-3]\d", n.translate(DEV_DIGITS)) for n in NUM.findall(q))   # "२०२६" is a year too
        if not q or _junk(q) or _truncated(q) or not years_ok:
            dropped += 1
            continue
        k = _key(q)
        if k in seen:  # near-duplicate: keep the stronger one
            if _weight(it) > _weight(seen[k]):
                seen[k] = it
            dropped += 1
            continue
        seen[k] = it
    kept, groups = [], {}
    for it in seen.values():
        c = classify(it["q"], doc["topic"])
        if c is None:
            dropped += 1
            continue
        kept.append(it)   # counted once: kept + dropped = items in
        rid, en, hi, intent, funnel, fmt = c
        g = groups.setdefault(rid, {"id": rid, "label_en": en, "label_hi": hi, "intent": intent, "funnel": funnel,
                                    "format": fmt, "items": []})
        g["items"].append(it)
    CROPS = [("soybean", "Soybean", "सोयाबीन", r"सोयाबीन|soybean|soyabean"), ("wheat", "Wheat", "गेहूं", r"गेहूं|gehu|wheat"),
             ("gram", "Gram (chana)", "चना", r"चना|chana|gram"), ("other", "Other crops and places", "अन्य फसल और मंडी", r".")]
    if doc["topic"] == "mandi-price" and "price" in groups and len(groups["price"]["items"]) > 25:
        base = groups.pop("price")  # SearchFit rule: split oversized clusters (here by crop)
        for cid, en, hi, rx in CROPS:
            part = [i for i in base["items"] if TM.word_start(rx).search(i["q"])]   # "चना" not in "सूचना"
            base["items"] = [i for i in base["items"] if i not in part]
            if part:
                groups["price-" + cid] = dict(base, id="price-" + cid, label_en=("Other mandi prices" if cid == "other" else en + " mandi prices"), label_hi=hi + (" भाव" if cid == "other" else " मंडी भाव"), items=part)
    gen = groups.setdefault("general", {"id": "general", "label_en": GENERAL[1], "label_hi": GENERAL[2], "intent": GENERAL[3],
                                        "funnel": GENERAL[4], "format": GENERAL[5], "items": []})
    for rid in [k for k, g in groups.items() if k != "general" and len(g["items"]) < 3]:
        gen["items"].extend(groups.pop(rid)["items"])  # SearchFit rule: a cluster needs 3+ keywords, else merge
    if not gen["items"]:
        groups.pop("general")
    clusters = []
    for g in groups.values():
        items = sorted(g.pop("items"), key=lambda x: -_weight(x))
        g["primary"] = items[0]["q"]
        g["support"] = [i["q"] for i in items[1:12]]
        g["n"] = len(items)
        g["demand"] = round(sum(_weight(i) for i in items), 1)
        g["both"] = sum(1 for i in items if len(i.get("src", [])) > 1)
        clusters.append(g)
    clusters.sort(key=lambda c: (c["id"] == "general", -c["demand"]))  # broad searches last: the specific intents are the actionable ones
    en, hi = PILLARS.get(doc["topic"], (doc["topic"], doc["topic"]))
    return {"topic": doc["topic"], "label_en": en, "label_hi": hi, "updated": doc.get("updated", ""),
            "kept": len(kept), "dropped": dropped, "clusters": clusters}


def build_clusters(query_docs):
    out = [cluster_topic(d) for d in query_docs]
    top = max([c["demand"] for p in out for c in p["clusters"]] or [1])
    for p in out:  # 0-100 demand relative to the biggest cluster, so cards are comparable
        for c in p["clusters"]:
            c["demand100"] = round(c["demand"] / top * 100)
            c["format"] = ""  # formats are not guessed from wording; the page shows measured evidence instead (yt_evidence.py)
    return out

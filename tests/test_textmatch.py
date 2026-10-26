# Whole-word matching: keywords no longer match inside other words (धान/प्रधानमंत्री, बीज/बीजेपी, rate/corporate).
import os, sys, json, tempfile, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import refresh as R, cluster as C

# whole words with endings: not farming / farming
AGRI_RX = R.TM.compile_words(["किसान", "फसल", "धान", "चना", "farmer", "fertili*"])
for t in ["प्रधानमंत्री मोदी का भोपाल दौरा", "परीक्षा की सूचना जारी", "विधानसभा सत्र", "राजधानी में जाम"]:
    assert not R.TM.has(AGRI_RX, t), t
for t in ["किसानों को राहत", "धान खरीदी शुरू", "चना बुवाई", "farmers protest", "fertilizer shortage", "फसलें खराब"]:
    assert R.TM.has(AGRI_RX, t), t

# news tags
tags = {"भोपाल में बीजेपी की बैठक": "not-farm", "corporate office in Indore": "not-farm", "Indore train services resume": "not-farm",
        "आयुष्मान आरोग्य मंदिर भोपाल": "not-farm", "प्रभाव बढ़ा": "not-farm", "adapt to change": "not-farm",
        "PM Fasal Bima Yojana: Madhya Pradesh farmers get over ₹317 crore in crop insurance claims": "scheme",
        "धार-झाबुआ में नर्मदा माइक्रो उद्वहन सिंचाई परियोजना का लोकार्पण": "water", "नर्मदापुरम में पराली जलाने पर कार्रवाई": "farming",
        "MP Targets 11 Lakh Tonnes Fish Production": "livestock", "मंदसौर में दो बाइकों की टक्कर: किसान की मौत": "farm",
        "MP Board Exam 2027: New Question Paper Pattern": "not-farm", "Major Administrative Reshuffle: 23 IAS Officers": "not-farm",
        "धान की खरीदी शुरू": "procurement", "Madhya Pradesh Bans Paraquat Pesticide": "inputs",
        "बीज वितरण शुरू": "inputs", "मंडियों में भाव गिरे": "market", "rates fall in Indore": "market", "बारिश से नुकसान": "weather",
        "किसानों को डीएपी नहीं मिला": "inputs", "योजनाओं का लाभ": "scheme", "सोयाबीन में इल्ली का प्रकोप": "pest"}
bad = {t: (R.tag_of(t), want) for t, want in tags.items() if R.tag_of(t) != want}
assert not bad, bad

# MP filter: ordinary-word uses and other states
for t in ["किसानों की आय दो गुना होगी: पंजाब", "Kerala MP Shashi Tharoor visits farm", "BJP MP meets farmers in Delhi",
          "हरियाणा भावांतर भरपाई योजना", "धारा 144 लागू"]:
    assert not R.is_mp(t), t
for t in ["गुना में खाद की कमी", "MP farmers get payment", "भावांतर योजना में पंजीयन", "छिंदवाड़ा में बारिश",
          "टीकमग\u095D मंडी", "इंदौर​ मंडी भाव"]:
    assert R.is_mp(t), t

# dedupe key keeps vowel signs; nukta spellings share a key
assert R.news_key("सोयाबीन का भाव गिरा") != R.news_key("सोयाबीन की भाव गिरी")
assert R.news_key("छिंदवाड़ा में बारिश") == R.news_key("छिंदवाड़ा में बारिश")

# question words
assert R.is_question("सोयाबीन कब बोएं") and R.is_question("dap?") and not R.is_question("कबड्डी मैच") and not R.is_question("कबाड़ बाजार")

# clustering: real searches kept, junk still dropped
for q in ["सोयाबीन की बुवाई कब", "पीएम किसान किस्त कब", "भावांतर पंजीयन कब तक", "जैविक खाद कैसे बनाते हैं", "यूरिया खाद कारखाना", "डीएपी खाद कोटा"]:
    assert not C._junk(q) and not C._truncated(q), q
for q in ["किसान गाना mp3", "खाना कैसे बनाएं", "राजस्थान मंडी भाव"]:
    assert C._junk(q), q
assert C._truncated("किसान क") and C._truncated("सोयाबीन भा")
assert C.classify("सोयाबीन मॉडल रेट", "mandi-price")[0] == "price"
assert C.classify("पीएम किसान किस्त कब आएगी", "discovered")[0] == "money"
assert C.classify("गेहूं कब बोएं पैसा", "wheat") is None                  # "when does money come" still off outside payment topics
assert C.classify("आरोग्य योजना", "pm-kisan")[0] != "disease"
doc = {"topic": "mandi-price", "seeds": [], "items": [{"q": q, "src": ["google"], "rank": 1} for q in
       ["सोयाबीन मॉडल रेट", "गेहूं मॉडल रेट", "चना मॉडल रेट", "सोयाबीन भाव २०२६", "किसान गाना", "मक्का भाव 1999"]]}
out = C.cluster_topic(doc)
assert out["kept"] + out["dropped"] == 6 and out["kept"] == 4, out   # counted once each; २०२६ is a valid year, 1999 is not
assert sum(c["n"] for c in out["clusters"]) == 4

# importer: a headline already stored keeps its old id when refresh.py's id changes
tmp = tempfile.mkdtemp(); os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"))
sys.path.insert(0, str(ROOT / "server"))
import store, importer
store.init()
store.put("news", "2026-10-14-oldid", {"title": "धार में चना बुवाई", "date": "2026-10-14"})
importer.import_data({"news": [{"id": "2026-10-14-newid", "title": "धार  में चना बुवाई", "date": "2026-10-14"}], "queries": []})
assert [d["id"] for d in store.all_docs("news")] == ["2026-10-14-oldid"]
# kitchen words are junk only without a farm word; tags follow the first topic word; Hindi digits dedupe
assert not C._junk("सब्जी की खेती") and C._junk("सब्जी रेसिपी") and not C._junk("फ्री बिजली किसान") and not C._junk("pm kisan sign up")
assert R.tag_of("ओलावृष्टि से फसल खराब") == "weather" and R.tag_of("फर्टिलाइजर की कमी") == "inputs"
assert R.tag_of("मंडी में भाव गिरे, योजना का लाभ नहीं") == "market" and R.tag_of("योजना में बदलाव, मंडी बंद") == "scheme"
assert R.news_key("सोयाबीन 4000 रु.") == R.news_key("सोयाबीन ४००० रु.")
print("textmatch ok")

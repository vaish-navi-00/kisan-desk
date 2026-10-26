# Discovered searches: starting points come from roots, today's headlines and the last run, not only from our topic list. Offline (fake autocomplete).
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import refresh as R
news = [{"title": t} for t in ["पराली जलाने के मामले बढ़े", "पराली पर सख्ती", "नर्मदापुरम में पराली जागरूकता", "मौसम बदलेगा, बारिश", "यूरिया की कीमत घटी"]]
assert R.news_terms(news) == ["पराली"], R.news_terms(news)          # in 3+ headlines; यूरिया is already a seed word, मौसम only once
prev = {"discovered": {"items": [{"q": "किसान क्रेडिट कार्ड", "kind": "search", "src": ["google", "youtube"], "rank": 1},
                                 {"q": "किसान कब", "kind": "question", "src": ["google", "youtube"], "rank": 1},
                                 {"q": "खेती बाड़ी", "kind": "search", "src": ["google"], "rank": 1}]}}
assert R.snowball(prev["discovered"]) == ["किसान क्रेडिट कार्ड"]
assert R.near_topic("सोयाबीन में पीला मोज़ेक रोग") == "soybean" and R.near_topic("सोयाबीन का भाव आज") == "mandi-price" and R.near_topic("किसान क्रेडिट कार्ड कैसे बनवाएं") == ""
asked = []
def fake(q, src):
    asked.append(q)
    return [q.strip() + " कैसे करें", "किसान क्रेडिट कार्ड कैसे बनवाएं"] if q.startswith(("किसान", "पराली")) else []
R.suggest = fake
docs, fails, n = R.fetch_queries(prev, news)
d = [x for x in docs if x["topic"] == "discovered"][0]
assert d["from"] == {"roots": R.ROOTS, "news": ["पराली"], "last_run": ["किसान क्रेडिट कार्ड"]}
assert "किसान क" in asked and "पराली कैसे" in asked and "किसान क्रेडिट कार्ड कब" in asked
kcc = [i for i in d["items"] if i["q"] == "किसान क्रेडिट कार्ड कैसे बनवाएं"][0]
assert kcc["kind"] == "question" and kcc["near"] == "" and kcc["src"] == ["google", "youtube"]
assert R.near_topic("किसान सम्मान निधि की किस्त") == "pm-kisan"
assert R.news_terms([{"title": "इंदौर में मौसम अलर्ट"}] * 3) == []                           # places and too-general words are not starting points
assert R.news_terms([{"title": "इंदौर में नरवाई जलाने पर रोक"}] * 3) == ["नरवाई"]
R.suggest = lambda q, src: ["किसान चटनी", "किसान आईडी कैसे बनाएं"]
assert [i["q"] for i in [x for x in R.fetch_queries({}, [])[0] if x["topic"] == "discovered"][0]["items"]] == ["किसान आईडी कैसे बनाएं"]
# verb forms in headlines are not starting points, and festival searches are dropped (also ones kept from earlier runs)
assert R.news_terms([{"title": "पंजीयन करवा लें"}, {"title": "भावांतर में पंजीयन करवा सकते हैं"}, {"title": "जल्दी करवा लें पंजीयन"}]) == []
R.suggest = lambda q, src: ["करवा चौथ कब है", "करवा कैसे सजाएं", "सोयाबीन का भाव क्या है", "किसान आईडी कैसे बनाएं"]
old = {"discovered": {"items": [{"q": "करवा कब है", "kind": "question", "src": ["google"], "rank": 1}, {"q": "खेती कब करें", "kind": "question", "src": ["google"], "rank": 1}]}}
got = [i["q"] for i in [x for x in R.fetch_queries(old, [])[0] if x["topic"] == "discovered"][0]["items"]]
assert "करवा चौथ कब है" not in got and "करवा कैसे सजाएं" not in got and "करवा कब है" not in got, got
assert "सोयाबीन का भाव क्या है" in got and "किसान आईडी कैसे बनाएं" in got and "खेती कब करें" in got, got
# junk in every topic: films, songs, stories, "नंबर वन", cut-off words, other states; real searches stay
for q in ["फसल बीमा क्लेम मूवी", "यूरिया खाद सॉन्ग", "गेहूं की किस्म कहानी", "डीएपी की कमी नंबर वन", "चना मंडी भाव नंबर 1",
          "भावांतर योजना कितना ह", "ई उपार्जन पंजीयन आज क", "यूपी भूलेख खसरा खतौनी कैसे निकाले", "drip irrigation subsidy in rajasthan",
          "fasal bima claim whatsapp number"]:
    assert R.junk_query(q, "crop-insurance"), q
for q in ["सोयाबीन मंडी भाव आज", "देवास मंडी सोयाबीन भाव आज", "पीएम किसान मोबाइल ऐप", "पीएम किसान की किस्त क्यों नहीं आई",
          "फसल बीमा स्टेटस", "फसल बीमा प्रीमियम दर", "पीएम किसान हेल्पलाइन नंबर", "भूलेख खसरा खतौनी कैसे देखें", "भोपाल भूलेख खसरा",
          "e uparjan panjiyan kaise kare", "मध्य प्रदेश में धान खरीदी कब से होगी"]:
    assert not R.junk_query(q, "kisan-portal"), q
assert R.junk_query("गांवों के नाम", "discovered") and not R.junk_query("भूलेख खसरा खतौनी", "discovered")
assert R.junk_query("डीएपी खाद mp3", "fertiliser") and R.junk_query("एमपी किसान पोर्टल mp3 song", "kisan-portal") and not R.junk_query("प्याज कब लगाना चाहिए", "discovered")
for q in ["खेती भजन", "घुमंतू खेती किसे कहते हैं", "उत्पादन फलन क्या है", "बारिश कैसे होती है", "कृषि class 10 notes"]:
    assert R.junk_query(q, "discovered"), q
assert R.junk_query("बारिश क्या है", "discovered") and not R.junk_query("पराली प्रबंधन क्या है", "discovered") and not R.junk_query("भावांतर योजना क्या है", "bhavantar")
print("discovery ok:", n, "lookups,", len(d["items"]), "discovered items")

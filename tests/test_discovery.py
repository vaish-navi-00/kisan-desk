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
assert R.news_terms([{"title": "इंदौर में मौसम अलर्ट"}] * 3) == ["मौसम"]                       # places and filler words are not starting points
R.suggest = lambda q, src: ["किसान चटनी", "किसान आईडी कैसे बनाएं"]
assert [i["q"] for i in [x for x in R.fetch_queries({}, [])[0] if x["topic"] == "discovered"][0]["items"]] == ["किसान आईडी कैसे बनाएं"]
# verb forms in headlines are not starting points, and festival searches are dropped (also ones kept from earlier runs)
assert R.news_terms([{"title": "पंजीयन करवा लें"}, {"title": "भावांतर में पंजीयन करवा सकते हैं"}, {"title": "जल्दी करवा लें पंजीयन"}]) == []
R.suggest = lambda q, src: ["करवा चौथ कब है", "करवा कैसे सजाएं", "सोयाबीन का भाव क्या है", "किसान आईडी कैसे बनाएं"]
old = {"discovered": {"items": [{"q": "करवा कब है", "kind": "question", "src": ["google"], "rank": 1}, {"q": "खेती कब करें", "kind": "question", "src": ["google"], "rank": 1}]}}
got = [i["q"] for i in [x for x in R.fetch_queries(old, [])[0] if x["topic"] == "discovered"][0]["items"]]
assert "करवा चौथ कब है" not in got and "करवा कैसे सजाएं" not in got and "करवा कब है" not in got, got
assert "सोयाबीन का भाव क्या है" in got and "किसान आईडी कैसे बनाएं" in got and "खेती कब करें" in got, got
print("discovery ok:", n, "lookups,", len(d["items"]), "discovered items")

# Google results step: question choice, Apify output shape, and import into meta/serp. Offline (fake Apify response).
import json, os, sys, tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "jobs"))
import serp
docs = [{"topic": "fertiliser", "items": [{"q": "यूरिया खाद कब मिलेगा", "kind": "question", "src": ["google", "youtube"], "rank": 1},
                                          {"q": "डीएपी खाद क्या है", "kind": "question", "src": ["google", "youtube"], "rank": 3},
                                          {"q": "यूरिया कैसे बनता है", "kind": "question", "src": ["google", "youtube"], "rank": 5},
                                          {"q": "यूरिया रेट", "kind": "search", "src": ["google", "youtube"], "rank": 1},
                                          {"q": "डीएपी कब आएगा", "kind": "question", "src": ["google"], "rank": 1}]},
        {"topic": "discovered", "items": [{"q": "बारिश कब होगी", "kind": "question", "src": ["google", "youtube"], "rank": 1}]}]
assert serp.pick(docs) == [("यूरिया खाद कब मिलेगा", "fertiliser"), ("डीएपी खाद क्या है", "fertiliser")]
fake = [{"#error": False, "searchQuery": {"term": "यूरिया खाद कब मिलेगा"},
         "organicResults": [{"title": "a", "url": "https://www.abplive.com/x"}, {"title": "b", "url": "https://m.youtube.com/watch?v=1"}],
         "peopleAlsoAsk": [{"question": "यूरिया खाद कब डालना चाहिए?"}], "relatedQueries": []},
        {"#error": True, "searchQuery": {"term": "डीएपी खाद क्या है"}}]
it = serp.shape(fake, dict(serp.pick(docs)))
assert it == [{"q": "यूरिया खाद कब मिलेगा", "topic": "fertiliser", "organic": [{"title": "a", "url": "https://www.abplive.com/x", "domain": "abplive.com"},
              {"title": "b", "url": "https://m.youtube.com/watch?v=1", "domain": "m.youtube.com"}], "paa": ["यूरिया खाद कब डालना चाहिए?"], "related": [], "videos": 1}], it
# the importer keeps it as meta/serp
tmp = tempfile.mkdtemp(); os.environ["SQLITE_PATH"] = os.path.join(tmp, "t.db"); sys.path.insert(0, os.path.join(ROOT, "server"))
import store, importer
store.init()
importer.import_data({"news": [], "queries": [], "serp": {"date": "2026-10-15", "gl": "in", "hl": "hi", "device": "mobile", "items": it}})
assert store.get("meta", "serp")["items"][0]["organic"][0]["domain"] == "abplive.com"
print("serp ok")

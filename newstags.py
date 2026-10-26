"""Topic tags for MP farm news headlines. Shared by refresh.py (new headlines), jobs/jagat.py and the server, which re-tags
the stored headlines on every import so a change here reaches old news too. Standard library + textmatch only.

A headline gets the topic whose word appears first in it (on the same position the list order decides). A headline with
no topic word but a general farm word ("किसान", "farmer", "कृषि") is "farm"; one with neither is "not-farm" (MP news that
the search brought in but that is not about farming, such as officer transfers or exam notices). Words match whole words
with common endings ("किसान" also matches "किसानों"); a word ending in * is a prefix."""
import re
import textmatch as TM

TAGS = [
    ("procurement", ["खरीदी", "उपार्जन", "एमएसपी", "msp", "procurement", "पंजीयन", "समर्थन मूल्य"]),
    ("scheme", ["योजना", "yojana", "भावांतर", "bhavantar", "सब्सिडी", "अनुदान", "सम्मान निधि", "scheme*", "subsidy", "subsidies",
                "लाभार्थी", "beneficiar*", "फसल बीमा", "fasal bima", "pmfby", "crop insurance", "बीमा", "insurance", "पीएम किसान",
                "pm kisan", "pm-kisan", "किस्त", "installment", "instalment", "मुआवजा", "मुआवज़ा", "compensation", "राहत राशि",
                "kcc", "किसान क्रेडिट", "ऋण माफी", "loan waiver", "farmer id", "फार्मर आईडी", "लखपति दीदी", "drone didi", "ड्रोन दीदी"]),
    ("inputs", ["खाद", "डीएपी", "dap", "यूरिया", "urea", "बीज", "seed*", "fertili*", "उर्वरक", "फर्टिलाइजर", "फर्टिलाइज़र",
                "कीटनाशक", "pesticide*", "insecticide*", "herbicide*", "खरपतवारनाशक", "पैराक्वेट", "paraquat",
                "कृषि यंत्र", "यंत्र", "ट्रैक्टर", "tractor*", "machinery", "drone*", "ड्रोन", "सोलर पंप", "solar pump*"]),
    ("pest", ["कीट", "रोग", "इल्ली", "मोजेक", "pest", "pests", "disease*", "टिड्डी", "locust*", "उकठा", "wilt", "blight", "झुलसा"]),
    ("weather", ["बारिश", "वर्षा", "मौसम", "ओला", "ओलावृष्टि", "अतिवृष्टि", "जलभराव", "पाला", "imd", "बाढ़", "सूखा", "सूखाग्रस्त",
                 "weather", "rain", "rainfall", "monsoon", "मानसून", "drought*", "flood*", "मावठा", "heatwave", "cold wave", "शीतलहर", "ठंड", "सर्दी", "गर्मी", "तापमान", "temperature"]),
    ("market", ["मंडी", "मंडियों", "भाव", "दाम", "rate", "price", "prices", "कीमत", "नीलामी", "auction*", "आवक", "arrival*", "mandi", "निर्यात", "export*",
                "food processing", "खाद्य प्रसंस्करण", "fpo", "एफपीओ"]),
    ("water", ["सिंचाई", "irrigation", "नहर", "canal*", "बांध", "dam", "dams", "तालाब", "jal", "जल संरक्षण", "जलाशय", "सरोवर", "reservoir*", "नलकूप", "ट्यूबवेल", "tube well*",
               "tubewell*", "माइक्रो उद्वहन", "lift irrigation", "बिजली कटौती", "बिजली संकट", "power cut*", "power crisis", "कृषि बिजली",
               "बिजली कनेक्शन", "electricity connection*", "पानी का संकट", "water crisis"]),
    ("livestock", ["पशुपालन", "पशुपालक", "पशु", "पशुओं", "दुग्ध", "दूध", "डेयरी", "dairy", "milk", "मत्स्य", "मछली", "fish", "fisheries",
                   "fishery", "गौशाला", "गोशाला", "लंपी", "lumpy", "cattle", "livestock", "animal husbandry", "मुर्गी", "poultry", "बकरी", "goat*"]),
    ("farming", ["खेती", "farming", "बोवनी", "बोनी", "बुवाई", "बुआई", "sowing", "cultivation", "प्राकृतिक खेती", "natural farming", "जैविक",
                 "organic", "पॉलीहाउस", "polyhouse", "उद्यानिकी", "horticulture", "बागवानी", "अंतरवर्तीय", "intercropping", "पराली", "नरवाई",
                 "stubble", "फसल अवशेष", "crop residue", "मृदा", "मिट्टी", "soil", "soil health", "कृषि विज्ञान केंद्र", "kvk", "icar",
                 "कृषक प्रशिक्षण", "प्रशिक्षण", "training", "रबी", "rabi", "खरीफ", "kharif", "फसल", "crop", "crops", "उपज", "yield",
                 "उत्पादन", "production"]),
]
FARM_WORDS = ["किसान", "किसानों", "कृषक", "farmer*", "kisan", "kheti", "krishi", "कृषि", "agri*", "अन्नदाता", "खेत",
              # land records and procurement portals farmers search for
              "भूलेख", "खसरा", "खतौनी", "नक्शा", "bhulekh", "khasra", "khatauni", "uparjan", "panjiyan", "केवाईसी", "kyc",
              # crop names only mark a headline as farm news; they never decide its topic ("धान की खरीदी" stays procurement)
              "सोयाबीन", "soybean*", "soya", "गेहूं", "wheat", "धान", "paddy", "मक्का", "maize", "चना", "चने", "chana", "chickpea*",
              "सरसों", "mustard", "कपास", "cotton", "प्याज", "onion*", "लहसुन", "garlic", "आलू", "potato*", "टमाटर", "tomato*",
              "मूंग", "उड़द", "तुअर", "अरहर", "मसूर", "गन्ना", "गन्ने", "sugarcane", "अफीम", "poppy", "opium", "संतरा", "orange*", "मखाना"]

TAG_RX = [(name, TM.compile_words(words)) for name, words in TAGS]
FARM_RX = TM.compile_words(FARM_WORDS)
LABELS = {"procurement": "procurement", "scheme": "schemes & insurance", "inputs": "inputs & machinery", "pest": "pests & diseases",
          "weather": "weather", "market": "market & prices", "water": "water & power", "livestock": "livestock & fisheries",
          "farming": "farming practice", "farm": "other farm news", "not-farm": "not about farming"}


def news_key(title):
    """Same headline, same key. Keeps Hindi vowel signs (plain \\W drops them, so "का भाव गिरा" = "की भाव गिरी")."""
    t = TM.norm(title).lower().translate(str.maketrans("०१२३४५६७८९", "0123456789"))   # ४००० and 4000 are the same story
    return re.sub(r"[^\w\u0900-\u0963\u0966-\u097F]+", "", t)[:80]


def tag_of(title):
    t = TM.norm(title)
    best = min(((m.start(), k, name) for k, (name, rx) in enumerate(TAG_RX) for m in [rx.search(t)] if m), default=None)
    if best:
        return best[2]
    return "farm" if FARM_RX.search(t) else "not-farm"

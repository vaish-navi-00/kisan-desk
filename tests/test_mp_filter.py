# MP place filter: place names count only as whole words ("धार" is not inside "आधार"). Used by the news feed and Krishak Jagat.
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import refresh as R
from jobs.jagat import parse
drop = ["आधार कार्ड अपडेट की आखिरी तारीख बढ़ी", "धार्मिक आयोजन में उमड़ी भीड़", "गुजरात एमपीएल लीग का फाइनल आज",
        "किसानों के लिए आधार लिंक जरूरी", "Rajasthan MPL cricket season starts", "जीएमपी मानक पर नई गाइडलाइन"]
keep = ["धार जिले में सोयाबीन की कटाई शुरू", "इंदौर मंडी में सोयाबीन के भाव बढ़े", "रीवा में यूरिया की कमी",
        "एमपी में भावांतर पंजीयन 17 अक्टूबर तक", "मध्यप्रदेश के किसानों को राहत", "MP farmers get Bhavantar payment",
        "धार: किसानों का प्रदर्शन"]
bad = [t for t in drop if R.is_mp(t)] + [t for t in keep if not R.is_mp(t)]
assert not bad, bad
html_page = ('<article id="post-1" class="post tag-x"><h2 class="cm-entry-title"><a href="https://x/1">आधार से जुड़ेगी खतौनी</a></h2>'
             '<time datetime="2026-10-14T10:00"></time></article>'
             '<article id="post-2" class="post"><h2 class="cm-entry-title"><a href="https://x/2">धार में चना बुवाई</a></h2>'
             '<time datetime="2026-10-14T10:00"></time></article>')
assert [i["mp"] for i in parse(html_page, "news")] == [False, True]
# abbreviations, all districts, English city names, and everyday words that are also place names
more_keep = ["मप्र में सोयाबीन", "म.प्र. किसान", "Indore mandi soybean price", "शाजापुर मंडी भाव", "मुरैना में खाद", "UP MP farmers",
             "सागर में चना बुवाई", "सागर जिले के किसान", "सीधी में धान खरीदी", "Bhopal farmers protest", "पन्ना जिले में ओलावृष्टि",
             "Dhar farmers get gram seed", "Dhar district collector orders survey", "Dhar: soybean prices fall", "Hailstorm damages crops in Dhar",
             "Dhar mandi garlic rates", "dhar farmers"]
more_drop = ["सागर में उमड़ा जनसैलाब बिहार", "सागर ने कहा", "सीधी बुवाई से फायदा", "Kerala MP visits",
             "PK Dhar wins journalism award", "Economist Dhar says inflation will ease", "Dhar and Sharma launch startup"]
bad = [t for t in more_keep if not R.is_mp(t)] + [t for t in more_drop if R.is_mp(t)]
assert not bad, bad
# regions that reach into other states count for MP only when no other state is named
for t in ["पंजाब के मालवा में पराली जलाने के मामले", "उत्तर प्रदेश के बुंदेलखंड में बारिश", "Punjab: Malwa cotton farmers protest", "राजस्थान: कोटा में चंबल का पानी"]:
    assert not R.is_mp(t), t
for t in ["मालवा में सोयाबीन की कटाई", "बुंदेलखंड के किसानों को राहत", "आगर मालवा में मंडी भाव"]:
    assert R.is_mp(t), t
print("mp filter ok:", len(drop) + len(keep) + len(more_keep) + len(more_drop), "headlines")

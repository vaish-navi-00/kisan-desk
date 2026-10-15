"""Hindi-aware keyword matching shared by refresh.py, cluster.py and jobs/. Standard library only.

Plain `w in text` matches inside other words: "धान" in "प्रधानमंत्री", "चना" in "सूचना", "बीज" in "बीजेपी",
"rate" in "corporate". Here a keyword must start a word, and may end with a common ending (किसान → किसानों,
farmer → farmers) unless matched strictly. Python's \\b treats Hindi vowel signs as word breaks, so any
Devanagari or word character next to a keyword counts as the same word."""
import re
import unicodedata

WORD = r"[\w\u0900-\u097F]"
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"))
# Endings that keep the same word: plural and oblique forms in Hindi, plural in English.
ENDINGS = r"(?:ियों|ियां|ियाँ|ाओं|ओं|एं|एँ|ों|ें|ीं|ो|े|ी|ा|es|s)?"


def norm(text):
    """NFC (so ड़ typed as one character or as ड + nukta is the same) and no zero-width characters."""
    return unicodedata.normalize("NFC", str(text or "")).translate(_ZERO_WIDTH)


def compile_words(terms, endings=True):
    """Regex matching any term as a whole word. A term ending in '*' is a prefix ("fertili*" matches fertilizer).
    endings=False for names, where an ending makes a different word ("धार" Dhar vs "धारा" section)."""
    alts = []
    for t in sorted({norm(t).strip() for t in terms if str(t).strip()}, key=len, reverse=True):
        if t.endswith("*"):
            alts.append(re.escape(t[:-1]) + WORD + "*")
        else:
            alts.append(re.escape(t) + (ENDINGS if endings else ""))
    return re.compile(r"(?<!" + WORD + r")(?:" + "|".join(alts) + r")(?!" + WORD + r")", re.IGNORECASE)


def word_start(pattern):
    """An existing regex, made to match only at the start of a word ("भाव" no longer inside "प्रभाव")."""
    return re.compile(r"(?<!" + WORD + r")(?:" + pattern + r")", re.IGNORECASE)


def has(rx, text):
    return bool(rx.search(norm(text)))

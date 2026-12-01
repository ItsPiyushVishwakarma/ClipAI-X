"""Devanagari (Hindi) -> Hinglish (Roman Hindi) transliteration.

Whisper writes Hindi speech in Devanagari. Most Shorts viewers read
"Hinglish" (e.g. "aaj hum baat karenge"), so we convert with a
schwa-deletion aware transliterator + a dictionary of common words.
"""
from __future__ import annotations

import re
import unicodedata

CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l",
}
NUKTA_MAP = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "d", "ढ": "dh", "फ": "f", "य": "y"}
VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e", "ऎ": "e", "ऒ": "o",
}
MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e", "ॆ": "e", "ॊ": "o",
}
VIRAMA, NUKTA = "्", "़"
ANUSVARA, CHANDRA, VISARGA = "ं", "ँ", "ः"
OTHER = {"।": ".", "॥": ".", "ॐ": "om", "ऽ": ""}
OTHER.update({chr(0x0966 + i): str(i) for i in range(10)})

# Common words written the way people actually type Hinglish.
COMMON = {
    "है": "hai", "हैं": "hain", "मैं": "main", "में": "mein", "हम": "hum", "तुम": "tum",
    "यह": "yeh", "वह": "woh", "वो": "wo", "ये": "ye", "क्या": "kya", "नहीं": "nahi",
    "नही": "nahi", "और": "aur", "के": "ke", "की": "ki", "का": "ka", "को": "ko", "से": "se",
    "पर": "par", "भी": "bhi", "तो": "toh", "कि": "ki", "एक": "ek", "हूँ": "hoon", "हूं": "hoon",
    "हो": "ho", "था": "tha", "थी": "thi", "थे": "the", "जो": "jo", "कुछ": "kuch", "सब": "sab",
    "अब": "ab", "कैसे": "kaise", "क्यों": "kyun", "क्यूँ": "kyun", "कब": "kab", "आप": "aap",
    "बहुत": "bahut", "अच्छा": "accha", "अच्छी": "acchi", "लेकिन": "lekin", "सिर्फ": "sirf",
    "सिर्फ़": "sirf", "ज़्यादा": "zyada", "ज्यादा": "zyada", "मुझे": "mujhe", "तुम्हें": "tumhe",
    "उसके": "uske", "इसके": "iske", "इस": "is", "उस": "us", "अपने": "apne", "अपना": "apna",
    "रहा": "raha", "रही": "rahi", "रहे": "rahe", "गया": "gaya", "गई": "gayi", "गए": "gaye",
    "करो": "karo", "कर": "kar", "दो": "do", "लिए": "liye", "साथ": "saath", "बात": "baat",
    "वाला": "wala", "वाले": "wale", "वाली": "wali", "यार": "yaar", "भाई": "bhai",
    "पैसे": "paise", "पैसा": "paisa", "लोग": "log", "लोगों": "logon", "चाहिए": "chahiye",
    "होता": "hota", "होती": "hoti", "होते": "hote", "सकते": "sakte", "सकता": "sakta",
    "देखो": "dekho", "सोचो": "socho", "मेरा": "mera", "मेरी": "meri", "मेरे": "mere",
    "तेरा": "tera", "तेरी": "teri", "आज": "aaj", "कल": "kal", "जब": "jab", "तब": "tab",
    "यहाँ": "yahan", "यहां": "yahan", "वहाँ": "wahan", "वहां": "wahan", "कोई": "koi",
    "किसी": "kisi", "कहा": "kaha", "बोला": "bola", "वीडियो": "video", "चैनल": "channel",
    "हाँ": "haan", "हां": "haan", "ना": "na", "जी": "ji", "सच": "sach", "ठीक": "theek",
    "दोस्तों": "doston", "दोस्त": "dost", "इसलिए": "isliye", "मतलब": "matlab", "बिल्कुल": "bilkul",
}

LABIALS = ("p", "b", "m")


def _parse(word: str) -> list[dict]:
    units, i, n = [], 0, len(word)
    while i < n:
        ch = word[i]
        if ch in CONS:
            cons = CONS[ch]
            i += 1
            if i < n and word[i] == NUKTA:
                cons = NUKTA_MAP.get(ch, cons)
                i += 1
            unit = {"t": "c", "c": cons, "v": "a", "inh": True, "nasal": False, "x": ""}
            if i < n and word[i] in MATRAS:
                unit["v"], unit["inh"] = MATRAS[word[i]], False
                i += 1
            elif i < n and word[i] == VIRAMA:
                unit["v"], unit["inh"] = "", False
                i += 1
            units.append(unit)
        elif ch in VOWELS:
            units.append({"t": "v", "c": "", "v": VOWELS[ch], "inh": False, "nasal": False, "x": ""})
            i += 1
        elif ch in (ANUSVARA, CHANDRA):
            if units:
                units[-1]["nasal"] = True
            i += 1
        elif ch == VISARGA:
            if units:
                units[-1]["x"] += "h"
            i += 1
        elif ch == NUKTA or ch in MATRAS or ch == VIRAMA:
            i += 1  # stray mark
        else:
            units.append({"t": "o", "c": OTHER.get(ch, ch), "v": "", "inh": False, "nasal": False, "x": ""})
            i += 1
    return units


# ---------------------------------------------------------------- sound keys (Devanagari)
_KEY_CONS = {  # aspirated / Sanskrit letters stay distinct: English sounds never produce them
    "क": "k", "ख": "K", "ग": "g", "घ": "G", "च": "c", "छ": "C", "ज": "j", "झ": "J",
    "ट": "x", "ठ": "X", "त": "t", "थ": "T", "ड": "q", "ढ": "Q", "द": "d", "ध": "D",
    "न": "n", "ण": "N", "ङ": "n", "ञ": "N", "प": "p", "फ": "f", "ब": "b", "भ": "B",
    "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "S", "ष": "S", "स": "s", "ह": "h", "ळ": "l",
}
_KEY_VOW = {}
for _cls, _chars in (("A", "ाआ"), ("0", "ॉऑ"), ("a", "अ"), ("i", "िइ"), ("I", "ीई"), ("u", "ुउ"), ("U", "ूऊ"),
                     ("e", "ेए"), ("E", "ैऐॅ"), ("o", "ोओ"), ("O", "ौऔ")):
    for _c in _chars:
        _KEY_VOW[_c] = _cls


def deva_key(word: str) -> str:
    """Loose sound key of a Devanagari word; an inherent vowel between consonants counts as 'a'
    (सफाई 'safai' ≠ spy 'spai'), aspirated letters are distinct (भेड़ ≠ bad)."""
    w = unicodedata.normalize("NFC", word)
    w = w.replace("ड़", "@").replace("ढ़", "@").replace(NUKTA, "")  # ड़/ढ़ never occur in English
    out = []
    for i, ch in enumerate(w):
        if ch == "@":
            out.append("R")
        elif ch in _KEY_CONS:
            out.append(_KEY_CONS[ch])
            nxt = w[i + 1] if i + 1 < len(w) else ""
            if nxt and (nxt in _KEY_CONS or nxt in "ंँ@"):
                out.append("a")
        elif ch in "ंँ":
            out.append("n")
        elif ch in _KEY_VOW:
            out.append(_KEY_VOW[ch])
    return re.sub(r"(.)\1+", r"\1", "".join(out))


def deva_skel(word: str) -> str:
    """Consonants only: catches 'जजमेंट' vs 'जज्मन्ट' (both 'jjmnt')."""
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aAiIuUeEoO0h]", "", deva_key(word)))


_LOAN = None


def _loanwords() -> dict:
    global _LOAN
    if _LOAN is None:
        import json
        from pathlib import Path

        f = Path(__file__).with_name("data") / "loanwords.json"
        _LOAN = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"exact": {}, "skel": {}}
    return _LOAN


EN_COMMON = {
    "मोबाइल": "mobile", "कैमरा": "camera", "वीडियो": "video", "वीडियोस": "videos", "फोन": "phone", "फ़ोन": "phone",
    "कंप्यूटर": "computer", "इंटरनेट": "internet", "ऑनलाइन": "online", "ऑफलाइन": "offline", "सोशल": "social",
    "मीडिया": "media", "यूट्यूब": "YouTube", "इंस्टाग्राम": "Instagram", "फेसबुक": "Facebook", "व्हाट्सएप": "WhatsApp",
    "व्हाट्सऐप": "WhatsApp", "गूगल": "Google", "ऐप": "app", "एप": "app", "लैपटॉप": "laptop", "बाइक": "bike",
    "कार": "car", "बस": "bus", "ट्रेन": "train", "स्कूल": "school", "कॉलेज": "college", "कालेज": "college",
    "टीचर": "teacher", "स्टूडेंट": "student", "स्टूडेंट्स": "students", "एग्जाम": "exam", "एग्ज़ाम": "exam",
    "सर": "sir", "मैडम": "madam", "सॉरी": "sorry", "थैंक्स": "thanks", "थैंक": "thank", "यू": "you",
    "प्लीज": "please", "प्लीज़": "please", "ओके": "okay", "हेलो": "hello", "हैलो": "hello", "बाय": "bye",
    "गुड": "good", "बैड": "bad", "बेस्ट": "best", "लव": "love", "स्टाइल": "style", "फैशन": "fashion",
    "मूवी": "movie", "टीम": "team", "मैच": "match", "गेम": "game", "प्लेयर": "player", "क्रिकेट": "cricket",
    "चैनल": "channel", "सब्सक्राइब": "subscribe", "लाइक": "like", "शेयर": "share", "कमेंट": "comment",
    "कमेंट्स": "comments", "पोस्ट": "post", "रील": "reel", "रील्स": "reels", "शॉर्ट्स": "shorts", "ट्रेंड": "trend",
    "वायरल": "viral", "कंटेंट": "content", "क्रिएटर": "creator", "ब्रांड": "brand", "मार्केट": "market",
    "बिजनेस": "business", "बिज़नेस": "business", "पैकेज": "package", "सैलरी": "salary", "जॉब": "job",
    "ऑफिस": "office", "बॉस": "boss", "मीटिंग": "meeting", "प्रोजेक्ट": "project", "प्लान": "plan",
    "टाइम": "time", "लाइफ": "life", "फ्रेंड": "friend", "फ्रेंड्स": "friends", "पार्टी": "party",
    "स्वैग": "swag", "ब्रो": "bro", "डूड": "dude", "कूल": "cool", "बेबी": "baby", "रैप": "rap", "रैपर": "rapper",
    "बीट": "beat", "सॉन्ग": "song", "म्यूजिक": "music", "म्यूज़िक": "music", "हिट": "hit", "फ्लो": "flow",
    "स्ट्रीट": "street", "गैंग": "gang", "डिस": "diss", "फेम": "fame", "मनी": "money", "कैश": "cash",
    "शॉप": "shop", "शॉपिंग": "shopping", "होटल": "hotel", "रूम": "room", "डॉक्टर": "doctor", "हॉस्पिटल": "hospital",
    "पुलिस": "police", "एक्टर": "actor", "हीरो": "hero", "फिल्म": "film", "सीन": "scene", "स्टोरी": "story",
    "प्रॉब्लम": "problem", "सॉल्व": "solve", "आइडिया": "idea", "पॉइंट": "point", "टॉपिक": "topic",
    "बेसिकली": "basically", "एक्चुअली": "actually", "सीरियसली": "seriously", "लिटरली": "literally",
    "ऑब्वियसली": "obviously", "डेफिनेटली": "definitely", "मोटिवेशन": "motivation", "फोकस": "focus",
    "गोल": "goal", "सक्सेस": "success", "फेल": "fail", "पास": "pass",
}


def english_word(deva: str) -> str | None:
    """English word spoken inside Hindi speech (बटन -> button), or None if it is Hindi."""
    if deva in EN_COMMON:
        return EN_COMMON[deva]
    if deva in COMMON:
        return None
    lw = _loanwords()
    k = deva_key(deva)
    if len(k) >= 3 and k in lw["exact"]:
        return lw["exact"][k]
    sk = deva_skel(deva)
    if len(sk) >= 4 and sk in lw["skel"]:
        from difflib import SequenceMatcher

        best = max(lw["skel"][sk], key=lambda c: SequenceMatcher(None, k, c[1]).ratio())
        if SequenceMatcher(None, k, best[1]).ratio() >= 0.6:
            return best[0]
    return None


def _word(word: str) -> str:
    if word in COMMON:
        return COMMON[word]
    en = english_word(word)
    if en:
        return en
    units = _parse(word)
    letters = [u for u in units if u["t"] != "o"]
    # 1) drop word-final inherent schwa (कम -> kam), keep for 1-letter words (न -> na)
    if len(letters) > 1 and letters[-1]["t"] == "c" and letters[-1]["inh"] and not letters[-1]["nasal"]:
        letters[-1]["v"] = ""
    # 2) medial schwa deletion, right to left (करना -> karna, समझना -> samajhna)
    for k in range(len(letters) - 2, 0, -1):
        u, prev, nxt = letters[k], letters[k - 1], letters[k + 1]
        if (u["t"] == "c" and u["inh"] and not u["nasal"] and prev["v"]
                and nxt["t"] == "c" and nxt["v"]):
            u["v"] = ""
    out = []
    first_letter = next((k for k, u in enumerate(units) if u["t"] != "o"), 0)
    for idx, u in enumerate(units):
        v = u["v"]
        if v == "aa" and idx > first_letter:
            v = "a"  # Hinglish habit: "kharab", "aasan", "padhai" (first syllable keeps "aa": "baat")
        out.append(u["c"] + v)
        if u["nasal"]:
            nxt = units[idx + 1]["c"] if idx + 1 < len(units) else ""
            out.append("m" if nxt.startswith(LABIALS) else "n")
        out.append(u["x"])
    s = "".join(out)
    # Hinglish spelling habits at the end of words
    s = re.sub(r"aa$", "a", s)
    s = re.sub(r"een$", "in", s)
    s = re.sub(r"ee$", "i", s)
    s = re.sub(r"oo$", "u", s)
    return english_fix(s)


# ---------------------------------------------------------------- English words spoken in Hindi
# Whisper writes English words in Devanagari (कस्टमर -> "kastamar"). We match the romanised word's
# consonant "sound skeleton" against common English words used in Hinglish and restore the
# English spelling ("customer"). Only longer skeletons are matched, to avoid Hindi false positives.
ENGLISH_WORDS = """
customer customers problem problems solve solution business market marketing product products company
startup success successful failure result results student students college school class exam exams
teacher office manager salary interview offer project team client clients service services system
process planning strategy goal goals target focus simple important different difference example chance
challenge situation decision confidence motivation mindset power control social media video videos
channel content creator phone mobile internet online offline computer laptop software engineer
engineering doctor family friends friend relationship career future experience skill skills knowledge
training practice perfect level point question answer account bank loan profit invest investment
investor stock sales growth brand design quality price total percent million billion dollar founder
labour labor manual factory machine technology science history story movie music sport sports cricket
player coach energy health fitness diet weight meeting presentation report data research scale model
version update feedback message email comment subscribe support mistake mistakes magic offbeat normal
special master degree graduation government police public private english language communication
struggle journey passion smart positive negative attitude behaviour habit habits routine morning
weekend travel hotel restaurant interest important seriously basically actually literally definitely
moment second minute minutes hours percent topper rank ranking hostel coaching preparation syllabus
selection select position opinion pressure stress depression anxiety mental physical emotional normal
next station still turning humanities commerce arts professor professors liberty change mechanic speaker
talk destination horizon employment entrepreneur entrepreneurship quality service solving
""".split()
ROMAN_FIXES = {
    "taim": "time", "laif": "life", "phon": "phone", "aidiya": "idea", "aaidiya": "idea", "aaidiya,": "idea",
    "taaim": "time", "oke": "okay", "okey": "okay", "thainks": "thanks", "vark": "work", "mainuval": "manual",
    "bijanes": "business", "bijnes": "business", "jaab": "job", "lebar": "labour", "kampani": "company",
    "solv": "solve", "kvaliti": "quality", "kvality": "quality", "sarvis": "service", "nekst": "next", "steshan": "station", "maikenik": "mechanic", "imploiment": "employment", "speekar": "speaker", "pleej": "please", "mainual": "manual", "tok": "talk", "chenj": "change", "plij": "please", "sar": "sir", "maidam": "madam", "skool": "school", "kalej": "college",
}


def _phon(w: str) -> str:
    """Spell a word 'by sound' so English and romanised Hindi spellings line up."""
    w = w.lower()
    w = re.sub(r"[ts]ion", "shan", w)
    w = re.sub(r"c(?=[eiy])", "s", w)
    w = w.replace("ph", "f").replace("ck", "k").replace("q", "k").replace("x", "ks")
    w = re.sub(r"c(?!h)", "k", w)
    w = w.replace("w", "v").replace("z", "s")
    for a, b in (("th", "t"), ("dh", "d"), ("bh", "b"), ("kh", "k"), ("gh", "g"), ("sh", "s"), ("ch", "c")):
        w = w.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", w)


def _skel(w: str) -> str:
    """Consonant skeleton: 'customer' and 'kastamar' -> 'kstmr'."""
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyh]", "", _phon(w)))


_HINDI_ROMAN = set(COMMON.values())
_EN_BY_SKEL: dict[str, str | None] = {}
for _w in ENGLISH_WORDS:
    _k = _skel(_w)
    if len(_k) >= 4:  # short skeletons collide with Hindi words (lenge ≠ language)
        _EN_BY_SKEL[_k] = None if _EN_BY_SKEL.get(_k, _w) != _w else _w  # ambiguous -> skip


def english_fix(word: str) -> str:
    from difflib import SequenceMatcher

    if word in ROMAN_FIXES:
        return ROMAN_FIXES[word]
    if word in _HINDI_ROMAN or len(word) < 5:
        return word
    cand = _EN_BY_SKEL.get(_skel(word))
    if cand and SequenceMatcher(None, _phon(word), _phon(cand)).ratio() >= 0.5:
        return cand
    return word


_DEVA = re.compile(r"[ऀ-ॣ॰-ॿ]+")
_DEVA_PUNCT = {"।": ".", "॥": "."}
_DEVA_PUNCT.update({chr(0x0966 + i): str(i) for i in range(10)})


def has_devanagari(text: str) -> bool:
    return bool(_DEVA.search(text))


def to_hinglish(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _DEVA.sub(lambda m: _word(m.group()), text)
    return "".join(_DEVA_PUNCT.get(c, c) for c in text)


if __name__ == "__main__":
    for t in ["आज हम बात करेंगे कि पैसे कैसे कमाएं", "समझना बहुत ज़रूरी है", "हिंदी संभव नहीं"]:
        print(t, "->", to_hinglish(t))

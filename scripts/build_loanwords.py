"""Build clipaix/data/loanwords.json: how English words look when Whisper writes them in Hindi.

Sources (all free):
  CMU Pronouncing Dictionary   https://github.com/cmusphinx/cmudict           (pronunciations)
  google-10000-english (20k)   https://github.com/first20hours/google-10000-english (common English)
  FrequencyWords hi            https://github.com/hermitdave/FrequencyWords   (common Hindi, to avoid clashes)

Each English word's pronunciation is spelled in Devanagari the way Hindi speakers write it
(button -> बटन, judgment -> जजमेंट, swag -> स्वैग). At runtime a Whisper word is looked up by a
loose "sound key", so small spelling differences still match.

Usage: python scripts/build_loanwords.py <cmudict.dict> <en20k.txt> <hi_full.txt>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from clipaix.hinglish import deva_key, deva_skel  # noqa: E402

C = {"B": "ब", "CH": "च", "D": "ड", "DH": "द", "F": "फ़", "G": "ग", "HH": "ह", "JH": "ज", "K": "क",
     "L": "ल", "M": "म", "N": "न", "NG": "ंग", "P": "प", "R": "र", "S": "स", "SH": "श", "T": "ट",
     "TH": "थ", "V": "व", "W": "व", "Y": "य", "Z": "ज़", "ZH": "ज़"}
V_IND = {"AA": "आ", "AE": "ऐ", "AH": "अ", "AO": "ऑ", "AW": "आउ", "AY": "आइ", "EH": "ए", "ER": "अर",
         "EY": "ए", "IH": "इ", "IY": "ई", "OW": "ओ", "OY": "ऑय", "UH": "उ", "UW": "ऊ"}
V_MAT = {"AA": "ा", "AE": "ै", "AH": "", "AO": "ॉ", "AW": "ाउ", "AY": "ाइ", "EH": "े", "ER": "र",
         "EY": "े", "IH": "ि", "IY": "ी", "OW": "ो", "OY": "ॉय", "UH": "ु", "UW": "ू"}


def to_deva(word: str, phones: list[str]) -> str:
    out, prev_cons = [], False
    for k, ph in enumerate(phones):
        base = re.sub(r"\d", "", ph)
        if base in C:
            if prev_cons and base != "NG":
                out.append("्")
            out.append(C[base])
            prev_cons = base != "NG"
        else:
            v = base
            if v == "AA" and "o" in word:
                v = "AO"  # doctor -> डॉक्टर
            if prev_cons:
                if v == "ER":
                    out.append("र")
                    prev_cons = True
                    continue
                out.append(V_MAT[v])
            else:
                out.append(V_IND[v])
            prev_cons = v == "ER"
    return "".join(out)


def main(cmu, en, hi):
    en_rank = {w.strip(): i for i, w in enumerate(Path(en).read_text(encoding="utf-8").split())}
    hi_rank = {}
    for i, line in enumerate(Path(hi).read_text(encoding="utf-8").splitlines()):
        if line.split():
            hi_rank.setdefault(line.split()[0], i)
    hi_keys, hi_skels = {}, {}
    for w, r in hi_rank.items():
        hi_keys.setdefault(deva_key(w), r)
        hi_skels.setdefault(deva_skel(w), r)

    pron = {}
    for line in Path(cmu).read_text(encoding="utf-8").splitlines():
        parts = line.split("#")[0].split()
        if not parts:
            continue
        w = re.sub(r"\(\d+\)$", "", parts[0])
        if w in en_rank and w.isalpha() and len(w) >= 3:
            pron.setdefault(w, []).append(parts[1:])

    exact, skel = {}, {}
    for w in sorted(pron, key=lambda x: en_rank[x]):
        for ph in pron[w]:
            if any(x.startswith(("DH", "TH")) for x in ph):
                continue  # then/thus/earth clash with Hindi (दें, दस, अर्थ)
            d = to_deva(w, ph)
            k, s = deva_key(d), deva_skel(d)
            # exact key: English wins unless it is a common native Hindi word (कम = kam, not "come")
            short = len(k) <= 4
            gate = 3000 if short else 1500  # short words collide most with real Hindi words
            if len(k) >= 3 and hi_keys.get(k, 10 ** 9) > gate and (not short or en_rank[w] < 6000):
                exact.setdefault(k, w)
            # loose skeleton: only long, and never a skeleton that Hindi uses commonly
            if len(s) >= 4 and hi_skels.get(s, 10 ** 9) > 6000:
                lst = skel.setdefault(s, [])
                if len(lst) < 6 and all(x[0] != w for x in lst):
                    lst.append([w, k])  # runtime picks the closest-sounding candidate
    dst = Path(__file__).resolve().parent.parent / "clipaix" / "data" / "loanwords.json"
    dst.parent.mkdir(exist_ok=True)
    dst.write_text(json.dumps({"exact": exact, "skel": skel}, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    print(f"{len(exact)} exact keys, {len(skel)} skeleton keys -> {dst}")


if __name__ == "__main__":
    main(*sys.argv[1:4])

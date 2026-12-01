"""Smart highlight finder.

Scores every possible ~N-second window of the transcript using:
  hook strength of the first seconds, viral/emotional keywords, questions,
  numbers, speaking energy (words/sec), audio loudness & dynamics,
  clean sentence start/end, and little dead air.
Optionally re-ranks with a FREE local LLM through Ollama (if installed).
"""
from __future__ import annotations

import json
import re
import wave
from pathlib import Path

import numpy as np

HOOKS = {
    # English
    "secret", "never", "always", "nobody", "everyone", "mistake", "truth", "why", "how", "what",
    "stop", "best", "worst", "biggest", "imagine", "listen", "crazy", "insane", "shocking",
    "actually", "important", "problem", "reason", "money", "million", "billion", "rich", "free",
    "first", "only", "you", "trick", "hack", "story", "realized", "changed", "life", "learn",
    # Hinglish
    "sach", "raaz", "kabhi", "galti", "paisa", "paise", "crore", "lakh", "sabse", "kaise",
    "kyun", "kya", "dekho", "suno", "zaroor", "zaruri", "important", "bhai", "yaar", "asli",
    "matlab", "problem", "samjho", "socho", "ekdum", "bilkul", "pagal", "khatarnak",
}
EMOTION = {
    "love", "hate", "amazing", "fear", "angry", "happy", "sad", "die", "dead", "kill", "fight",
    "win", "lost", "fail", "success", "dream", "pain", "wow", "omg", "funny", "laugh", "shock",
    "pyaar", "dar", "gussa", "khush", "dukh", "jeet", "haar", "sapna", "dard", "maza", "mazaa",
}
BAD_STARTS = {"and", "but", "so", "because", "or", "which", "that", "aur", "lekin", "toh", "to", "ki", "ke"}

TOKEN = re.compile(r"[a-zA-Z']+")


def audio_rms(wav_path: Path, hop: float = 0.5) -> np.ndarray:
    with wave.open(str(wav_path), "rb") as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    step = int(sr * hop)
    n = len(data) // step
    if n == 0:
        return np.zeros(1)
    frames = data[: n * step].reshape(n, step)
    return np.sqrt((frames ** 2).mean(axis=1) + 1e-9)


def _rank(values: list[float]) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if len(arr) <= 1 or np.ptp(arr) == 0:
        return np.full(len(arr), 0.5)
    order = arr.argsort().argsort()
    return order / (len(arr) - 1)


def _candidates(segs: list[dict], target: float) -> list[tuple[int, int]]:
    lo, hi = target * 0.75, target + 4
    cands = []
    for i in range(len(segs)):
        start = segs[i]["start"]
        for j in range(i, len(segs)):
            dur = segs[j]["end"] - start
            if dur > hi:
                break
            if dur >= lo:
                cands.append((i, j))
    return cands


def _features(segs, i, j, rms, hop=0.5) -> dict:
    s, e = segs[i]["start"], segs[j]["end"]
    dur = max(1.0, e - s)
    text = " ".join(x["text"] for x in segs[i:j + 1])
    tokens = [t.lower() for t in TOKEN.findall(text)]
    first = " ".join(x["text"] for x in segs[i:j + 1] if x["start"] < s + 8)
    first_tokens = [t.lower() for t in TOKEN.findall(first)]
    words = sum(len(x.get("words") or x["text"].split()) for x in segs[i:j + 1])
    gaps = sum(max(0.0, segs[k + 1]["start"] - segs[k]["end"]) for k in range(i, j))
    a, b = int(s / hop), max(int(s / hop) + 1, int(e / hop))
    chunk = rms[a:b] if a < len(rms) else np.zeros(1)
    loud = float(chunk.mean()) if len(chunk) else 0.0
    dyn = float(chunk.std()) if len(chunk) else 0.0
    pause_before = segs[i]["start"] - segs[i - 1]["end"] if i > 0 else 1.0
    first_word = first_tokens[0] if first_tokens else ""
    return {
        "hook": sum(t in HOOKS for t in first_tokens) + 2 * first.count("?") + (1 if re.search(r"\d", first) else 0),
        "keywords": (sum(t in HOOKS for t in tokens) + 1.5 * sum(t in EMOTION for t in tokens)) / dur * 60,
        "punct": (text.count("?") * 1.5 + text.count("!")) / dur * 60,
        "numbers": len(re.findall(r"\d+", text)),
        "density": words / dur,
        "loud": loud,
        "dyn": dyn,
        "deadair": -gaps / dur,
        "clean_start": (0.5 if pause_before > 0.35 else 0) + (0 if first_word in BAD_STARTS else 0.5),
        "clean_end": 1.0 if segs[j]["text"].rstrip().endswith((".", "!", "?", "।")) else 0.0,
    }


WEIGHTS = {
    "hook": 2.2, "keywords": 1.6, "punct": 0.8, "numbers": 0.5, "density": 1.2,
    "loud": 0.8, "dyn": 0.9, "deadair": 1.0, "clean_start": 1.0, "clean_end": 0.8,
}


def find_highlights(transcript: dict, rms: np.ndarray, n_clips: int, target: float,
                    use_llm: bool = True, log=None) -> list[dict]:
    segs = [s for s in transcript["segments"] if s["text"]]
    duration = transcript.get("duration") or (segs[-1]["end"] if segs else 0)
    cands = _candidates(segs, target)

    if not cands:  # very short / silent video: split evenly
        if log:
            log("Not enough speech to analyse; splitting evenly.")
        n = max(1, min(n_clips, int(duration // max(10, target * 0.5)) or 1))
        step = duration / n
        return [{"start": k * step, "end": min(duration, k * step + min(target, step)), "score": 0.5,
                 "text": "", "title": ""} for k in range(n)]

    feats = [_features(segs, i, j, rms) for i, j in cands]
    total = np.zeros(len(cands))
    for key, w in WEIGHTS.items():
        total += w * _rank([f[key] for f in feats])
    total /= sum(WEIGHTS.values())

    scored = []
    for (i, j), sc in zip(cands, total):
        scored.append({
            "start": max(0.0, segs[i]["start"] - 0.15),
            "end": segs[j]["end"] + 0.35,
            "score": float(sc),
            "text": " ".join(x["text"] for x in segs[i:j + 1]),
            "title": "",
        })
    scored.sort(key=lambda c: c["score"], reverse=True)

    def overlaps(c, chosen):
        return any(c["start"] < o["end"] + 2 and o["start"] < c["end"] + 2 for o in chosen)

    pool = []
    for c in scored:  # diverse shortlist for the LLM
        if not overlaps(c, pool):
            pool.append(c)
        if len(pool) >= n_clips * 3:
            break

    if len(pool) < n_clips:  # songs / long segments: fill up with the best remaining time windows
        extra = _fill_windows(segs, rms, duration, target, pool, n_clips - len(pool))
        if extra and log:
            log(f"Added {len(extra)} more clip(s) from the most energetic remaining parts.")
        pool += extra

    picks = None
    if use_llm:
        picks = _ollama_rerank(pool, n_clips, log)
    if picks is None:
        picks = pool[:n_clips]
    if len(picks) < n_clips and log:
        log(f"Only {len(picks)} Short(s) of ~{int(target)}s fit in this {int(duration)}s video "
            f"— choose a shorter length to get more.")
    for c in picks:
        c["score"] = round(c["score"], 3)
    return picks


def _fill_windows(segs, rms, duration, target, chosen, need, hop=0.5) -> list[dict]:
    """Time-based windows (snapped to word boundaries) in the parts not used yet."""
    words = [w for s in segs for w in (s.get("words") or [])]
    starts = [w["start"] for w in words]
    out = []
    taken = list(chosen)
    length = min(target, duration)
    for _ in range(need):
        best = None
        t = 0.0
        while t + length * 0.75 <= duration:
            s, e = t, min(duration, t + length)
            if not any(s < o["end"] + 1 and o["start"] < e + 1 for o in taken):
                a, b = int(s / hop), max(int(s / hop) + 1, int(e / hop))
                loud = float(rms[a:b].mean()) if a < len(rms) else 0.0
                n_words = sum(1 for x in starts if s <= x < e)
                sc = loud / (float(rms.max()) + 1e-9) * 0.6 + min(1.0, n_words / max(1.0, e - s) / 3) * 0.4
                if best is None or sc > best[0]:
                    best = (sc, s, e)
            t += 1.0
        if best is None:
            break
        sc, s, e = best
        # snap to word boundaries so a word isn't cut in half
        inside = [w for w in words if s - 0.6 <= w["start"] and w["end"] <= e + 0.6]
        if inside:
            s = max(0.0, inside[0]["start"] - 0.15)
            e = min(duration, inside[-1]["end"] + 0.35)
        c = {"start": s, "end": e, "score": 0.35 + 0.3 * sc, "title": "",
             "text": " ".join(w["text"] for w in inside)}
        taken.append(c)
        out.append(c)
    return out


# ---------------------------------------------------------------- Ollama (optional, free, local)
OLLAMA = "http://127.0.0.1:11434"


def ollama_model() -> str | None:
    import os

    import requests

    try:
        r = requests.get(f"{OLLAMA}/api/tags", timeout=2)
        models = [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return None
    if not models:
        return None
    wanted = os.environ.get("CLIPAIX_OLLAMA_MODEL")
    if wanted and wanted in models:
        return wanted
    for pref in ("qwen3", "qwen2.5", "llama3.2", "llama3.1", "gemma3", "gemma2", "mistral", "phi"):
        for m in models:
            if m.startswith(pref):
                return m
    return models[0]


def _ollama_rerank(pool: list[dict], n: int, log=None) -> list[dict] | None:
    import requests

    model = ollama_model()
    if not model:
        return None
    if log:
        log(f"Local AI ({model}) is choosing the most viral moments…")
    listing = "\n\n".join(f"[{k}] {c['text'][:700]}" for k, c in enumerate(pool))
    prompt = (
        "You are an expert YouTube Shorts editor. Below are candidate clips from one long video "
        "(transcripts; may be English or Hinglish). Pick the "
        f"{n} clips most likely to go viral as standalone Shorts: strong hook in the first seconds, "
        "self-contained, emotional/surprising/valuable, satisfying ending.\n"
        "Reply ONLY with JSON: {\"picks\": [{\"id\": <number>, \"title\": \"<catchy title, max 60 chars, "
        "same language style as the clip>\", \"hashtags\": [\"#tag\", ...]}]} ordered best first.\n\n"
        + listing
    )
    try:
        r = requests.post(f"{OLLAMA}/api/generate", json={
            "model": model, "prompt": prompt, "stream": False, "format": "json",
            "options": {"temperature": 0.3},
        }, timeout=600)
        data = json.loads(r.json()["response"])
        out, seen = [], set()
        for p in data.get("picks", []):
            k = int(p.get("id", -1))
            if 0 <= k < len(pool) and k not in seen:
                seen.add(k)
                c = dict(pool[k])
                c["title"] = str(p.get("title", "")).strip()[:90]
                c["hashtags"] = [h if h.startswith("#") else "#" + h for h in p.get("hashtags", []) if h][:6]
                out.append(c)
            if len(out) >= n:
                break
        for k, c in enumerate(pool):  # top up with heuristic picks
            if len(out) >= n:
                break
            if k not in seen:
                out.append(c)
        return out
    except Exception as e:
        if log:
            log(f"Local AI unavailable ({e.__class__.__name__}); using built-in smart scoring.")
        return None

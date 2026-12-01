"""Speech-to-text with faster-whisper (offline), word timestamps, auto language.

Subtitle language rule:
  * English speech  -> English subtitles
  * Hindi speech    -> Hinglish (Roman Hindi) subtitles

Speed strategy for CPUs (Hindi needs ~3x more tokens than English):
  1. "scan" the whole video with a fast model -> good enough to find highlights
  2. "refine" only the chosen clips with a strong model -> accurate subtitles
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import numpy as np

from .hinglish import has_devanagari, to_hinglish
from .utils import ffmpeg, run

SR = 16000
# (scan model, refine model or None) per accuracy setting
ENGLISH_PLAN = {"fast": ("base", None), "balanced": ("small", None), "best": ("large-v3-turbo", None)}
# Hindi: always re-transcribe the chosen clips carefully (beam search + Hindi-script prompt),
# because fast greedy decoding tends to *translate* Hindi/Hinglish into English.
HINDI_PLAN_CPU = {"fast": ("base", "small"), "balanced": ("base", "large-v3-turbo"), "best": ("small", "large-v3-turbo")}
HINDI_PLAN_GPU = {"fast": ("small", "large-v3-turbo"), "balanced": ("large-v3-turbo", "large-v3-turbo"),
                  "best": ("large-v3-turbo", "large-v3-turbo")}
REFINE_BEAM = {"fast": 2, "balanced": 3, "best": 5}
# Hindi-script context: tells Whisper "write what is spoken, in Devanagari, English words included"
HINDI_PROMPT = "हाँ भाई, आज हम बात करेंगे। ये प्रॉब्लम है, बिज़नेस और मार्केटिंग का टाइम है, तो चलो शुरू करते हैं।"
HINDI_LIKE = {"hi", "ur", "pa", "mr", "ne", "bn", "gu"}  # Whisper often confuses these with Hindi

_models: dict = {}
_lock = threading.Lock()


def has_gpu() -> bool:
    if os.environ.get("CLIPAIX_CPU_ONLY") == "1":
        return False
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def cpu_threads() -> int:
    # Benchmarks on laptop CPUs: one Whisper stream is fastest around 4 threads;
    # more threads (E-cores / hyper-threads) make it SLOWER. Override with CLIPAIX_THREADS.
    env = os.environ.get("CLIPAIX_THREADS")
    if env and env.isdigit():
        return max(1, int(env))
    return max(1, min(4, os.cpu_count() or 4))


def _load(name: str, log=None):
    with _lock:
        if name in _models:
            return _models[name]
        from faster_whisper import WhisperModel

        if log:
            log(f"Loading Whisper '{name}' (first use downloads it once)…")
        model = None
        if has_gpu():
            try:
                model = WhisperModel(name, device="cuda", compute_type="float16")
                if log:
                    log(f"Whisper '{name}' running on NVIDIA GPU.")
            except Exception:
                model = None
        if model is None:
            th = cpu_threads()
            model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=th)
            if log:
                log(f"Whisper '{name}' running on CPU ({th} threads).")
        _models[name] = model
        return model


def extract_audio(src: Path, wav: Path) -> Path:
    if not wav.exists():
        run([ffmpeg(), "-y", "-i", src, "-vn", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", wav])
    return wav


def load_wav(wav: Path) -> np.ndarray:
    """16 kHz mono PCM wav -> float32 numpy array (no PyAV needed)."""
    import wave

    with wave.open(str(wav), "rb") as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return data.astype(np.float32) / 32768.0


def _decode_opts(beam: int, prompt: str | None = None, temperature: float = 0.0) -> dict:
    return dict(
        initial_prompt=prompt,
        word_timestamps=True,
        vad_filter=True,
        # low VAD threshold + no "no-speech" skipping: keeps rap/singing over music
        vad_parameters={"min_silence_duration_ms": 500, "threshold": 0.3},
        beam_size=beam,
        temperature=temperature,         # no slow temperature-fallback re-decoding
        condition_on_previous_text=False,
        no_speech_threshold=None,
        hallucination_silence_threshold=2.0,
    )


def _clean_repeats(words: list[dict], max_rep: int = 2) -> list[dict]:
    """Drop Whisper repetition loops ("is vaar is vaar is vaar ...")."""
    out = []
    for w in words:
        out.append(w)
        for n in (1, 2, 3):  # n-gram size
            if len(out) >= n * (max_rep + 1):
                tail = [x["text"].lower().strip(".,!?") for x in out[-n * (max_rep + 1):]]
                grams = [tuple(tail[i:i + n]) for i in range(0, len(tail), n)]
                if all(g == grams[0] for g in grams):
                    del out[-n:]
                    break
    return out


def _run(model, audio, language, mode, offset=0.0, beam=1, progress=None, total=None, prompt=None,
         temperature=0.0):
    segments, info = model.transcribe(audio, language=language, **_decode_opts(beam, prompt, temperature))
    out = []
    for seg in segments:
        words = []
        for w in seg.words or []:
            t = w.word.replace("�", "").strip()
            if not t:
                continue
            if mode == "hinglish" and has_devanagari(t):
                t = to_hinglish(t)
            if not t:
                continue
            words.append({"start": round(w.start + offset, 3), "end": round(min(w.end, w.start + 2.5) + offset, 3),
                          "text": t})
        words = _clean_repeats(words)
        if not words and seg.words:
            continue
        text = " ".join(x["text"] for x in words) if words else seg.text.replace("�", "").strip()
        if mode == "hinglish" and has_devanagari(text):
            text = to_hinglish(text)
        out.append({"start": words[0]["start"] if words else round(seg.start + offset, 3),
                    "end": words[-1]["end"] if words else round(seg.end + offset, 3),
                    "text": text, "words": words, "deva": has_devanagari(seg.text)})
        if progress and total:
            progress(min(1.0, seg.end / total))
    return out


def detect_language(audio: np.ndarray, log=None) -> tuple[str, float]:
    """Language from up to 3 samples of the video (start, middle, ~2/3) with the small model."""
    model = _load("base", log)
    votes: dict[str, float] = {}
    n = len(audio)
    for frac in (0.1, 0.45, 0.7) if n > SR * 120 else (0.0,):
        a = int(n * frac)
        chunk = audio[a:a + SR * 30]
        if len(chunk) < SR * 5:
            continue
        lang, prob, _ = model.detect_language(chunk)
        votes[lang] = votes.get(lang, 0) + prob
    if not votes:
        return "en", 0.0
    total = sum(votes.values())
    hindi = sum(v for k, v in votes.items() if k in HINDI_LIKE)  # hi/ur/pa votes count together
    other = max(votes, key=lambda k: -1 if k in HINDI_LIKE else votes[k])
    if hindi >= votes.get(other, 0):
        return "hi", hindi / total
    return other, votes[other] / total


def transcribe(wav: Path, cache_dir: Path, quality: str = "balanced", sub_lang: str = "auto",
               progress=None, log=None) -> dict:
    """Full-video 'scan' transcript.

    Returns {"language", "mode", "duration", "segments":[{start,end,text,words}], "refine_model"}.
    """
    audio = load_wav(wav)
    duration = len(audio) / SR

    if sub_lang == "auto":
        detected, prob = detect_language(audio, log)
        mode = "hinglish" if detected in HINDI_LIKE else "en"
    else:
        detected, prob = ("hi" if sub_lang == "hinglish" else "en"), 1.0
        mode = sub_lang
    language = "hi" if mode == "hinglish" else ("en" if detected not in HINDI_LIKE else detected)
    if log:
        log(f"Spoken language: '{detected}' ({prob:.0%}) → subtitles: {'Hinglish' if mode == 'hinglish' else 'English'}")

    if mode == "hinglish":
        plan = (HINDI_PLAN_GPU if has_gpu() else HINDI_PLAN_CPU).get(quality, HINDI_PLAN_CPU["balanced"])
    else:
        plan = ENGLISH_PLAN.get(quality, ENGLISH_PLAN["balanced"])
    scan_model, refine_model = plan

    cache = cache_dir / f"transcript_{scan_model}_{mode}_v2.json"
    if cache.exists():
        if log:
            log("Using cached transcript.")
        result = json.loads(cache.read_text(encoding="utf-8"))
        result["refine_model"] = refine_model
        return result

    if log and refine_model:
        log(f"Hindi: quick scan with '{scan_model}' to find the best moments, then the chosen clips get "
            f"careful Hindi/Hinglish subtitles with '{refine_model}'.")
    model = _load(scan_model, log)
    segs = _run(model, audio, language, mode, beam=1, progress=progress, total=duration)
    result = {"language": detected, "mode": mode, "duration": duration, "segments": segs,
              "scan_model": scan_model}
    cache.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    result["refine_model"] = refine_model
    return result


def refine_words(wav: Path, cache_dir: Path, start: float, end: float, model_name: str, mode: str,
                 log=None, quality: str = "balanced") -> list[dict]:
    """Accurate word timings for one clip range (used for subtitles)."""
    beam = REFINE_BEAM.get(quality, 3)
    cache = cache_dir / f"refine3_{model_name}_{mode}_b{beam}_{start:.2f}_{end:.2f}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    audio = load_wav(wav)
    a, b = max(0.0, start - 1.0), end + 1.0  # small margin so edge words aren't cut
    chunk = audio[int(a * SR): int(b * SR)]
    model = _load(model_name, log)
    hindi = mode == "hinglish"
    language = "hi" if hindi else "en"
    segs = _run(model, chunk, language, mode, offset=a, beam=beam, prompt=HINDI_PROMPT if hindi else None)
    if hindi:
        segs = _fix_translated(model, audio, segs, mode, beam, log)
    words = [w for s in segs for w in s["words"]]
    cache.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return words


def _fix_translated(model, audio, segs, mode, beam, log=None):
    """Whisper sometimes outputs an English *translation* of Hindi speech. For every line that came
    out without any Hindi script, check what language is really spoken there; if it is Hindi,
    transcribe that line again (Hindi prompt, slight randomness) and keep the Hindi-script version."""
    fixed = 0
    for i, sg in enumerate(segs):
        if sg.get("deva") or len(sg["words"]) < 3:
            continue
        s0, s1 = max(0.0, sg["start"] - 0.2), sg["end"] + 0.2
        piece = audio[int(s0 * SR): int(s1 * SR)]
        if len(piece) < SR:
            continue
        try:
            lang, prob, all_probs = model.detect_language(piece)
        except Exception:
            continue
        hi_prob = sum(p for l, p in (all_probs or [(lang, prob)]) if l in HINDI_LIKE)
        en_prob = next((p for l, p in (all_probs or []) if l == "en"), prob if lang == "en" else 0.0)
        if hi_prob < max(0.35, en_prob * 0.8):
            continue  # really English (an English line inside a Hindi video) -> keep it
        for temp in (0.2, 0.5):
            redo = _run(model, piece, "hi", mode, offset=s0, beam=beam, prompt=HINDI_PROMPT, temperature=temp)
            if any(r.get("deva") for r in redo) and sum(len(r["words"]) for r in redo):
                words = [w for r in redo for w in r["words"]]
                segs[i] = {**sg, "words": words, "text": " ".join(w["text"] for w in words), "deva": True}
                fixed += 1
                break
    if fixed and log:
        log(f"Re-heard {fixed} line(s) that came out as English translation instead of Hinglish.")
    return segs

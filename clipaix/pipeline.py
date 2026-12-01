"""End-to-end job: link/file -> download -> transcribe -> highlights -> 9:16 clips."""
from __future__ import annotations

import json
import re
import threading
import time
import traceback
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from queue import Queue

from . import downloader, highlights, reframe, render, subtitles, transcriber
from .utils import OUTPUT, WORKSPACE, fmt_time, probe


@dataclass
class Job:
    id: str
    params: dict
    status: str = "queued"     # queued | running | done | error
    progress: float = 0.0
    stage: str = "Waiting in queue…"
    logs: list = field(default_factory=list)
    clips: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    error: str = ""
    created: float = field(default_factory=time.time)
    ctx: dict = field(default_factory=dict)  # per-clip render settings (for subtitle edits)

    def log(self, msg: str):
        self.logs.append(f"[{time.strftime('%H:%M:%S')}] {msg}")
        print(f"[{self.id}] {msg}", flush=True)

    def set(self, progress: float, stage: str | None = None):
        self.progress = round(max(self.progress, min(100.0, progress)), 1)
        if stage:
            self.stage = stage

    def to_dict(self):
        return {"id": self.id, "status": self.status, "progress": self.progress, "stage": self.stage,
                "logs": self.logs[-200:], "clips": self.clips, "meta": self.meta, "error": self.error,
                "params": self.params}


JOBS: dict[str, Job] = {}
_queue: "Queue[Job]" = Queue()


def submit(params: dict) -> Job:
    job = Job(id=uuid.uuid4().hex[:10], params=params)
    JOBS[job.id] = job
    _queue.put(job)
    return job


def _worker():
    while True:
        job = _queue.get()
        try:
            job.status = "running"
            run_job(job)
            job.status = "done"
            job.set(100, "Done! Your Shorts are ready 🎉")
        except Exception as e:  # noqa: BLE001
            job.status = "error"
            job.error = str(e)
            job.stage = "Failed"
            job.log("ERROR: " + str(e))
            traceback.print_exc()


threading.Thread(target=_worker, daemon=True).start()


def _load_previous_jobs():
    """Finished Shorts survive an app restart (read back from output/<job>/clips.json)."""
    for f in OUTPUT.glob("*/clips.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if d.get("status") != "done" and d.get("clips"):
                d["status"] = "done"
            job = Job(id=d["id"], params=d.get("params", {}), status="done", progress=100.0,
                      stage="Done! Your Shorts are ready 🎉", logs=d.get("logs", []), clips=d.get("clips", []),
                      meta=d.get("meta", {}))
            for c in job.clips:
                c["busy"] = False
            JOBS.setdefault(job.id, job)
        except Exception:
            continue


_load_previous_jobs()


def _slug(text: str, n: int = 40) -> str:
    s = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    return re.sub(r"[\s_-]+", "-", s)[:n].strip("-") or "clip"


def _default_title(text: str, video_title: str) -> str:
    first = re.split(r"(?<=[.!?।])\s", text.strip())[0] if text else ""
    first = first.strip().strip(".")
    if len(first) < 12:
        first = video_title
    if len(first) > 70:
        first = first[:67].rsplit(" ", 1)[0] + "…"
    return first


def run_job(job: Job):
    p = job.params
    out_dir = OUTPUT / job.id
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1) source -------------------------------------------------------------
    if p.get("file"):
        src = Path(p["file"])
        work = src.parent
        meta = {"title": p.get("file_title") or src.stem, "channel": "", "tags": [], "url": ""}
        job.log(f"Using uploaded file: {src.name}")
        job.set(20, "Video ready")
    else:
        job.set(1, "Downloading video from YouTube…")
        job.log(f"Downloading (max {p['source_quality']}p): {p['url']}")
        src, meta = downloader.download(
            p["url"], int(p["source_quality"]),
            progress=lambda f: job.set(1 + 19 * f, f"Downloading video… {int(f * 100)}%"),
            log=job.log,
        )
        work = src.parent
    info = probe(src)
    meta.update({"width": info["width"], "height": info["height"], "duration": info["duration"]})
    job.meta = meta
    job.log(f"Source: {info['width']}x{info['height']} @ {info['fps']:.0f}fps, {fmt_time(info['duration'])}")
    job.set(20, "Video ready")

    # 2) audio + transcript ------------------------------------------------
    job.set(21, "Extracting audio…")
    wav = transcriber.extract_audio(src, work / "audio16k.wav")
    job.set(24, "Listening to the video (AI transcription)…")
    job.log("Transcribing speech locally with Whisper — this is the slowest step on CPU.")
    tr = transcriber.transcribe(
        wav, work, p["whisper_quality"], p["sub_lang"],
        progress=lambda f: job.set(24 + 40 * f, f"Transcribing… {int(f * 100)}%"),
        log=job.log,
    )
    meta["language"] = tr["language"]
    meta["sub_mode"] = tr["mode"]

    # 3) highlights ----------------------------------------------------------
    job.set(65, "Finding the most viral moments…")
    rms = highlights.audio_rms(wav)
    picks = highlights.find_highlights(tr, rms, int(p["num_clips"]), float(p["clip_length"]),
                                       use_llm=p.get("use_llm", True), log=job.log)
    job.log(f"Selected {len(picks)} highlight(s).")
    all_words = [w for s in tr["segments"] for w in s["words"]]

    # 4) render each clip ------------------------------------------------------
    n = len(picks)
    for k, c in enumerate(picks, 1):
        base = 66 + 33 * (k - 1) / n
        job.set(base, f"Creating Short {k}/{n} (reframing to 9:16)…")
        start, end = c["start"], min(c["end"], info["duration"])
        name = f"short_{k:02d}"

        layout = p["layout"]
        crop, fits = None, None
        if layout in ("auto", "face"):
            an = reframe.analyse(src, start, end - start, info["width"], info["height"], log=job.log)
            ratio = an["ratio"]
            if layout == "auto" and ratio < 0.1:
                layout = "blur"
                job.log(f"Short {k}: no speaker visible ({ratio:.0%}) → full frame on blurred background.")
            else:
                shots = reframe.plan_shots(an, end - start, mode=layout)
                crop, _, _ = reframe.crop_filter(info["width"], info["height"], shots)
                fits = reframe.fit_ranges(shots, end - start)
                n_crop = sum(1 for s in shots if s[1] == "crop")
                job.log(f"Short {k}: {len(an['cuts'])} scene(s), face in {ratio:.0%} of frames → "
                        f"{n_crop} face-tracked shot(s), {len(fits)} full-frame shot(s).")
                layout = "face" if not fits else ("blur" if n_crop == 0 else "mixed")
        elif layout == "center":
            crop, _, _ = reframe.crop_filter(info["width"], info["height"], None)

        clip_words = all_words
        if tr.get("refine_model") and (p["sub_style"] != "none" or not c.get("title")):
            job.set(base + 33 / n * 0.1, f"Short {k}/{n}: high-accuracy subtitles ({tr['refine_model']})…")
            clip_words = transcriber.refine_words(wav, work, start, end, tr["refine_model"], tr["mode"], job.log,
                                                    p["whisper_quality"])
            c["text"] = " ".join(w["text"] for w in clip_words if start <= w["start"] < end) or c["text"]

        ass = None
        if p["sub_style"] != "none":
            ass = subtitles.build_ass(clip_words, start, end, p["sub_style"], out_dir / f"{name}.ass",
                                      p.get("sub_position", "lower"))
        job.set(base + 33 / n * 0.3, f"Rendering Short {k}/{n} with subtitles…")
        render.render_clip(src, info, start, end, out_dir, name, ass, layout, crop, p["export_res"], fits)

        title = c.get("title") or _default_title(c["text"], meta["title"])
        tags = c.get("hashtags") or []
        if "#shorts" not in [t.lower() for t in tags]:
            tags = tags + ["#shorts"]
        desc = (f"{title}\n\n{' '.join(tags)}\n\n"
                + (f"Full video: {meta['url']}\n" if meta.get("url") else "")
                + "Made with ClipAi-X (developed by Piyush)")
        local = [w for w in clip_words if w["end"] > start and w["start"] < end and w["text"].strip()]
        job.ctx[k] = {"src": src, "info": info, "start": start, "end": end, "out_dir": out_dir, "name": name,
                      "layout": layout, "crop": crop, "fits": fits, "export": p["export_res"],
                      "style": p["sub_style"] if p["sub_style"] != "none" else "viral",
                      "position": p.get("sub_position", "lower")}
        job.clips.append({
            "subs": _sub_lines(local, start), "version": 0, "busy": False,
            "index": k, "file": f"{name}.mp4", "thumb": f"{name}.jpg", "start": round(start, 2),
            "end": round(end, 2), "duration": round(end - start, 1), "range": f"{fmt_time(start)} – {fmt_time(end)}",
            "score": c["score"], "title": title, "description": desc, "tags": tags, "layout": layout,
            "text": c["text"][:600], "youtube": None,
        })
        job.log(f"Short {k} ready: {fmt_time(start)}–{fmt_time(end)} — “{title}”")

    (out_dir / "clips.json").write_text(json.dumps(job.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def _sub_lines(words: list[dict], clip_start: float, max_words: int = 7) -> list[dict]:
    """Group words into short editable lines (times relative to the clip)."""
    lines, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w["start"] - cur[-1]["end"] > 0.7):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return [{"start": round(max(0.0, l[0]["start"] - clip_start), 2), "end": round(l[-1]["end"] - clip_start, 2),
             "text": " ".join(w["text"] for w in l)} for l in lines]


def _words_from_lines(lines: list[dict]) -> list[dict]:
    """Spread each edited line's words over that line's time span (by word length)."""
    words = []
    for ln in lines:
        toks = str(ln.get("text", "")).split()
        a, b = float(ln["start"]), float(ln["end"])
        if not toks or b <= a:
            continue
        weights = [len(t) + 2 for t in toks]
        total, t = sum(weights), a
        for tok, wgt in zip(toks, weights):
            d = (b - a) * wgt / total
            words.append({"start": round(t, 3), "end": round(t + d, 3), "text": tok})
            t += d
    return words


def resubtitle(job: Job, index: int, lines: list[dict], style: str | None = None):
    """Re-render one Short with user-corrected subtitles (runs in a background thread)."""
    clip = next(c for c in job.clips if c["index"] == index)
    cx = job.ctx[index]
    clip["busy"] = True

    def work():
        try:
            st = style or cx["style"]
            words = _words_from_lines(lines)  # clip-relative times
            ass = None
            if st != "none":
                ass = subtitles.build_ass(words, 0.0, cx["end"] - cx["start"], st,
                                          cx["out_dir"] / f"{cx['name']}.ass", cx["position"])
            render.render_clip(cx["src"], cx["info"], cx["start"], cx["end"], cx["out_dir"], cx["name"], ass,
                               cx["layout"], cx["crop"], cx["export"], cx["fits"])
            clip["subs"] = [{"start": float(l["start"]), "end": float(l["end"]), "text": str(l.get("text", ""))}
                            for l in lines]
            clip["version"] += 1
            job.log(f"Short {index}: re-rendered with your subtitle edits.")
        except Exception as e:  # noqa: BLE001
            job.log(f"Short {index}: re-render failed: {e}")
        finally:
            clip["busy"] = False

    threading.Thread(target=work, daemon=True).start()


def zip_job(job: Job) -> Path:
    out_dir = OUTPUT / job.id
    z = out_dir / f"ClipAi-X_{_slug(job.meta.get('title', 'shorts'))}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as zf:
        for c in job.clips:
            zf.write(out_dir / c["file"], c["file"])
        zf.writestr("titles.txt", "\n\n".join(f"{c['file']}\n{c['description']}" for c in job.clips))
    return z


def save_upload(file_storage) -> Path:
    import hashlib

    d = WORKSPACE / ("upload_" + hashlib.md5((file_storage.filename + str(time.time())).encode()).hexdigest()[:10])
    d.mkdir(parents=True, exist_ok=True)
    ext = Path(file_storage.filename).suffix or ".mp4"
    path = d / f"source{ext}"
    file_storage.save(path)
    return path

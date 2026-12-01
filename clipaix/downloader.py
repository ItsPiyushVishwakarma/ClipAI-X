"""YouTube download via yt-dlp (supports up to 4K / 8K)."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import yt_dlp

from .utils import CRED_DIR, WORKSPACE, ffmpeg

COOKIES = CRED_DIR / "cookies.txt"  # optional: helps when YouTube says "confirm you're not a bot"


def video_key(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else hashlib.md5(url.encode()).hexdigest()[:12]


def download(url: str, max_height: int, progress=None, log=None) -> tuple[Path, dict]:
    """Download best video <= max_height + best audio. Cached per video & quality."""
    key = video_key(url)
    work = WORKSPACE / key
    work.mkdir(parents=True, exist_ok=True)
    tag = "best" if max_height <= 0 else f"{max_height}p"

    existing = [p for p in work.glob(f"source_{tag}.*") if p.suffix not in (".part", ".ytdl", ".json")]
    info_file = work / f"info_{tag}.json"
    if existing and info_file.exists():
        import json
        if log:
            log("Using cached download (already downloaded earlier).")
        return existing[0], json.loads(info_file.read_text(encoding="utf-8"))

    fmt = (
        "bv*+ba/b"
        if max_height <= 0
        else f"bv*[height<={max_height}]+ba/b[height<={max_height}]/bv*+ba/b"
    )

    def hook(d):
        if progress and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                progress(d.get("downloaded_bytes", 0) / total)

    opts = {
        "format": fmt,
        "format_sort": ["res", "fps", "hdr:12", "vcodec", "acodec"],
        "outtmpl": str(work / f"source_{tag}.%(ext)s"),
        "merge_output_format": "mkv",
        "ffmpeg_location": str(Path(ffmpeg()).parent),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [hook],
        "concurrent_fragment_downloads": 4,
        "retries": 5,
    }
    if COOKIES.exists():
        opts["cookiefile"] = str(COOKIES)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        files = [Path(d["filepath"]) for d in info.get("requested_downloads", []) if d.get("filepath")]
    src = files[0] if files else next(p for p in work.glob(f"source_{tag}.*") if p.suffix != ".part")

    meta = {
        "id": info.get("id", key),
        "title": info.get("title", "video"),
        "channel": info.get("channel") or info.get("uploader") or "",
        "duration": info.get("duration") or 0,
        "height": info.get("height") or 0,
        "tags": (info.get("tags") or [])[:15],
        "url": url,
    }
    import json
    info_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return src, meta

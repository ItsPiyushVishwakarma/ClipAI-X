"""Shared helpers: paths, locating ffmpeg, running commands, probing media."""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252; never crash on emoji/arrows
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT / "bin"
FONTS_DIR = ROOT / "fonts"
WORKSPACE = ROOT / "workspace"   # cached downloads + transcripts
OUTPUT = ROOT / "output"         # finished clips
CRED_DIR = ROOT / "credentials"  # YouTube OAuth files

for _d in (WORKSPACE, OUTPUT, CRED_DIR, FONTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Make bundled tools (bin/ffmpeg, venv's deno for yt-dlp) visible on PATH.
os.environ["PATH"] = os.pathsep.join(
    [str(BIN_DIR), str(Path(sys.executable).parent), os.environ.get("PATH", "")]
)

_NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # hide console windows on Windows


def _exe(name: str) -> str:
    return name + (".exe" if os.name == "nt" else "")


@lru_cache(maxsize=None)
def find_tool(name: str) -> str:
    """Find ffmpeg / ffprobe: PATH, ./bin, or a winget install."""
    found = shutil.which(name)
    if found:
        return found
    candidates = [BIN_DIR / _exe(name)]
    candidates += [Path(p) for p in glob.glob(str(BIN_DIR / "**" / _exe(name)), recursive=True)]
    if os.name == "nt":
        la = os.environ.get("LOCALAPPDATA", "")
        candidates.append(Path(la) / "Microsoft" / "WinGet" / "Links" / _exe(name))
        candidates += [
            Path(p)
            for p in glob.glob(
                os.path.join(la, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "**", _exe(name)),
                recursive=True,
            )
        ]
    for c in candidates:
        if c.exists():
            return str(c)
    raise RuntimeError(
        f"{name} not found. Run setup again (setup.bat on Windows / setup.sh on Mac-Linux)."
    )


def ffmpeg() -> str:
    return find_tool("ffmpeg")


def ffprobe() -> str:
    return find_tool("ffprobe")


def run(cmd: list[str], cwd: str | Path | None = None, capture_stdout: bool = False) -> subprocess.CompletedProcess:
    """Run a command, raising a readable error with the stderr tail on failure."""
    proc = subprocess.run(
        [str(c) for c in cmd],
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE if capture_stdout else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=_NO_WINDOW,
    )
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", "replace")[-1500:]
        raise RuntimeError(f"Command failed ({Path(str(cmd[0])).name}):\n{tail}")
    return proc


def probe(path: str | Path) -> dict:
    """Return width, height, fps, duration, has_audio of a media file."""
    out = run(
        [ffprobe(), "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
        capture_stdout=True,
    ).stdout
    data = json.loads(out)
    v = next((s for s in data["streams"] if s.get("codec_type") == "video"), None)
    if v is None:
        raise RuntimeError("No video stream found in the source file.")
    num, _, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").partition("/")
    try:
        fps = float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    w, h = int(v["width"]), int(v["height"])
    # respect rotation metadata (phone videos)
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = abs(int(sd["rotation"]))
    if rot in (90, 270):
        w, h = h, w
    return {
        "width": w,
        "height": h,
        "fps": fps if 1 < fps < 241 else 30.0,
        "duration": float(data["format"].get("duration") or v.get("duration") or 0),
        "has_audio": any(s.get("codec_type") == "audio" for s in data["streams"]),
    }


def even(x: float) -> int:
    v = int(round(x))
    return v - (v % 2)


@lru_cache(maxsize=None)
def nvenc_available() -> bool:
    """True if an NVIDIA GPU encoder works (much faster 2K/4K exports)."""
    try:
        run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=s=256x256:d=0.1",
             "-frames:v", "1", "-c:v", "h264_nvenc", "-f", "null", "-"])
        return True
    except Exception:
        return False


def fmt_time(sec: float) -> str:
    sec = max(0, int(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

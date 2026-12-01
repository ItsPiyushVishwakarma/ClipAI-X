"""Setup helper: fetch FFmpeg (if missing), subtitle fonts and the default Whisper model.

Run by setup.bat / setup.sh. Safe to re-run.
"""
from __future__ import annotations

import io
import os
import platform
import shutil
import sys
import zipfile
from pathlib import Path

import requests

for _s in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252; never crash on emoji/arrows
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin"
FONTS = ROOT / "fonts"

FONT_URLS = {
    "Poppins-ExtraBold.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-ExtraBold.ttf",
    "Poppins-Bold.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/poppins/Poppins-Bold.ttf",
    "Anton-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/anton/Anton-Regular.ttf",
}
FFMPEG_ZIP = {
    "Windows": "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
}


def have_ffmpeg() -> bool:
    sys.path.insert(0, str(ROOT))
    try:
        from clipaix.utils import find_tool
        find_tool("ffmpeg"); find_tool("ffprobe")
        return True
    except Exception:
        return False


def get_ffmpeg():
    if have_ffmpeg():
        print("✓ FFmpeg found")
        return
    system = platform.system()
    if system not in FFMPEG_ZIP:
        print("✗ FFmpeg not found. Install it:\n   Ubuntu/Debian: sudo apt install ffmpeg\n   macOS: brew install ffmpeg")
        return
    print("↓ Downloading FFmpeg (≈140 MB, from github.com/BtbN/FFmpeg-Builds)…")
    r = requests.get(FFMPEG_ZIP[system], stream=True, timeout=60)
    r.raise_for_status()
    buf = io.BytesIO()
    total = int(r.headers.get("content-length", 0))
    for chunk in r.iter_content(1 << 20):
        buf.write(chunk)
        if total:
            print(f"\r   {buf.tell() * 100 // total}%", end="", flush=True)
    print()
    BIN.mkdir(exist_ok=True)
    with zipfile.ZipFile(buf) as z:
        for name in z.namelist():
            base = os.path.basename(name)
            if base in ("ffmpeg.exe", "ffprobe.exe"):
                with z.open(name) as src, open(BIN / base, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    print("✓ FFmpeg installed to ./bin")


def get_fonts():
    FONTS.mkdir(exist_ok=True)
    for name, url in FONT_URLS.items():
        p = FONTS / name
        if p.exists() and p.stat().st_size > 10_000:
            continue
        try:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
            p.write_bytes(r.content)
            print(f"✓ Font {name}")
        except Exception as e:  # fonts are optional (falls back to system font)
            print(f"! Could not download font {name}: {e}")
    print("✓ Subtitle fonts ready")


FACE_MODEL = ("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/"
              "face_detection_yunet_2023mar.onnx")


def get_face_model():
    dst = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
    if dst.exists() and dst.stat().st_size > 100_000:
        print("✓ Face-tracking model present")
        return
    try:
        dst.parent.mkdir(exist_ok=True)
        r = requests.get(FACE_MODEL, timeout=60)
        r.raise_for_status()
        dst.write_bytes(r.content)
        print("✓ Face-tracking model ready (YuNet)")
    except Exception as e:
        print(f"! Face model will download on first use ({e})")


def get_whisper():
    try:
        from faster_whisper import WhisperModel
        print("↓ Preparing default speech model (Whisper 'small', ≈500 MB, first time only)…")
        WhisperModel("small", device="cpu", compute_type="int8")
        print("✓ Whisper model ready")
    except Exception as e:
        print(f"! Whisper model will download on first use ({e})")


if __name__ == "__main__":
    get_ffmpeg()
    get_fonts()
    get_face_model()
    if "--no-model" not in sys.argv:
        get_whisper()
    print("\nSetup complete. Start ClipAi-X with run.bat (Windows) or ./run.sh (Mac/Linux).")

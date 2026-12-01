"""16:9 -> 9:16 smart reframing.

1. Samples frames (4 fps) and finds faces with OpenCV's YuNet deep-learning detector
   (much more reliable than old Haar cascades: side faces, small faces, dark scenes).
2. Detects scene cuts, so the virtual camera jumps exactly on the cut instead of drifting.
3. Per scene: a speaker is visible -> crop that follows the face;
   nobody visible (wide shot, B-roll, text) -> full frame on a blurred background,
   so nothing important is cut off and you never get "half a person".
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np

from .utils import ROOT, _NO_WINDOW, even, ffmpeg

YUNET_PATH = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
YUNET_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/"
             "face_detection_yunet_2023mar.onnx")
FPS = 4.0
AW = 640  # analysis width

_yunet = None
_haar = None


def ensure_model(log=None) -> bool:
    if YUNET_PATH.exists() and YUNET_PATH.stat().st_size > 100_000:
        return True
    try:
        import requests

        YUNET_PATH.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(YUNET_URL, timeout=60)
        r.raise_for_status()
        YUNET_PATH.write_bytes(r.content)
        return True
    except Exception as e:
        if log:
            log(f"Face model download failed ({e.__class__.__name__}); using basic detector.")
        return False


def _detect_faces(img) -> list[tuple[float, float, float, float, float]]:
    """-> [(x, y, w, h, score)] in pixels of img."""
    global _yunet, _haar
    h, w = img.shape[:2]
    if _yunet is None and YUNET_PATH.exists() and hasattr(cv2, "FaceDetectorYN"):
        _yunet = cv2.FaceDetectorYN.create(str(YUNET_PATH), "", (w, h), 0.6, 0.3, 50)
    if _yunet is not None:
        _yunet.setInputSize((w, h))
        _, faces = _yunet.detect(img)
        if faces is None:
            return []
        return [(f[0], f[1], f[2], f[3], float(f[14])) for f in faces]
    if _haar is None:  # fallback
        _haar = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    return [(x, y, fw, fh, 0.7) for x, y, fw, fh in _haar.detectMultiScale(gray, 1.1, 6, minSize=(h // 12, h // 12))]


def _frames(src, start: float, dur: float, sw: int, sh: int):
    ah = even(AW * sh / sw)
    cmd = [ffmpeg(), "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src),
           "-an", "-vf", f"fps={FPS},scale={AW}:{ah}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW).stdout
    size = AW * ah * 3
    for k in range(len(raw) // size):
        yield np.frombuffer(raw[k * size:(k + 1) * size], np.uint8).reshape(ah, AW, 3)


def _hist(img):
    hsv = cv2.cvtColor(cv2.resize(img, (160, 90)), cv2.COLOR_BGR2HSV)
    h = cv2.calcHist([hsv], [0, 1], None, [16, 8], [0, 180, 0, 256])
    return cv2.normalize(h, h).flatten()


def analyse(src, start: float, dur: float, sw: int, sh: int, log=None) -> dict:
    """-> {"frames": [(t, cx|None, face_h)], "cuts": [t,...], "ratio": float}"""
    ensure_model(log)
    frames, cuts, prev_h, prev_cx = [], [0.0], None, None
    for k, img in enumerate(_frames(src, start, dur, sw, sh)):
        t = k / FPS
        hist = _hist(img)
        if prev_h is not None and cv2.compareHist(prev_h, hist, cv2.HISTCMP_CORREL) < 0.6 and t - cuts[-1] >= 0.75:
            cuts.append(max(0.0, t - 0.5 / FPS))  # cut happened between the two samples
            prev_cx = None
        prev_h = hist
        ih, iw = img.shape[:2]
        faces = [f for f in _detect_faces(img) if f[3] >= ih * 0.07]  # ignore tiny background faces
        if faces:
            def weight(f):  # big, confident, and (within a scene) close to the last speaker
                cx = (f[0] + f[2] / 2) / iw
                near = 1.0 if prev_cx is None else 1.0 - min(0.6, abs(cx - prev_cx))
                return f[2] * f[3] * f[4] * near
            f = max(faces, key=weight)
            cx = (f[0] + f[2] / 2) / iw
            prev_cx = cx
            frames.append((t, cx, f[3] / ih))
        else:
            frames.append((t, None, 0.0))
    hits = sum(1 for _, c, _ in frames if c is not None)
    return {"frames": frames, "cuts": cuts, "ratio": hits / len(frames) if frames else 0.0}


def plan_shots(an: dict, dur: float, mode: str = "auto", thresh: float = 0.08, min_hold: float = 1.2):
    """-> [(t_start, kind, cx)] where kind is 'crop' or 'fit' (full frame on blur)."""
    frames, cuts = an["frames"], an["cuts"] + [dur + 1]
    shots = []
    last_cx = next((c for _, c, _ in frames if c is not None), 0.5)
    for a, b in zip(cuts[:-1], cuts[1:]):
        sc = [(t, c) for t, c, _ in frames if a <= t < b]
        if not sc:
            continue
        found = [c for _, c in sc if c is not None]
        face_share = len(found) / len(sc)
        if mode == "auto" and face_share < 0.4:
            shots.append((a, "fit", 0.5))
            continue
        # follow the face inside this scene with a few stable positions
        vals, cur = [], (found[0] if found else last_cx)
        for _, c in sc:
            cur = c if c is not None else cur
            vals.append(cur)
        arr = np.array(vals)
        smooth = np.array([np.median(arr[max(0, i - 3): i + 4]) for i in range(len(arr))])
        shots.append((a, "crop", float(smooth[0])))
        cand = None
        for (t, _), v in zip(sc, smooth):
            if abs(v - shots[-1][2]) > thresh:
                cand = t if cand is None else cand
                if t - cand >= 0.5 and t - shots[-1][0] >= min_hold:
                    shots.append((cand, "crop", float(v)))
                    cand = None
            else:
                cand = None
        last_cx = float(smooth[-1])
    if not shots:
        shots = [(0.0, "fit" if mode == "auto" else "crop", 0.5)]
    # merge neighbours that are the same
    merged = [shots[0]]
    for s in shots[1:]:
        p = merged[-1]
        if s[1] == p[1] and (s[1] == "fit" or abs(s[2] - p[2]) <= thresh / 2):
            continue
        merged.append(s)
    merged[0] = (0.0, merged[0][1], merged[0][2])
    while len(merged) > 60:  # keep the ffmpeg expression small
        merged = merged[:1] + [m for i, m in enumerate(merged[1:]) if i % 2]
    return merged


def crop_geometry(sw: int, sh: int):
    cw, ch = even(sh * 9 / 16), even(sh)
    if cw > sw:  # source is narrower than 9:16
        cw, ch = even(sw), even(min(sh, sw * 16 / 9))
    return cw, ch


def crop_filter(sw: int, sh: int, shots=None) -> tuple[str, int, int]:
    """'crop=...' for a 9:16 window; x follows the crop shots (or the centre)."""
    cw, ch = crop_geometry(sw, sh)
    maxx = sw - cw

    def px(cx):
        return max(0, min(maxx, even(cx * sw - cw / 2)))

    y = even((sh - ch) / 2)
    shots = [s for s in (shots or []) if s[1] == "crop"]
    if not shots:
        return f"crop={cw}:{ch}:{even(maxx / 2)}:{y}", cw, ch
    expr = str(px(shots[-1][2]))
    for idx in range(len(shots) - 2, -1, -1):
        expr = f"if(lt(t\\,{shots[idx + 1][0]:.2f})\\,{px(shots[idx][2])}\\,{expr})"
    return f"crop={cw}:{ch}:{expr}:{y}", cw, ch


def fit_ranges(shots, dur: float) -> list[tuple[float, float]]:
    """Time ranges that should use the full-frame (blur) layout."""
    out = []
    for i, (t, kind, _) in enumerate(shots):
        if kind == "fit":
            out.append((t, shots[i + 1][0] if i + 1 < len(shots) else dur + 1))
    return out

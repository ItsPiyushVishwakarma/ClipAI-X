"""Stylish animated word-by-word subtitles (ASS format, burned in by ffmpeg/libass)."""
from __future__ import annotations

from pathlib import Path

# ASS colours are &HAABBGGRR
STYLES = {
    "viral": {  # bold white, active word yellow + pop (popular "Hormozi" style)
        "label": "Viral Yellow", "font": "Poppins ExtraBold", "size": 98, "upper": True,
        "primary": "&H00FFFFFF", "active": "&H0000E5FF", "outline": "&H00000000", "back": "&H80000000",
        "bord": 7, "shadow": 3, "pop": 115, "words": 3, "box": False,
    },
    "karaoke": {
        "label": "Karaoke Green", "font": "Poppins ExtraBold", "size": 96, "upper": True,
        "primary": "&H00FFFFFF", "active": "&H0033FF39", "outline": "&H00000000", "back": "&H80000000",
        "bord": 6, "shadow": 2, "pop": 120, "words": 3, "box": False,
    },
    "fire": {
        "label": "Fire Orange", "font": "Anton", "size": 124, "upper": True,
        "primary": "&H00FFFFFF", "active": "&H00006BFF", "outline": "&H00101010", "back": "&H80000000",
        "bord": 6, "shadow": 4, "pop": 118, "words": 2, "box": False,
    },
    "neon": {
        "label": "Neon Glow", "font": "Poppins ExtraBold", "size": 92, "upper": False,
        "primary": "&H00FFFFFF", "active": "&H00FFFF00", "outline": "&H00FF00C8", "back": "&H00000000",
        "bord": 4, "shadow": 0, "pop": 112, "words": 3, "box": False, "blur": 3,
    },
    "clean": {  # white text on a soft dark box, no animation
        "label": "Clean Box", "font": "Poppins Bold", "size": 70, "upper": False,
        "primary": "&H00FFFFFF", "active": "&H00FFFFFF", "outline": "&H00000000", "back": "&H99000000",
        "bord": 14, "shadow": 0, "pop": 100, "words": 5, "box": True,
    },
}

PLAY_W, PLAY_H = 1080, 1920


def _ts(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _esc(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def _chunks(words: list[dict], max_words: int, max_chars: int = 22) -> list[list[dict]]:
    out, cur = [], []
    for w in words:
        too_long = len(" ".join(x["text"] for x in cur + [w])) > max_chars and cur
        gap = cur and w["start"] - cur[-1]["end"] > 0.6
        if cur and (len(cur) >= max_words or too_long or gap):
            out.append(cur)
            cur = []
        cur.append(w)
        if w["text"].endswith((".", "?", "!", ",", "।")):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def build_ass(words: list[dict], clip_start: float, clip_end: float, style: str, out_path: Path,
              position: str = "lower") -> Path:
    st = STYLES.get(style, STYLES["viral"])
    local = []
    for w in words:
        if w["end"] <= clip_start or w["start"] >= clip_end:
            continue
        t = w["text"].strip()
        if not t:
            continue
        local.append({"start": max(0.0, w["start"] - clip_start), "end": min(clip_end, w["end"]) - clip_start,
                      "text": t.upper() if st["upper"] else t})

    margin_v = {"lower": 560, "middle": 860, "bottom": 300}.get(position, 560)
    border_style = 3 if st["box"] else 1
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {PLAY_W}
PlayResY: {PLAY_H}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{st['font']},{st['size']},{st['primary']},{st['active']},{st['outline'] if not st['box'] else st['back']},{st['back']},-1,0,0,0,100,100,1,0,{border_style},{st['bord']},{st['shadow']},2,70,70,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    chunks = _chunks(local, st["words"])
    blur = f"\\blur{st['blur']}" if st.get("blur") else ""
    for ci, chunk in enumerate(chunks):
        c_start = chunk[0]["start"]
        c_end = chunk[-1]["end"]
        nxt = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else None
        if nxt is not None and nxt - c_end < 0.35:
            c_end = nxt  # no flicker between close chunks
        else:
            c_end += 0.2
        if st["box"] or st["pop"] == 100:
            text = " ".join(_esc(w["text"]) for w in chunk)
            lines.append(f"Dialogue: 0,{_ts(c_start)},{_ts(c_end)},Main,,0,0,0,,{{{blur}\\fad(60,40)}}{text}")
            continue
        for wi, w in enumerate(chunk):
            w_start = c_start if wi == 0 else w["start"]
            w_end = chunk[wi + 1]["start"] if wi + 1 < len(chunk) else c_end
            if w_end <= w_start:
                continue
            parts = []
            for k, x in enumerate(chunk):
                t = _esc(x["text"])
                if k == wi:
                    p = st["pop"]
                    parts.append(
                        f"{{\\c{st['active']}&\\fscx{p - 8}\\fscy{p - 8}\\t(0,90,\\fscx{p}\\fscy{p})"
                        f"\\t(90,180,\\fscx{p - 5}\\fscy{p - 5})}}{t}{{\\c{st['primary']}&\\fscx100\\fscy100}}"
                    )
                else:
                    parts.append(t)
            intro = "\\fad(40,0)" if wi == 0 else ""
            lines.append(
                f"Dialogue: 0,{_ts(w_start)},{_ts(w_end)},Main,,0,0,0,,{{{blur}{intro}}}" + " ".join(parts)
            )
    out_path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8-sig")
    return out_path

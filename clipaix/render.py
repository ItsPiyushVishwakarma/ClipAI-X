"""Render one 9:16 Short with ffmpeg: reframe + burned subtitles + loudness normalisation."""
from __future__ import annotations

import os
from pathlib import Path

from .utils import FONTS_DIR, even, ffmpeg, nvenc_available, run

RESOLUTIONS = {  # export resolution for 9:16
    "720": (720, 1280),
    "1080": (1080, 1920),
    "1440": (1440, 2560),  # 2K
    "2160": (2160, 3840),  # 4K
}


def _encoder_args(height: int) -> list[str]:
    if nvenc_available():
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "19",
                "-b:v", "0", "-pix_fmt", "yuv420p", "-profile:v", "high"]
    preset = "medium" if height <= 1920 else "faster"
    return ["-c:v", "libx264", "-preset", preset, "-crf", "18", "-pix_fmt", "yuv420p", "-profile:v", "high"]


def render_clip(src: Path, info: dict, start: float, end: float, out_dir: Path, name: str,
                ass_file: Path | None, layout: str, crop: str | None, export: str = "1080",
                fit_ranges: list | None = None) -> Path:
    W, H = RESOLUTIONS.get(export, RESOLUTIONS["1080"])
    sw, sh = info["width"], info["height"]
    fps = min(60.0, info["fps"])

    vertical_source = sw / sh <= 9 / 16 + 0.02
    if vertical_source:
        video = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,"
                 f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    else:
        bw, bh = even(W / 4), even(H / 4)
        blur = (f"[bg]scale={bw}:{bh}:force_original_aspect_ratio=increase,crop={bw}:{bh},"
                f"boxblur=10:2,scale={W}:{H},eq=brightness=-0.08,setsar=1[bgb];"
                f"[fg]scale={W}:-2:flags=lanczos,setsar=1[fgs];"
                f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2")
        if layout == "blur" or not crop:
            video = "[0:v]split=2[bg][fg];" + blur
        elif fit_ranges:  # mixed: follow the face, full frame when nobody is on screen
            en = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in fit_ranges)
            video = (f"[0:v]split=3[bg][fg][cr];{blur}[fit];"
                     f"[cr]{crop},scale={W}:{H}:flags=lanczos,setsar=1[crp];"
                     f"[crp][fit]overlay=0:0:enable='{en}'")
        else:
            video = f"[0:v]{crop},scale={W}:{H}:flags=lanczos,setsar=1"

    if ass_file is not None:
        # paths relative to cwd => no Windows drive-letter escaping problems inside the filtergraph
        fonts_rel = os.path.relpath(FONTS_DIR, out_dir).replace("\\", "/")
        video += f",subtitles={ass_file.name}:fontsdir={fonts_rel}"
    video += f",fps={fps:.3f}[vout]"

    graph = video
    maps = ["-map", "[vout]"]
    if info.get("has_audio", True):
        graph += ";[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]"
        maps += ["-map", "[aout]"]

    out = out_dir / f"{name}.mp4"
    cmd = [ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
           "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(src),
           "-filter_complex", graph, *maps, *_encoder_args(H),
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out.name]
    run(cmd, cwd=out_dir)

    thumb = out_dir / f"{name}.jpg"
    run([ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{min(1.5, (end - start) / 2):.2f}", "-i", out.name,
         "-frames:v", "1", "-vf", "scale=360:-2", thumb.name], cwd=out_dir)
    return out

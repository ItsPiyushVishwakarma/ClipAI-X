"""ClipAi-X — local web app.  Developed by Piyush.

Run:  python app.py   (or run.bat / run.sh)   then open http://127.0.0.1:7860
"""
from __future__ import annotations

import os
import sys
import threading
import uuid
import webbrowser

from flask import Flask, abort, jsonify, render_template, request, send_from_directory

from clipaix import APP_NAME, APP_VERSION, AUTHOR, pipeline, uploader
from clipaix.highlights import ollama_model
from clipaix.render import RESOLUTIONS
from clipaix.subtitles import STYLES
from clipaix.utils import OUTPUT, ffmpeg, nvenc_available

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 ** 3  # allow big local video files
app.secret_key = os.urandom(32)

UPLOADS: dict[str, dict] = {}

# ---- optional password (set CLIPAIX_PASSWORD) — required whenever ClipAi-X is shared by a public link
PASSWORD = os.environ.get("CLIPAIX_PASSWORD", "")
LOGIN_PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ClipAi-X — sign in</title><link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png"><meta name="apple-mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#0b0b12"><style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0b12;color:#fff;font:16px system-ui,sans-serif}
form{background:#15151f;border:1px solid #2a2a3a;border-radius:18px;padding:28px;width:min(340px,88vw)}
h1{margin:0 0 4px;font-size:24px}p{color:#9a9ab0;margin:0 0 18px;font-size:14px}
input,button{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;font-size:16px}
input{background:#0b0b12;border:1px solid #2a2a3a;color:#fff;margin-bottom:12px}
button{border:0;color:#fff;font-weight:700;background:linear-gradient(90deg,#ff3d7f,#7b5cff)}.e{color:#ff6b8a}
</style></head><body><form method="post" action="/login"><h1>✂ ClipAi-X</h1><p>Developed by Piyush</p>
{msg}<input type="password" name="password" placeholder="Password" autofocus required>
<button>Open ClipAi-X</button></form></body></html>"""


@app.before_request
def _require_password():
    from flask import session

    if (not PASSWORD or session.get("ok") or request.path in ("/login", "/manifest.webmanifest", "/sw.js")
            or request.path.startswith("/static/")):
        return None
    if request.path.startswith(("/api/", "/files/")):
        return jsonify({"error": "Please sign in again."}), 401
    return LOGIN_PAGE.replace("{msg}", ""), 401


@app.get("/manifest.webmanifest")
def manifest():  # "Add to Home Screen" on iPhone / Android
    return send_from_directory(app.static_folder, "manifest.webmanifest", mimetype="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    r = send_from_directory(app.static_folder, "sw.js", mimetype="text/javascript")
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.route("/login", methods=["GET", "POST"])
def login():
    import hmac
    import time

    from flask import redirect, session

    if request.method == "POST":
        if PASSWORD and hmac.compare_digest(request.form.get("password", ""), PASSWORD):
            session["ok"] = True
            session.permanent = True
            return redirect("/")
        time.sleep(1.0)  # slow down guessing
        return LOGIN_PAGE.replace("{msg}", '<p class="e">Wrong password.</p>'), 401
    return LOGIN_PAGE.replace("{msg}", "")


@app.route("/")
def index():
    return render_template("index.html", app_name=APP_NAME, version=APP_VERSION, author=AUTHOR,
                           styles={k: v["label"] for k, v in STYLES.items()})


@app.get("/api/system")
def system():
    try:
        ff = bool(ffmpeg())
    except Exception:
        ff = False
    gpu = False
    try:
        import ctranslate2
        gpu = ctranslate2.get_cuda_device_count() > 0
    except Exception:
        pass
    return jsonify({
        "ffmpeg": ff, "gpu_whisper": gpu, "gpu_encoder": nvenc_available() if ff else False,
        "ollama": ollama_model(), "youtube": uploader.status(),
    })


def _opt(name, default, allowed=None):
    v = request.form.get(name, default)
    return v if (allowed is None or v in allowed) else default


@app.post("/api/jobs")
def create_job():
    url = (request.form.get("url") or "").strip()
    f = request.files.get("file")
    if not url and not (f and f.filename):
        return jsonify({"error": "Paste a YouTube link or choose a video file."}), 400
    params = {
        "url": url,
        "num_clips": max(1, min(15, int(request.form.get("num_clips", 5)))),
        "clip_length": max(15, min(180, int(request.form.get("clip_length", 60)))),
        "source_quality": _opt("source_quality", "2160", {"720", "1080", "1440", "2160", "0"}),
        "export_res": _opt("export_res", "1080", set(RESOLUTIONS)),
        "sub_lang": _opt("sub_lang", "auto", {"auto", "en", "hinglish"}),
        "sub_style": _opt("sub_style", "viral", set(STYLES) | {"none"}),
        "sub_position": _opt("sub_position", "lower", {"lower", "middle", "bottom"}),
        "layout": _opt("layout", "auto", {"auto", "face", "center", "blur"}),
        "whisper_quality": _opt("whisper_quality", "balanced", {"fast", "balanced", "best"}),
        "use_llm": request.form.get("use_llm", "1") == "1",
    }
    if f and f.filename:
        params["file"] = str(pipeline.save_upload(f))
        params["file_title"] = os.path.splitext(f.filename)[0]
        params["url"] = ""
    job = pipeline.submit(params)
    return jsonify({"id": job.id})


@app.get("/api/jobs/<job_id>")
def job_status(job_id):
    job = pipeline.JOBS.get(job_id)
    if not job:
        abort(404)
    return jsonify(job.to_dict())


@app.post("/api/jobs/<job_id>/clips/<int:idx>")
def edit_clip(job_id, idx):
    job = pipeline.JOBS.get(job_id) or abort(404)
    clip = next((c for c in job.clips if c["index"] == idx), None) or abort(404)
    data = request.get_json(force=True)
    for k in ("title", "description"):
        if k in data:
            clip[k] = str(data[k])
    return jsonify(clip)


@app.post("/api/jobs/<job_id>/clips/<int:idx>/subtitles")
def edit_subtitles(job_id, idx):
    job = pipeline.JOBS.get(job_id) or abort(404)
    clip = next((c for c in job.clips if c["index"] == idx), None) or abort(404)
    if idx not in job.ctx:
        return jsonify({"error": "This Short was made before a restart; create it again to edit subtitles."}), 409
    if clip.get("busy"):
        return jsonify({"error": "Already re-rendering this Short."}), 409
    data = request.get_json(force=True)
    lines = data.get("lines") or []
    if not isinstance(lines, list):
        abort(400)
    pipeline.resubtitle(job, idx, lines, data.get("style"))
    return jsonify({"ok": True})


@app.get("/files/<job_id>/<path:name>")
def files(job_id, name):
    if not job_id.isalnum():
        abort(404)
    as_dl = request.args.get("download") == "1"
    return send_from_directory(OUTPUT / job_id, name, as_attachment=as_dl)


@app.get("/api/jobs/<job_id>/zip")
def zip_all(job_id):
    job = pipeline.JOBS.get(job_id) or abort(404)
    z = pipeline.zip_job(job)
    return send_from_directory(z.parent, z.name, as_attachment=True)


# ------------------------------------------------------------------ YouTube
@app.post("/api/youtube/connect")
def yt_connect():
    if not _is_local_request():  # phone / Colab: the PC-browser sign-in can't be used
        return jsonify({"remote": True, **uploader.status()})
    try:
        return jsonify({"channel": uploader.channel_name(), **uploader.status()})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


def _is_local_request() -> bool:
    host = (request.host or "").split(":")[0]
    return host in ("127.0.0.1", "localhost") and os.environ.get("CLIPAIX_CLOUD") != "1"


@app.post("/api/youtube/secret")
def yt_secret():
    f = request.files.get("file")
    if not f:
        abort(400)
    try:
        uploader.save_secret(f.read())
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(uploader.status())


@app.post("/api/youtube/auth_url")
def yt_auth_url():
    try:
        return jsonify({"url": uploader.auth_url()})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.post("/api/youtube/auth_code")
def yt_auth_code():
    try:
        uploader.finish_auth(request.get_json(force=True).get("url", ""))
        return jsonify({"channel": uploader.channel_name(), **uploader.status()})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.post("/api/youtube/signout")
def yt_signout():
    uploader.sign_out()
    return jsonify(uploader.status())


@app.post("/api/youtube/upload")
def yt_upload():
    data = request.get_json(force=True)
    job = pipeline.JOBS.get(data.get("job")) or abort(404)
    clip = next((c for c in job.clips if c["index"] == int(data.get("index", 0))), None) or abort(404)
    uid = uuid.uuid4().hex[:8]
    UPLOADS[uid] = {"status": "uploading", "progress": 0, "video_id": None, "error": ""}

    def work():
        try:
            vid = uploader.upload(
                OUTPUT / job.id / clip["file"], data.get("title") or clip["title"],
                data.get("description") or clip["description"], clip["tags"],
                data.get("privacy", "private"), data.get("publish_at") or None,
                progress=lambda f: UPLOADS[uid].update(progress=round(f * 100)),
            )
            UPLOADS[uid].update(status="done", progress=100, video_id=vid)
            clip["youtube"] = f"https://youtube.com/shorts/{vid}"
        except Exception as e:
            UPLOADS[uid].update(status="error", error=str(e))

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"id": uid})


@app.get("/api/youtube/upload/<uid>")
def yt_upload_status(uid):
    return jsonify(UPLOADS.get(uid) or abort(404))


def main():
    port = int(os.environ.get("CLIPAIX_PORT", 7860))
    host = os.environ.get("CLIPAIX_HOST", "127.0.0.1")
    url = f"http://127.0.0.1:{port}"
    print(f"\n  {APP_NAME} v{APP_VERSION} — developed by {AUTHOR}\n  Open {url} in your browser.\n")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()

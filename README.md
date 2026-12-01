# ✂️ ClipAi-X

**Turn any long YouTube video into viral 9:16 YouTube Shorts — automatically, 100% locally, 100% free.**

> Developed by **Piyush**

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/ItsPiyushVishwakarma/ClipAI-X/blob/main/ClipAi-X_Colab.ipynb)
— no install, free GPU, works on phone & laptop.

Paste a YouTube link → choose how many Shorts (3, 4, 5, 6, 7…) → ClipAi-X finds the best moments,
reframes 16:9 to 9:16 following the speaker's face, adds stylish animated subtitles
(English or Hinglish, auto-detected), exports in up to 4K, and can post straight to your YouTube channel.

---

## ✨ Features

| | |
|---|---|
| 🔗 **Input** | YouTube link (videos, live replays) **or** any video file on your PC |
| 🧠 **Smart clip picking** | Scores every possible window by hook strength, viral keywords, questions, numbers, speaking energy, loudness, clean sentence start/end, dead-air. Optional local LLM (Ollama) re-ranks and writes titles + hashtags |
| 🔢 **Clip count & length** | 1–15 Shorts, ~30s / 45s / **1 min** / 1.5 min / 2 min each |
| 📐 **16:9 → 9:16** | Auto: deep-learning face tracking (OpenCV YuNet) with scene-cut detection — follows the speaker in shots with a person, switches to full frame + blurred background in shots without one (no "half person" crops). Also: always-follow-face, center crop, always-blur |
| 🎞 **Quality** | Download source up to **4K/8K**; export **720p, 1080p, 2K (1440×2560), 4K (2160×3840)** |
| 💬 **Subtitles** | Word-by-word animated captions. **Auto language**: English audio → English, Hindi audio → **Hinglish** (Roman Hindi). Smart code-mixing: English words spoken inside Hindi keep English spelling ("dekh kaise **button** daba ke uda du gaadi ki chhat ko"), using a 17,000-word English↔Hindi sound dictionary built from free CMUdict data. Styles: Viral Yellow, Karaoke Green, Fire Orange, Neon Glow, Clean Box |
| ✏ **Fix subtitles** | Edit any wrong word in the browser and re-render that Short in one click (also change style) |
| 🔊 **Audio** | Loudness normalized to -14 LUFS (YouTube standard) |
| ⬇ **Download** | Each Short, or all as a .zip with titles/descriptions |
| ▶ **Post to YouTube** | One click upload with title/description, Private/Unlisted/Public, or scheduled |
| 🔒 **Private & free** | Everything runs on your PC. No API keys, no subscriptions, no watermark |
| ⚡ **Smart caching** | Re-running the same video with other settings skips download & transcription |
| 🚀 **GPU aware** | Uses NVIDIA GPU automatically if present (Whisper + NVENC encoding), otherwise CPU |

---

## 🚀 Install & run (any Windows PC/laptop)

1. Copy the whole `ClipAi-X` folder to the PC (or download it).
2. Double-click **`setup.bat`** (one time, needs internet, ~5–10 min).
   It automatically installs: a private Python 3.12, all packages, FFmpeg, subtitle fonts and the speech AI model.
3. Double-click **`run.bat`** → your browser opens **http://127.0.0.1:7860**.

**macOS / Linux:** `chmod +x setup.sh run.sh && ./setup.sh && ./run.sh`

Requirements: Windows 10/11, macOS or Linux · 8 GB RAM recommended · ~3 GB free disk · internet only for downloading videos / uploading.

### Speed guide (CPU only)
Measured on a laptop with an Intel Core Ultra 5 125H, no GPU:

| Video | Settings | Total time |
|---|---|---|
| 14-min English talk | Fast accuracy, 3 Shorts, 1080p | ~3 min |
| 14.5-min Hindi talk | Balanced accuracy, 3 Shorts, 1080p | ~9.5 min |

How ClipAi-X keeps Hindi fast: Whisper needs ~3x more tokens for Hindi than English, so on CPU it
first **scans** the whole video with a fast model to find highlights, then transcribes **only the chosen
clips** with `large-v3-turbo` for accurate Hinglish subtitles. English words spoken inside Hindi
("customer", "problem solve", "business") are restored to normal English spelling.

* Whisper uses 4 CPU threads by default (fastest on modern laptop CPUs with efficiency cores).
  On a big desktop CPU try `set CLIPAIX_THREADS=8` before `run.bat`.
* Results are cached, so making more clips from the same video later is fast.
* 4K export is much slower on CPU than 1080p.

---

## 📱 Use it from anywhere (phone & laptop), free

### Easiest — `share.bat` (any phone or laptop, nothing to install on the phone)
1. On the PC with ClipAi-X, double-click **`share.bat`** (Mac/Linux: `./share.sh`).
2. A page opens with a **QR code, a link and a password**. Scan the QR code with your phone camera, enter the password.
3. Optional: in Safari tap **Share → Add to Home Screen** (Android Chrome: **⋮ → Install app**) to get a ClipAi-X app icon.

Uses a free Cloudflare secure link (downloaded once from github.com/cloudflare). Keep the PC on and the share window open;
the link changes every time you start sharing. The password is in `credentials/share_password.txt` (change it any time).
Video files uploaded through the link are limited to ~100 MB (YouTube links have no limit).

### Google Colab (no PC needed, free GPU)
1. Open the notebook: **Open in Colab** badge at the top (or upload `ClipAi-X_Colab.ipynb` to <https://colab.research.google.com>).
2. **Runtime → Change runtime type → T4 GPU**, then **Runtime → Run all**.
3. Step 3 prints a **share link, QR code and password** → open it on **any phone or laptop** (scan the QR code).
   Set your own `PASSWORD` in step 3 or leave it empty for a random one. Anyone with the link *and* password can use
   your session, so share it only with people you trust. Local video uploads through the share link are limited to ~100 MB
   (YouTube links have no limit).

Free Colab sessions end after inactivity / a few hours — just run again. Tick *SAVE_TO_DRIVE* to keep Shorts in Google Drive.
If YouTube links fail with *"confirm you're not a bot"* (common on cloud servers), upload a `cookies.txt` in step 2 or use a local video file.

### Tailscale (private, only your own devices, fixed link)
1. Install **Tailscale** (free) on this PC and on your phone/laptop, sign in with the same account: <https://tailscale.com/download>
2. Double-click **`remote.bat`** → it starts ClipAi-X and prints a private `https://<your-pc>.ts.net` link.
3. Open that link in **Safari / Chrome** on your phone (Tailscale app must show *Connected*). Only your own devices can
   open it. Keep the PC on. Because this link never changes, it's the best one for **Add to Home Screen**.

Tip: set `CLIPAIX_PASSWORD=yourpassword` before starting ClipAi-X to require a password on any setup.

On the phone you can paste YouTube links or pick a video from your gallery, then download or post the Shorts.

---

## ▶ YouTube upload setup (one time, free, ~5 minutes)

Uploading uses Google's official **YouTube Data API v3** (free quota ≈ 6 uploads/day).

1. Open <https://console.cloud.google.com/> → create a project (e.g. "ClipAi-X").
2. **APIs & Services → Library** → enable **YouTube Data API v3**.
3. **APIs & Services → OAuth consent screen** → External → fill app name & your email →
   add yourself under **Test users**.
4. **Credentials → Create credentials → OAuth client ID → Desktop app** → Download JSON.
5. Rename it to `client_secret.json` and put it in the `credentials/` folder.
6. In ClipAi-X click **Connect YouTube** → sign in with the channel's Google account.
   *(On a phone or in Colab: ClipAi-X asks for the `client_secret.json` file, opens Google sign-in in a new tab, and
   you paste back the final `http://localhost:8765/…` address — that page "failing to load" is expected.)*

> ℹ Google rule: videos uploaded by *unverified* API projects are locked to **Private** until the project
> passes Google's free API audit. You can still publish them by changing visibility in YouTube Studio,
> or request the audit to upload Public directly.

---

## 🤖 Optional: even smarter clips with a free local LLM

Install [Ollama](https://ollama.com) and pull a model, e.g.:

```
ollama pull qwen2.5:7b        # good for English + Hinglish
```

ClipAi-X detects Ollama automatically (top-right status shows "Local AI"). It then lets the LLM choose
the most viral moments and write catchy titles & hashtags. Choose a specific model with the
environment variable `CLIPAIX_OLLAMA_MODEL`. Without Ollama, the built-in scoring engine is used.

---

## 🧩 Open-source projects used (all free)

| Project | GitHub | Used for |
|---|---|---|
| yt-dlp | <https://github.com/yt-dlp/yt-dlp> | Downloading YouTube videos up to 4K/8K |
| Deno | <https://github.com/denoland/deno> | JS runtime yt-dlp needs for YouTube |
| faster-whisper | <https://github.com/SYSTRAN/faster-whisper> | Fast offline speech-to-text with word timestamps |
| OpenAI Whisper | <https://github.com/openai/whisper> | The speech recognition models |
| FFmpeg | <https://github.com/FFmpeg/FFmpeg> · builds: <https://github.com/BtbN/FFmpeg-Builds> | Cutting, 9:16 reframing, encoding |
| libass | <https://github.com/libass/libass> | Rendering the animated subtitles |
| OpenCV + YuNet | <https://github.com/opencv/opencv-python> · <https://github.com/opencv/opencv_zoo> | Face detection, scene cuts, speaker tracking |
| Flask | <https://github.com/pallets/flask> | The local web app |
| Google API Python Client | <https://github.com/googleapis/google-api-python-client> | Uploading to YouTube |
| Ollama (optional) | <https://github.com/ollama/ollama> | Free local LLM for clip ranking & titles |
| uv | <https://github.com/astral-sh/uv> | One-click Python setup on any PC |
| Google Fonts (Poppins, Anton) | <https://github.com/google/fonts> | Subtitle fonts |

Similar open-source projects studied for ideas:
[SamurAIGPT/AI-Youtube-Shorts-Generator](https://github.com/SamurAIGPT/AI-Youtube-Shorts-Generator),
[ClipsAI/clipsai](https://github.com/ClipsAI/clipsai),
[m-bain/whisperX](https://github.com/m-bain/whisperX),
[jianfch/stable-ts](https://github.com/jianfch/stable-ts),
[m1guelpf/auto-subtitle](https://github.com/m1guelpf/auto-subtitle),
[WyattBlue/auto-editor](https://github.com/WyattBlue/auto-editor).
Unlike several of these, ClipAi-X needs **no paid API key** (no OpenAI/Gemini).

---

## 🗂 Project structure

```
ClipAi-X/
├─ app.py               # local web server + API
├─ clipaix/
│  ├─ downloader.py     # yt-dlp
│  ├─ transcriber.py    # faster-whisper + language detection
│  ├─ hinglish.py       # Devanagari → Hinglish transliteration
│  ├─ highlights.py     # viral-moment scoring (+ optional Ollama)
│  ├─ reframe.py        # face tracking → 9:16 camera path
│  ├─ subtitles.py      # animated ASS subtitle styles
│  ├─ render.py         # ffmpeg export (720p–4K)
│  ├─ uploader.py       # YouTube Data API upload
│  └─ pipeline.py       # job queue tying it all together
├─ templates/ static/   # UI
├─ setup.bat run.bat    # Windows one-click
├─ share.bat            # link + QR code + password for any phone / laptop
├─ remote.bat           # use it from your phone via Tailscale
├─ ClipAi-X_Colab.ipynb # run free on Google Colab GPU
├─ setup.sh run.sh      # macOS / Linux
├─ output/              # your finished Shorts
└─ workspace/           # cache (safe to delete)
```

## ❓ Troubleshooting

* **Download fails / "Sign in to confirm you're not a bot"** — update yt-dlp: `.venv\Scripts\python -m pip install -U "yt-dlp[default]"`. YouTube changes often.
* **Subtitles look like Urdu or wrong language** — pick the language manually (English / Hinglish) instead of Auto.
* **Songs / rap with heavy beats** — speech AI is less accurate over loud music; use *✏ Subtitles* on a Short to correct words before posting.
* **Too slow** — use AI accuracy *Fast*, download quality 1080p, export 1080p.
* **Setup says "Access is denied" for python.exe** — ClipAi-X is still open; close the run.bat / share.bat windows and run setup again.
* **Port in use** — set `CLIPAIX_PORT=7861` before `run.bat`.

Only clip videos you own or have permission to reuse. Respect YouTube's Terms of Service and creators' copyright.

---

<p align="center"><b>ClipAi-X</b> — Developed with ❤️ by <b>Piyush</b></p>

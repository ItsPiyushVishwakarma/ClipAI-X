# ✂️ ClipAi-X

**Paste a YouTube link → get ready-to-post 9:16 YouTube Shorts with stylish subtitles.**
Free · runs on your own computer · no sign-up, no watermark.

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/ItsPiyushVishwakarma/ClipAI-X/blob/main/ClipAi-X_Colab.ipynb)

![ClipAi-X](docs/screenshot.png)

## What it does

- 🧠 Finds the **best moments** of a long video automatically
- 🔢 You choose **how many Shorts** (3, 4, 5, 6, 7…) and how long (~30 s to 2 min)
- 📐 Turns 16:9 into **9:16** and **follows the speaker's face**
- 💬 Adds **animated subtitles**: English video → English, Hindi video → **Hinglish**
  (`dekh kaise button daba ke uda du gaadi ki chhat ko`)
- ✏️ Fix any wrong word and re-render in one click
- 🎞 Export **720p, 1080p, 2K or 4K**
- ⬇️ Download, or ▶️ **post straight to your YouTube channel**

![Example Shorts](docs/shorts.jpg)

## Install (Windows)

1. Download this project: green **Code** button → **Download ZIP** → unzip it.
2. Double-click **`setup.bat`** (one time, needs internet, ~5–10 minutes).
3. Double-click **`run.bat`** → ClipAi-X opens in your browser.

**Mac / Linux:** `chmod +x *.sh && ./setup.sh && ./run.sh`

## Use it on your phone

1. On your computer, double-click **`share.bat`**.
2. Scan the **QR code** with your phone and type the **password** shown.
3. Optional: **Add to Home Screen** to get a ClipAi-X app icon (iPhone and Android).

Keep the computer on while you use it.

**No computer?** Click **Open in Colab** at the top → **Runtime → Change runtime type → T4 GPU** → **Run all**,
then open the link and password from step 3 on any device. It's free.

## How to make Shorts

1. Paste a YouTube link (or choose a video file).
2. Pick the number of Shorts, length, quality and subtitle style.
3. Click **Create Shorts** and wait.
4. Download them, or click **Post to YouTube**.

## Post to YouTube (one-time setup, free)

1. Open [Google Cloud Console](https://console.cloud.google.com/) → create a project.
2. **APIs & Services → Library** → enable **YouTube Data API v3**.
3. **OAuth consent screen** → External → add your email as a **Test user**.
4. **Credentials → Create credentials → OAuth client ID → Desktop app** → download the JSON file.
5. In ClipAi-X click **Connect YouTube** and choose that file, then sign in.

> Google keeps uploads from new apps **Private** until the app is reviewed. You can make them Public in YouTube Studio.

## Problems?

| Problem | Fix |
|---|---|
| Too slow | Choose *AI accuracy: Fast*, 1080p download and export |
| YouTube link fails | Run `setup.bat` again (updates the downloader) |
| Setup says "Access is denied" | Close ClipAi-X windows first, then run setup |
| Wrong subtitle words | Click **✏ Subtitles** on the Short, fix and re-render |

Only clip videos you own or have permission to use.

---

<p align="center">Developed by <b>Piyush</b></p>

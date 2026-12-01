#!/usr/bin/env bash
# ClipAi-X setup for macOS / Linux — developed by Piyush
set -e
cd "$(dirname "$0")"
echo "== ClipAi-X setup | developed by Piyush =="

if ! command -v ffmpeg >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then brew install ffmpeg
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get update && sudo apt-get install -y ffmpeg
  elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y ffmpeg
  else echo "Please install ffmpeg with your package manager"; fi
fi

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

uv venv .venv --python 3.12 --allow-existing
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python scripts/fetch_assets.py
echo "Done! Start with ./run.sh"

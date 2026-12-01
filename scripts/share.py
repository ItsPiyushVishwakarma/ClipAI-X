"""ClipAi-X share: open ClipAi-X running on THIS computer from any phone or laptop, anywhere.

Creates a free, secure https link (Cloudflare quick tunnel) + a QR code, protected by a password.
Nothing to install on the phone. Developed by Piyush.

  share.bat            (Windows)      ./share.sh      (Mac / Linux)
"""
from __future__ import annotations

import base64
import os
import platform
import re
import secrets
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PORT = int(os.environ.get("CLIPAIX_SHARE_PORT", 7870))  # separate from the normal app (7860)
BIN = ROOT / "bin"
CRED = ROOT / "credentials"
PW_FILE = CRED / "share_password.txt"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def cloudflared() -> Path:
    exe = BIN / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
    if exe.exists() and exe.stat().st_size > 1_000_000:
        return exe
    import requests

    sysname, arch = platform.system(), platform.machine().lower()
    base = "https://github.com/cloudflare/cloudflared/releases/latest/download/"
    if sysname == "Windows":
        asset = "cloudflared-windows-amd64.exe"
    elif sysname == "Darwin":
        asset = "cloudflared-darwin-arm64.tgz" if arch in ("arm64", "aarch64") else "cloudflared-darwin-amd64.tgz"
    else:
        asset = "cloudflared-linux-arm64" if arch in ("arm64", "aarch64") else "cloudflared-linux-amd64"
    print(f"↓ Downloading Cloudflare's free tunnel tool (one time, ~60 MB) from github.com/cloudflare …")
    BIN.mkdir(exist_ok=True)
    data = requests.get(base + asset, timeout=300).content
    if asset.endswith(".tgz"):
        import io
        import tarfile

        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            data = t.extractfile("cloudflared").read()
    exe.write_bytes(data)
    exe.chmod(0o755)
    return exe


def password() -> str:
    CRED.mkdir(exist_ok=True)
    if PW_FILE.exists() and PW_FILE.read_text(encoding="utf-8").strip():
        return PW_FILE.read_text(encoding="utf-8").strip()
    pw = secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")
    PW_FILE.write_text(pw, encoding="utf-8")
    return pw


def port_open(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def qr_svg(text: str) -> str:
    import qrcode
    import qrcode.image.svg

    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathFillImage, box_size=12, border=2)
    return img.to_string(encoding="unicode")


def print_qr(text: str):
    try:
        import qrcode

        q = qrcode.QRCode(border=1)
        q.add_data(text)
        q.print_ascii(invert=True)
    except Exception:
        pass


def info_page(url: str, pw: str) -> Path:
    svg = qr_svg(url)
    html = f"""<!doctype html><meta charset="utf-8"><title>ClipAi-X — open on your phone</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b0b12;color:#fff;font:18px system-ui,sans-serif;text-align:center}}
.c{{background:#15151f;border:1px solid #2a2a3a;border-radius:22px;padding:30px 36px;max-width:520px}}
.q{{background:#fff;border-radius:14px;padding:10px;width:300px;margin:18px auto}}.q svg{{width:100%;height:auto;display:block}}
a{{color:#ff5fa2;word-break:break-all;font-weight:700}}code{{font-size:26px;background:#000;padding:4px 14px;border-radius:8px;letter-spacing:1px}}
p{{color:#a0a0b8;font-size:15px}}</style>
<div class="c"><h1>✂ ClipAi-X</h1><div>📱 Scan with your phone camera</div><div class="q">{svg}</div>
<div><a href="{url}">{url}</a></div><br><div>🔑 Password: <code>{pw}</code></div>
<p>Works on any phone or laptop (iPhone, Android, Windows, Mac) — nothing to install.<br>
On the phone: Share / ⋮ menu → <b>Add to Home Screen</b> to get an app icon.<br>
Keep this computer on and the <b>ClipAi-X share</b> window open. The link changes every time you start sharing.</p>
<p>Developed by Piyush</p></div>"""
    out = ROOT / "workspace" / "share.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


def main():
    print("\n  ✂ ClipAi-X share — developed by Piyush\n")
    pw = password()
    py = sys.executable
    env = dict(os.environ, CLIPAIX_PORT=str(PORT), CLIPAIX_PASSWORD=pw, PYTHONUTF8="1")
    procs = []
    if not port_open(PORT):
        procs.append(subprocess.Popen([py, str(ROOT / "app.py"), "--no-browser"], cwd=ROOT, env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW))
        for _ in range(60):
            if port_open(PORT):
                break
            time.sleep(0.5)
    if not port_open(PORT):
        print("  ✗ ClipAi-X did not start. Run setup.bat first.")
        return 1

    print("  Creating your secure link …")
    log = ROOT / "workspace" / "tunnel.log"
    log.parent.mkdir(exist_ok=True)
    lf = open(log, "w", encoding="utf-8")
    procs.append(subprocess.Popen([str(cloudflared()), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"],
                                  stdout=lf, stderr=subprocess.STDOUT, creationflags=NO_WINDOW))
    url = ""
    for _ in range(90):
        m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", log.read_text(encoding="utf-8", errors="ignore"))
        if m:
            url = m.group(0)
            break
        time.sleep(1)
    if not url:
        print("  ✗ Could not create the link (internet / firewall?). Details: workspace\\tunnel.log")
        for p in procs:
            p.terminate()
        return 1
    # wait until the link really answers (DNS for a fresh link can take a few seconds)
    import requests

    for _ in range(30):
        try:
            if requests.get(url + "/login", timeout=5).status_code in (200, 401):
                break
        except Exception:
            pass
        time.sleep(2)

    print_qr(url)
    print(f"\n  📱 Open on ANY phone / laptop:  {url}")
    print(f"  🔑 Password:                    {pw}")
    print("     (change it any time in credentials\\share_password.txt)\n")
    print("  Keep this window open. Close it to stop sharing.\n")
    webbrowser.open(info_page(url, pw).as_uri())
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(2)
        print("  Sharing stopped (a background process ended). Start share again.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            p.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())

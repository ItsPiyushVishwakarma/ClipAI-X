"""Upload Shorts to YOUR YouTube channel via the free YouTube Data API v3.

One-time setup (free): put your OAuth "Desktop app" client file at
credentials/client_secret.json  (see README → "YouTube upload setup").
The first upload opens your browser to sign in; the token is stored locally.
"""
from __future__ import annotations

from pathlib import Path

from .utils import CRED_DIR

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
SECRET = CRED_DIR / "client_secret.json"
TOKEN = CRED_DIR / "token.json"


def status() -> dict:
    return {"client_secret": SECRET.exists(), "signed_in": TOKEN.exists()}


def _service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    if TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            import os

            if os.environ.get("CLIPAIX_CLOUD") == "1":
                raise RuntimeError("Click 'Connect YouTube' first to sign in to your channel.")
            if not SECRET.exists():
                raise RuntimeError(
                    "YouTube upload is not set up yet. Put your Google OAuth file at "
                    "credentials/client_secret.json (see README, takes ~5 minutes, free)."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(SECRET), SCOPES)
            creds = flow.run_local_server(port=0, open_browser=True,
                                          success_message="ClipAi-X is connected to YouTube. You can close this tab.")
        TOKEN.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


# ---- sign-in that works from any device (phone via Tailscale, Google Colab, ...) ----
# Google sends the browser to http://localhost:8765/?code=... which "fails to load" on a phone or in
# Colab. The user simply copies that address and pastes it back into ClipAi-X.
REDIRECT = "http://localhost:8765/"
_pending = {}


def save_secret(data: bytes):
    import json

    j = json.loads(data.decode("utf-8"))
    if not ("installed" in j or "web" in j):
        raise ValueError("This is not a Google OAuth client file (client_secret.json).")
    SECRET.write_bytes(data)


def auth_url() -> str:
    from google_auth_oauthlib.flow import Flow

    if not SECRET.exists():
        raise RuntimeError("Upload your client_secret.json first.")
    flow = Flow.from_client_secrets_file(str(SECRET), SCOPES, redirect_uri=REDIRECT)
    url, state = flow.authorization_url(access_type="offline", prompt="consent")
    _pending["flow"] = flow
    return url


def finish_auth(pasted: str):
    from urllib.parse import parse_qs, urlparse

    flow = _pending.get("flow")
    if flow is None:
        raise RuntimeError("Start the sign-in again.")
    pasted = pasted.strip()
    code = parse_qs(urlparse(pasted).query).get("code", [None])[0] if "code=" in pasted else pasted
    if not code:
        raise RuntimeError("Could not find the sign-in code in that address.")
    flow.fetch_token(code=code)
    TOKEN.write_text(flow.credentials.to_json(), encoding="utf-8")
    _pending.clear()


def channel_name() -> str:
    yt = _service()
    r = yt.channels().list(part="snippet", mine=True).execute()
    items = r.get("items", [])
    return items[0]["snippet"]["title"] if items else ""


def sign_out():
    if TOKEN.exists():
        TOKEN.unlink()


def upload(path: Path, title: str, description: str, tags: list[str], privacy: str = "private",
           publish_at: str | None = None, progress=None) -> str:
    from googleapiclient.http import MediaFileUpload

    yt = _service()
    clean_tags = [t.lstrip("#") for t in tags if t][:15]
    if "#shorts" not in (title + description).lower():
        description = description + "\n#shorts"
    body = {
        "snippet": {"title": title[:100], "description": description[:4900], "tags": clean_tags,
                    "categoryId": "22"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    if publish_at:  # scheduled publish needs privacy=private + ISO time
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = publish_at
    media = MediaFileUpload(str(path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st and progress:
            progress(st.progress())
    return resp["id"]

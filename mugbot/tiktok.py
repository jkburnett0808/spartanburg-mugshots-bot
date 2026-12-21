"""TikTok posting through the official Content Posting API.

Two modes (repo variable TIKTOK_MODE):
  inbox  (default) - the Reel video lands in the TikTok app's inbox as a draft. Joey gets a
                     notification, taps it, pastes the caption and posts. Needs only the
                     `video.upload` scope and works without TikTok's app audit.
  direct           - posts straight to the profile with the caption. Needs `video.publish`.
                     Until the app passes TikTok's Content Posting audit, TikTok forces these
                     posts to "Only me" (private), so use this only after the audit.

Secrets: TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, TIKTOK_REFRESH_TOKEN.
TikTok access tokens last 24 hours, so every run trades the refresh token (valid 365 days)
for a fresh one. If TikTok hands back a new refresh token, it's written back to the
TIKTOK_REFRESH_TOKEN secret when GH_TOKEN (the GH_SECRETS_TOKEN secret) is set.

One-time sign-in:
  python -m mugbot.tiktok auth-url            # open the printed link, approve, copy ?code=
  python -m mugbot.tiktok exchange CODE       # prints the refresh token to save as a secret
  (or run the "Connect TikTok" GitHub workflow, which does both and saves the secret itself)
Other commands:
  python -m mugbot.tiktok check               # which account, what it may post (no posting)
  python -m mugbot.tiktok post-latest         # send a TikTok cut of the newest cards (preview)
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import requests

API = "https://open.tiktokapis.com/v2"
AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
ROOT = Path(os.environ.get("MUGBOT_ROOT", Path(__file__).resolve().parent.parent))
MIN_CHUNK = 5 * 1024 * 1024
CHUNK = 10 * 1024 * 1024


class TikTokError(RuntimeError):
    pass


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def enabled() -> bool:
    return bool(_env("TIKTOK_REFRESH_TOKEN") and _env("TIKTOK_CLIENT_KEY") and _env("TIKTOK_CLIENT_SECRET"))


def _check(r: requests.Response) -> dict:
    try:
        body = r.json()
    except ValueError:
        raise TikTokError(f"HTTP {r.status_code}: {r.text[:300]}")
    err = body.get("error") or {}
    # OAuth endpoint errors are flat: {"error": "invalid_grant", "error_description": ...}
    if isinstance(err, str):
        raise TikTokError(f"{err}: {body.get('error_description', '')}")
    if r.status_code >= 400 or (err.get("code") and err.get("code") != "ok"):
        raise TikTokError(f"HTTP {r.status_code} {err.get('code')}: {err.get('message')} (log {err.get('log_id') or err.get('logid')})")
    return body


def chunk_plan(size: int) -> tuple[int, int]:
    """(chunk_size, total_chunk_count). Files under 5 MB go in one piece; otherwise 10 MB
    chunks with the remainder merged into the last chunk, as TikTok's transfer guide says."""
    if size <= 0:
        raise TikTokError("empty video")
    if size < MIN_CHUNK + CHUNK:
        return size, 1
    return CHUNK, size // CHUNK


def _save_secret(name: str, value: str, log=print) -> None:
    repo = _env("GITHUB_REPOSITORY")
    if not (_env("GH_TOKEN") and repo):
        log(f"tiktok: TikTok issued a new refresh token, but GH_SECRETS_TOKEN isn't set, so {name} wasn't updated")
        return
    r = subprocess.run(["gh", "secret", "set", name, "--repo", repo, "--body", value], capture_output=True, text=True)
    log(f"tiktok: saved new {name}" if r.returncode == 0 else f"tiktok: couldn't save {name}: {r.stderr.strip()[:200]}")


class TikTok:
    def __init__(self, access_token: str, log=print):
        self.token = access_token
        self.log = log

    @classmethod
    def from_env(cls, log=print) -> "TikTok | None":
        if not enabled():
            return None
        body = _check(requests.post(f"{API}/oauth/token/", data={
            "client_key": _env("TIKTOK_CLIENT_KEY"),
            "client_secret": _env("TIKTOK_CLIENT_SECRET"),
            "grant_type": "refresh_token",
            "refresh_token": _env("TIKTOK_REFRESH_TOKEN"),
        }, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30))
        new_refresh = body.get("refresh_token")
        if new_refresh and new_refresh != _env("TIKTOK_REFRESH_TOKEN"):
            if _env("GITHUB_ACTIONS") == "true":
                print(f"::add-mask::{new_refresh}")
            _save_secret("TIKTOK_REFRESH_TOKEN", new_refresh, log)
        return cls(body["access_token"], log)

    def _post(self, path: str, json_body: dict | None = None) -> dict:
        return _check(requests.post(f"{API}{path}", json=json_body or {}, timeout=60, headers={
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json; charset=UTF-8",
        }))

    def creator_info(self) -> dict:
        return self._post("/post/publish/creator_info/query/")["data"]

    def _upload(self, upload_url: str, data: bytes, chunk: int, count: int) -> None:
        total = len(data)
        for i in range(count):
            start = i * chunk
            end = total if i == count - 1 else start + chunk  # last chunk takes the remainder
            part = data[start:end]
            for attempt in range(3):
                r = requests.put(upload_url, data=part, timeout=300, headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(part)),
                    "Content-Range": f"bytes {start}-{end - 1}/{total}",
                })
                if r.status_code in (200, 201, 206):
                    break
                if attempt == 2:
                    raise TikTokError(f"chunk {i + 1}/{count} upload failed: HTTP {r.status_code} {r.text[:200]}")
                time.sleep(5 * (attempt + 1))

    def status(self, publish_id: str) -> dict:
        return self._post("/post/publish/status/fetch/", {"publish_id": publish_id})["data"]

    def wait(self, publish_id: str, timeout: int = 300) -> str:
        """Poll until TikTok finishes processing. Returns the final status."""
        deadline = time.time() + timeout
        st = "PROCESSING_UPLOAD"
        while time.time() < deadline:
            data = self.status(publish_id)
            st = data.get("status", st)
            if st in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
                return st
            if st == "FAILED":
                raise TikTokError(f"TikTok rejected the video: {data.get('fail_reason')}")
            time.sleep(10)
        return st

    def post_video(self, path: Path, caption: str = "", mode: str | None = None) -> str:
        mode = (mode or _env("TIKTOK_MODE", "inbox")).lower()
        data = Path(path).read_bytes()
        chunk, count = chunk_plan(len(data))
        source = {"source": "FILE_UPLOAD", "video_size": len(data), "chunk_size": chunk, "total_chunk_count": count}
        if mode == "direct":
            info = self.creator_info()
            if info.get("max_video_post_duration_sec") is None and info.get("creator_username") is None:
                raise TikTokError("TikTok returned no creator info; the account can't post right now")
            options = info.get("privacy_level_options") or []
            privacy = _env("TIKTOK_PRIVACY", "PUBLIC_TO_EVERYONE")
            if privacy not in options:
                self.log(f"tiktok: {privacy} not allowed for this app yet (options {options}); posting as SELF_ONLY")
                privacy = "SELF_ONLY"
            body = {"post_info": {
                "title": caption[:2200],
                "privacy_level": privacy,
                "disable_comment": bool(info.get("comment_disabled")),
                "disable_duet": True,
                "disable_stitch": True,
                "video_cover_timestamp_ms": 1000,
            }, "source_info": source}
            res = self._post("/post/publish/video/init/", body)["data"]
        else:
            res = self._post("/post/publish/inbox/video/init/", {"source_info": source})["data"]
        self._upload(res["upload_url"], data, chunk, count)
        st = self.wait(res["publish_id"])
        self.log(f"tiktok: {mode} upload {res['publish_id']} -> {st}")
        return res["publish_id"]


def tiktok_caption(caption: str, day=None, n: int | None = None) -> str:
    """TikTok caption (Joey, Dec 20): hook line, the approved line(s), a comment prompt,
    the disclaimer and 5 local hashtags."""
    import re
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from .reel import tiktok_hook
    day = day or datetime.now(ZoneInfo("America/New_York"))
    body = "\n".join(l for l in (caption or "").strip().split("\n") if not l.lstrip().startswith("#"))
    body = re.sub(r"\s*#\w+", "", body).strip()
    hook = " ".join(tiktok_hook(day, n or 0)) if n else "Today's Spartanburg County bookings"
    hook = hook.replace(" · ", ", ").capitalize().replace("spartanburg", "Spartanburg").replace("county", "County")
    from .reel import REEL_QUESTIONS
    qs = [x for x in REEL_QUESTIONS if "COMMENT" in x[1]]
    q = " ".join(qs[(day.toordinal() * 2 + (day.hour >= 12)) % len(qs)])
    q = q.replace(" COMMENT BELOW", "").replace(" COMMENT", "")
    q = q.capitalize().replace("spartanburg", "Spartanburg").replace("upstate", "Upstate")
    tags = _env("TIKTOK_HASHTAGS", "#spartanburg #upstatesc #spartanburgsc #southcarolina #mugshots")
    return (f"🚨 {hook}\n{body}\n\n👇 {q} Tell us in the comments.\n\n"
            f"Source: Spartanburg County Sheriff's Office public booking records. "
            f"Arrested, not convicted. Presumed innocent.\n\n{tags}")[:2200]


def render_tiktok(card_paths: list, day=None) -> Path:
    """The TikTok cut of the Reel: hook over the first 2 seconds, at most 20 seconds."""
    import tempfile
    from .reel import render_reel
    out = Path(tempfile.mkdtemp()) / "tiktok.mp4"
    return render_reel(list(card_paths), out, day=day, tiktok=True)


def crosspost_video(card_paths: list, caption: str, log=print, day=None) -> str | None:
    """Render the TikTok cut from the Reel's cards and send it. Never raises: TikTok must not
    break the Instagram run. In inbox mode the caption is saved to state/tiktok_caption.txt
    so it can be pasted in the app."""
    try:
        if not enabled():
            return None
        tt = TikTok.from_env(log)
        path = render_tiktok(card_paths, day)
        text = tiktok_caption(caption, day, len(card_paths))
        pid = tt.post_video(path, text)
        if _env("TIKTOK_MODE", "inbox").lower() != "direct":
            (ROOT / "state" / "tiktok_caption.txt").write_text(text + "\n")
            log("tiktok: draft is in the TikTok inbox; open the TikTok notification to finish posting")
        return pid
    except Exception as e:  # noqa: BLE001
        log(f"tiktok cross-post failed: {e}")
        return None


# ---- one-time sign-in helpers ----

def auth_url() -> str:
    scopes = _env("TIKTOK_SCOPES", "user.info.basic,video.upload")
    q = {
        "client_key": _env("TIKTOK_CLIENT_KEY"),
        "scope": scopes,
        "response_type": "code",
        "redirect_uri": _env("TIKTOK_REDIRECT_URI", "https://github.com/jkburnett0808/spartanburg-mugshots-bot"),
        "state": "mugbot",
    }
    return f"{AUTH_URL}?{urllib.parse.urlencode(q)}"


def exchange(code: str) -> dict:
    return _check(requests.post(f"{API}/oauth/token/", data={
        "client_key": _env("TIKTOK_CLIENT_KEY"),
        "client_secret": _env("TIKTOK_CLIENT_SECRET"),
        "code": urllib.parse.unquote(code),
        "grant_type": "authorization_code",
        "redirect_uri": _env("TIKTOK_REDIRECT_URI", "https://github.com/jkburnett0808/spartanburg-mugshots-bot"),
    }, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30))


def main(argv=None):
    args = argv if argv is not None else sys.argv[1:]
    cmd = args[0] if args else "check"
    if cmd == "auth-url":
        print(auth_url())
    elif cmd == "exchange":
        body = exchange(args[1])
        print(f"scopes: {body.get('scope')}\nrefresh token (save as TIKTOK_REFRESH_TOKEN):\n{body.get('refresh_token')}")
    elif cmd == "connect":
        # GitHub Actions version of exchange: saves the token as a secret and never prints it
        # (this repo is public, so its run logs are too).
        if not _env("GH_TOKEN"):
            raise SystemExit("Add the GH_SECRETS_TOKEN secret first (see README, Token refresh)")
        body = exchange(args[1])
        print(f"::add-mask::{body['refresh_token']}")
        print(f"signed in, scopes: {body.get('scope')}")
        _save_secret("TIKTOK_REFRESH_TOKEN", body["refresh_token"])
    elif cmd == "check":
        tt = TikTok.from_env()
        if tt is None:
            raise SystemExit("TIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRET / TIKTOK_REFRESH_TOKEN not set")
        try:
            u = _check(requests.get(f"{API}/user/info/", params={"fields": "open_id,display_name,username"},
                                    headers={"Authorization": f"Bearer {tt.token}"}, timeout=30))["data"]["user"]
            print(f"signed in as: {u.get('display_name')} (@{u.get('username', '?')})")
        except TikTokError as e:
            print(f"user info n/a: {e}")
        for pid in args[1:]:
            try:
                print(f"status {pid}: {tt.status(pid)}")
            except TikTokError as e:
                print(f"status {pid} n/a: {e}")
        try:
            info = tt.creator_info()
            print(f"account: @{info.get('creator_username')} ({info.get('creator_nickname')})")
            print(f"privacy options: {info.get('privacy_level_options')}")
            print(f"max video length: {info.get('max_video_post_duration_sec')}s")
        except TikTokError as e:
            print(f"creator info n/a (fine for inbox mode, needs video.publish): {e}")
        print("access token OK")
    elif cmd == "post-latest":
        # preview: the TikTok cut of the newest 12 booking cards
        cards = sorted((ROOT / "cards").glob("26-*.jpg"))[-12:]
        if not cards:
            raise SystemExit("no booking cards to build a video from")
        if not enabled():
            raise SystemExit("TikTok secrets not set")
        pid = crosspost_video(cards, args[1] if len(args) > 1 else "Fresh off the booking list.")
        if not pid:
            raise SystemExit("TikTok upload failed (see log above)")
        print(f"sent a TikTok preview from {len(cards)} cards")
        print("caption:\n" + (ROOT / "state" / "tiktok_caption.txt").read_text())
    else:
        raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()

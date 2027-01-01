"""Publish to Instagram with the official Instagram Graph API.

Works with an Instagram Business or Creator account. Two login flavours:
  - Instagram Login  -> host graph.instagram.com (no Facebook Page needed)
  - Facebook Login   -> host graph.facebook.com  (account linked to a Page)
Set IG_GRAPH_HOST accordingly. Images must be public JPEG URLs.
"""
from __future__ import annotations

import json
import sys
import time

import requests

API_VERSION = "v26.0"


class InstagramError(RuntimeError):
    pass


class Instagram:
    def __init__(self, user_id: str, token: str, host: str = "", version: str = API_VERSION):
        self.user_id = user_id
        self.token = (token or "").strip()
        token = self.token
        # Instagram Login tokens start with "IG"; Facebook/Unified Login tokens with "EA".
        host = host or ("graph.instagram.com" if token.startswith("IG") else "graph.facebook.com")
        self.base = f"https://{host}/{version}"
        # Facebook Page ID of a place (e.g. Spartanburg County, SC) to tag as the post location.
        import os
        self.location_id = os.environ.get("IG_LOCATION_ID", "").strip()

    def resolve_user_id(self) -> str:
        """Look up the account's user ID from the token if it wasn't given."""
        if not self.user_id:
            if "graph.instagram.com" in self.base:
                self.user_id = str(self._get("me", fields="user_id,username")["user_id"])
            else:
                sys.exit("Set the IG_USER_ID secret (the Instagram account ID shown in the Meta app).")
        return self.user_id

    def _create(self, **data) -> dict:
        """Create a media container, tagging the location when set. If Instagram refuses
        the location, post without it rather than lose the post."""
        if self.location_id:
            try:
                return self._post(f"{self.user_id}/media", **data, location_id=self.location_id)
            except InstagramError as e:
                if "location" not in str(e).lower():
                    raise
                print(f"instagram: location tag refused ({e}); posting without it", flush=True)
        return self._post(f"{self.user_id}/media", **data)

    def _post(self, path: str, **data) -> dict:
        data["access_token"] = self.token
        r = requests.post(f"{self.base}/{path}", data=data, timeout=60)
        j = r.json() if r.content else {}
        if r.status_code >= 400 or "error" in j:
            raise InstagramError(f"POST {path} failed: {j.get('error', r.text)}")
        return j

    def _get(self, path: str, **params) -> dict:
        params["access_token"] = self.token
        r = requests.get(f"{self.base}/{path}", params=params, timeout=60)
        j = r.json() if r.content else {}
        if r.status_code >= 400 or "error" in j:
            raise InstagramError(f"GET {path} failed: {j.get('error', r.text)}")
        return j

    def _publish(self, creation_id: str) -> dict:
        """media_publish, retrying while Instagram says the container isn't ready yet (code 9007)."""
        for attempt in range(6):
            try:
                return self._post(f"{self.user_id}/media_publish", creation_id=creation_id)
            except InstagramError as e:
                if "9007" not in str(e) or attempt == 5:
                    raise
                print(f"instagram: media not ready yet, retrying publish in 15s ({attempt + 1}/5)", flush=True)
                time.sleep(15)

    def _wait_ready(self, container_id: str, timeout: int = 120):
        deadline = time.time() + timeout
        while time.time() < deadline:
            status = self._get(container_id, fields="status_code").get("status_code")
            if status == "FINISHED":
                return
            if status in ("ERROR", "EXPIRED"):
                raise InstagramError(f"container {container_id} status {status}")
            time.sleep(3)
        raise InstagramError(f"container {container_id} not ready after {timeout}s")

    def quota_remaining(self) -> int | None:
        try:
            j = self._get(f"{self.user_id}/content_publishing_limit", fields="quota_usage,config")
            row = (j.get("data") or [{}])[0]
            total = row.get("config", {}).get("quota_total")
            used = row.get("quota_usage", 0)
            return None if total is None else total - used
        except InstagramError:
            return None

    def post_image(self, image_url: str, caption: str) -> str:
        c = self._create(image_url=image_url, caption=caption)
        self._wait_ready(c["id"])
        return self._publish(c["id"])["id"]

    def post_reel(self, video_url: str, caption: str, cover_url: str | None = None,
                  trial: bool = False) -> str:
        """trial=True posts a Trial Reel: shown to non-followers first, and Instagram
        shares it with followers too if it performs well (SS_PERFORMANCE). If the
        account isn't eligible yet, it falls back to a normal Reel."""
        data = dict(media_type="REELS", video_url=video_url, caption=caption, share_to_feed="true")
        if cover_url:
            data["cover_url"] = cover_url
        c = None
        if trial:
            try:
                c = self._create(**data, trial_params=json.dumps({"graduation_strategy": "SS_PERFORMANCE"}))
                print("instagram: posting as a Trial Reel", flush=True)
            except InstagramError as e:
                print(f"instagram: Trial Reel refused ({e}); posting a normal Reel", flush=True)
        if c is None:
            c = self._create(**data)
        self._wait_ready(c["id"], timeout=600)  # video processing takes longer
        return self._publish(c["id"])["id"]

    def post_carousel(self, image_urls: list[str], caption: str) -> str:
        if len(image_urls) == 1:
            return self.post_image(image_urls[0], caption)
        children = []
        for url in image_urls:
            c = self._post(f"{self.user_id}/media", image_url=url, is_carousel_item="true")
            children.append(c["id"])
        for cid in children:
            self._wait_ready(cid)
        parent = self._create(media_type="CAROUSEL", children=",".join(children), caption=caption)
        self._wait_ready(parent["id"])
        return self._publish(parent["id"])["id"]


def refresh_long_lived_token(token: str) -> dict:
    """Instagram Login tokens last 60 days; refresh before they expire."""
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": token}, timeout=60)
    r.raise_for_status()
    return r.json()

"""Cross-post to the Spartanburg Mugshots Facebook Page with the Graph API.

Instagram's "share to Facebook" setting doesn't fire for posts made through the
API, so the bot posts to the Page itself right after each Instagram post.

Needs one secret, FB_PAGE_TOKEN: a Page access token for the Page with
pages_manage_posts + pages_read_engagement + pages_show_list. FB_PAGE_ID is
optional; the token's own id is used when it's missing. If FB_PAGE_TOKEN is not
set, everything here is a no-op. A Facebook failure never stops the Instagram run.
"""
from __future__ import annotations

import json
import os
import time

import requests

API = "https://graph.facebook.com/v26.0"


class FacebookError(RuntimeError):
    pass


def _check(r: requests.Response) -> dict:
    try:
        j = r.json()
    except ValueError:
        raise FacebookError(f"HTTP {r.status_code}: {r.text[:200]}")
    if r.status_code >= 400 or "error" in j:
        err = j.get("error", {})
        raise FacebookError(f"{err.get('message', r.text[:200])} (code {err.get('code')})")
    return j


class FacebookPage:
    def __init__(self, token: str, page_id: str = ""):
        self.token = token
        self.page_id = page_id or _check(requests.get(f"{API}/me", params={"fields": "id,name", "access_token": token}, timeout=30))["id"]

    @classmethod
    def from_env(cls) -> "FacebookPage | None":
        tok = os.environ.get("FB_PAGE_TOKEN", "").strip()
        if not tok:
            return None
        return cls(tok, os.environ.get("FB_PAGE_ID", "").strip())

    def post_photos(self, image_urls: list[str], caption: str) -> str:
        """One Page post with all the photos (Facebook's version of a carousel)."""
        ids = []
        for url in image_urls:
            j = _check(requests.post(f"{API}/{self.page_id}/photos", data={
                "url": url, "published": "false", "temporary": "true", "access_token": self.token}, timeout=120))
            ids.append(j["id"])
        data = {"message": caption, "access_token": self.token}
        for n, fbid in enumerate(ids):
            data[f"attached_media[{n}]"] = json.dumps({"media_fbid": fbid})
        return _check(requests.post(f"{API}/{self.page_id}/feed", data=data, timeout=120))["id"]

    def comment(self, object_id: str, text: str) -> str:
        return _check(requests.post(f"{API}/{object_id}/comments", data={
            "message": text, "access_token": self.token}, timeout=60))["id"]

    def post_reel(self, video_url: str, caption: str) -> str:
        """Publish a Facebook Reel from a public video URL; falls back to a regular Page video."""
        try:
            vid = _check(requests.post(f"{API}/{self.page_id}/video_reels", data={
                "upload_phase": "start", "access_token": self.token}, timeout=60))["video_id"]
            # upload the bytes ourselves: Facebook's fetcher can't always reach the video URL
            blob = requests.get(video_url, timeout=120).content
            _check(requests.post(f"https://rupload.facebook.com/video-upload/v26.0/{vid}", headers={
                "Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(len(blob))},
                data=blob, timeout=300))
            _check(requests.post(f"{API}/{self.page_id}/video_reels", data={
                "upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                "description": caption, "access_token": self.token}, timeout=120))
            return vid
        except FacebookError as e:
            print(f"facebook reel upload failed ({e}); posting as a Page video instead", flush=True)
            time.sleep(2)
            return _check(requests.post(f"{API}/{self.page_id}/videos", data={
                "file_url": video_url, "description": caption, "access_token": self.token}, timeout=300))["id"]


# Facebook has no 5-hashtag cap, so Page posts get the full list from Joey's best manual posts.
FB_HASHTAGS = ("#crime #mugshots #arrested #arrest #lockedup #jail #police #handcuffed #court #justice "
               "#bailbonds #getoutofjail #inmate #Spartanburg #SpartanburgSC #SpartanburgCounty #UpstateSC #HubCity")


def fb_caption(caption: str) -> str:
    import re
    have = {t.lower() for t in re.findall(r"#\w+", caption)}
    extra = [t for t in FB_HASHTAGS.split() if t.lower() not in have]
    if not extra:
        return caption
    lines = caption.rstrip().split("\n")
    if lines and lines[-1].lstrip().startswith("#"):
        lines[-1] = lines[-1].rstrip() + " " + " ".join(extra)
    else:
        lines += ["", " ".join(extra)]
    return "\n".join(lines)


def fb_tags(part: int = 1, reel: bool = False, day=None) -> str:
    """3-5 specific local hashtags for Facebook (Joey, Dec 20, from Meta's Creator assistant tip):
    #Spartanburg #UpstateSC plus that post's own Spartanburg tag and town tag, so they still vary."""
    from .caption import hashtag_set
    tags = ["#Spartanburg", "#UpstateSC"]
    own = hashtag_set(part, reel, day).split()
    for t in (own[0], own[2], own[1]):
        if t.lower() not in {x.lower() for x in tags} and len(tags) < 4:
            tags.append(t)
    return " ".join(tags)


def fb_short(caption: str, tags: str) -> str:
    """Short Facebook caption: the approved line(s) without hashtags, the disclaimer, 3-5 hashtags."""
    import re
    body = "\n".join(l for l in (caption or "").strip().split("\n") if not l.lstrip().startswith("#"))
    body = re.sub(r"\s*#\w+", "", body).strip()
    return f"{body}\n\nArrested, not convicted. Presumed innocent.\n\n{tags}"


def crosspost(kind: str, urls: list[str], caption: str, log=print) -> str | None:
    """kind = 'photos' or 'reel'. Returns the Facebook id, or None if skipped/failed."""
    try:
        page = FacebookPage.from_env()
        if page is None:
            return None
        fid = page.post_photos(urls, caption) if kind == "photos" else page.post_reel(urls[0], caption)
        log(f"facebook: posted {kind} {fid}")
        return fid
    except Exception as e:  # never lose the Instagram run over Facebook
        log(f"facebook cross-post failed: {e}")
        return None


def check():
    """Print which Page the token posts to and whether it has the needed permissions (no posting)."""
    tok = os.environ.get("FB_PAGE_TOKEN", "").strip()
    if not tok:
        raise SystemExit("FB_PAGE_TOKEN secret is not set")
    me = _check(requests.get(f"{API}/me", params={"fields": "id,name", "access_token": tok}, timeout=30))
    print(f"token belongs to: {me.get('name')} ({me.get('id')})")
    try:
        perms = _check(requests.get(f"{API}/me/permissions", params={"access_token": tok}, timeout=30))
        print("permissions:", [p["permission"] for p in perms.get("data", []) if p.get("status") == "granted"])
    except FacebookError as e:
        print("permissions check n/a for page tokens:", e)
    def g(path, **params):
        params["access_token"] = tok
        try:
            return _check(requests.get(f"{API}/{path}", params=params, timeout=30))
        except FacebookError as e:
            return {"error": str(e)[:150]}
    print("page visibility:", json.dumps(g(me["id"], fields="name,is_published,is_unclaimed,restrictions,"
                                           "is_permanently_closed,link,username,category,verification_status")))
    for p in (g(f"{me['id']}/posts", fields="id", limit=4).get("data") or []):
        print("post:", json.dumps(g(p["id"], fields="id,created_time,is_published,is_hidden,is_expired,"
                                    "timeline_visibility,privacy,feed_targeting,targeting,permalink_url,"
                                    "status_type,is_eligible_for_promotion,promotion_status")))
    print("public check (app-less):", requests.get(f"https://www.facebook.com/{me['id']}",
          headers={"User-Agent": "Mozilla/5.0"}, timeout=30, allow_redirects=True).status_code)
    try:
        info = _check(requests.get(f"{API}/debug_token", params={"input_token": tok, "access_token": tok}, timeout=30)).get("data", {})
        print("type:", info.get("type"), "| expires_at:", info.get("expires_at"), "| scopes:", info.get("scopes"))
    except FacebookError as e:
        print("debug_token n/a:", e)


def copy_today():
    """Copy today's Instagram posts (America/New_York date) to the Page, oldest first."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from .instagram import Instagram
    tz = ZoneInfo("America/New_York")
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ.get("IG_GRAPH_HOST", ""))
    uid = ig.resolve_user_id()
    media = ig._get(f"{uid}/media", fields="id,caption,media_type,media_product_type,media_url,timestamp,children{media_url,media_type}", limit=25).get("data", [])
    today = datetime.now(tz).date()
    todays = [m for m in media if datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(tz).date() == today]
    only = os.environ.get("FB_COPY_IDS", "").split()
    if only:  # re-copy just the Instagram posts whose cross-post failed
        todays = [m for m in todays if m["id"] in only]
    page = FacebookPage.from_env()
    for m in sorted(todays, key=lambda m: m["timestamp"]):
        cap = m.get("caption") or ""
        if only:
            reel = m.get("media_product_type") == "REELS" or m.get("media_type") == "VIDEO"
            cap = fb_short(cap, fb_tags(1, reel, datetime.now(tz)))
        if m.get("media_product_type") == "REELS" or m.get("media_type") == "VIDEO":
            fid = page.post_reel(m["media_url"], cap)
        else:
            kids = (m.get("children") or {}).get("data") or [m]
            fid = page.post_photos([k["media_url"] for k in kids if k.get("media_type", "IMAGE") == "IMAGE"], cap)
        print(f"copied {m['id']} ({m['timestamp']}) -> facebook {fid}", flush=True)
        time.sleep(5)


def retag_recent(limit: int = 10):
    """Add the full Facebook hashtag list to the Page's recent posts and videos."""
    page = FacebookPage.from_env()
    t = page.token
    posts = _check(requests.get(f"{API}/{page.page_id}/posts", params={"fields": "id,message", "limit": limit, "access_token": t}, timeout=30)).get("data", [])
    for p in posts:
        msg = p.get("message") or ""
        new = fb_caption(msg) if msg else msg
        if msg and new != msg:
            _check(requests.post(f"{API}/{p['id']}", data={"message": new, "access_token": t}, timeout=60))
            print("retagged post", p["id"], flush=True)
    vids = _check(requests.get(f"{API}/{page.page_id}/videos", params={"fields": "id,description", "limit": limit, "access_token": t}, timeout=30)).get("data", [])
    for v in vids:
        d = v.get("description") or ""
        new = fb_caption(d) if d else d
        if d and new != d:
            _check(requests.post(f"{API}/{v['id']}", data={"description": new, "access_token": t}, timeout=60))
            print("retagged video", v["id"], flush=True)


def reels_report(limit: int = 15):
    """Print the Page's recent Reels and videos: status, visibility and plays (no posting)."""
    fb = FacebookPage.from_env()
    if fb is None:
        raise SystemExit("FB_PAGE_TOKEN secret is not set")
    tok, pid = fb.token, fb.page_id

    def get(path, **params):
        params["access_token"] = tok
        return requests.get(f"{API}/{path}", params=params, timeout=30)

    try:
        page = _check(get(pid, fields="name,fan_count,followers_count,is_published,verification_status"))
        print("page:", json.dumps(page))
    except FacebookError as e:
        print("page info n/a:", e)
    try:  # recent feed posts (the carousel copies): visibility and how many people saw them
        posts = _check(get(f"{pid}/posts", fields="id,created_time,is_published,privacy,status_type,permalink_url",
                           limit=limit)).get("data", [])
        print(f"--- posts: {len(posts)} ---")
        for p in posts:
            ins = {}
            for m in ("post_impressions_unique", "post_impressions_fan_unique", "post_impressions_organic_unique",
                      "post_media_view", "post_total_media_view_unique", "post_clicks"):
                try:
                    row = (_check(get(f"{p['id']}/insights", metric=m)).get("data") or [{}])[0]
                    ins[m] = (row.get("values") or [{}])[0].get("value")
                except FacebookError as e:
                    ins[m] = f"n/a: {str(e)[:80]}"
            print(json.dumps({**{k: p.get(k) for k in ("id", "created_time", "is_published", "status_type")},
                              "privacy": (p.get("privacy") or {}).get("value"), "insights": ins}))
    except FacebookError as e:
        print("posts: n/a:", e)
    for m in ("page_impressions_unique", "page_posts_impressions_unique", "page_media_view", "page_total_media_view_unique",
              "page_follows", "page_daily_follows_unique"):
        try:
            rows = (_check(get(f"{pid}/insights", metric=m, period="day")).get("data") or [{}])[0].get("values", [])
            print("page", m, [(r.get("end_time", "")[:10], r.get("value")) for r in rows[-7:]])
        except FacebookError as e:
            print("page", m, "n/a:", str(e)[:120])
    fields = "id,created_time,status,published,permalink_url,length,views,post_id"
    for edge in ("video_reels", "videos"):
        try:
            data = _check(get(f"{pid}/{edge}", fields=fields, limit=limit)).get("data", [])
        except FacebookError as e:
            print(f"{edge}: n/a: {e}")
            continue
        print(f"--- {edge}: {len(data)} ---")
        for v in data:
            line = {k: v.get(k) for k in ("id", "created_time", "published", "views", "permalink_url")}
            line["status"] = (v.get("status") or {})
            try:
                ins = _check(get(f"{v['id']}/video_insights",
                                 metric="fb_reels_total_plays,post_impressions_unique,blue_reels_play_count")).get("data", [])
                line["insights"] = {m["name"]: (m.get("values") or [{}])[0].get("value") for m in ins}
            except FacebookError as e:
                line["insights"] = f"n/a: {e}"
            print(json.dumps(line))


def place_search(q: str):
    """Print Facebook places matching q (to find IG_LOCATION_ID). Read-only."""
    fb = FacebookPage.from_env()
    if fb is None:
        raise SystemExit("FB_PAGE_TOKEN secret is not set")
    for path, params in (("pages/search", {"q": q, "fields": "id,name,location,link"}),
                         ("search", {"type": "place", "q": q, "fields": "id,name,location"})):
        try:
            data = _check(requests.get(f"{API}/{path}", params={**params, "access_token": fb.token}, timeout=30))
            for d in data.get("data", [])[:15]:
                print(path, json.dumps(d), flush=True)
        except FacebookError as e:
            print(f"{path}: n/a: {e}", flush=True)


def posts_report(limit: int = 12):
    """Print recent Page feed posts with visibility and reach (no posting)."""
    fb = FacebookPage.from_env()
    if fb is None:
        raise SystemExit("FB_PAGE_TOKEN secret is not set")
    tok, pid = fb.token, fb.page_id
    try:
        data = _check(requests.get(f"{API}/{pid}/posts", params={
            "fields": "id,created_time,is_published,is_hidden,privacy,permalink_url,status_type",
            "limit": limit, "access_token": tok}, timeout=30)).get("data", [])
    except FacebookError as e:
        print("posts: n/a:", e)
        return
    print(f"--- posts: {len(data)} ---")
    for p in data:
        line = {k: p.get(k) for k in ("id", "created_time", "is_published", "is_hidden", "status_type", "permalink_url")}
        line["privacy"] = (p.get("privacy") or {}).get("value")
        try:
            ins = _check(requests.get(f"{API}/{p['id']}/insights", params={
                "metric": "post_impressions,post_impressions_unique,post_impressions_organic_unique",
                "access_token": tok}, timeout=30)).get("data", [])
            line["insights"] = {m["name"]: (m.get("values") or [{}])[0].get("value") for m in ins}
        except FacebookError as e:
            line["insights"] = f"n/a: {e}"
        print(json.dumps(line))
    try:
        ins = _check(requests.get(f"{API}/{pid}/insights", params={
            "metric": "page_impressions_unique,page_post_engagements,page_views_total",
            "period": "day", "access_token": tok}, timeout=30)).get("data", [])
        for m in ins:
            print("page", m["name"], [v.get("value") for v in m.get("values", [])])
    except FacebookError as e:
        print("page insights n/a:", e)

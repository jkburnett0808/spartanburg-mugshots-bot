"""Daily Instagram analytics snapshot -> state/analytics/<date>.json

Run in GitHub Actions (where the token lives). Each metric is fetched on its
own so one unsupported/denied metric doesn't sink the report.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .instagram import Instagram, InstagramError

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "state" / "analytics"
TZ = ZoneInfo("America/New_York")

ACCOUNT_METRICS = ["reach", "views", "accounts_engaged", "total_interactions", "likes",
                   "comments", "shares", "saves", "profile_links_taps", "follows_and_unfollows"]
POST_METRICS = ["reach", "views", "likes", "comments", "shares", "saved", "total_interactions"]
REEL_EXTRA = ["ig_reels_avg_watch_time", "ig_reels_video_view_total_time"]


def _metric(ig: Instagram, path: str, metric: str, **params):
    try:
        j = ig._get(path, metric=metric, **params)
        row = (j.get("data") or [{}])[0]
        if "total_value" in row:
            tv = row["total_value"]
            if tv.get("breakdowns"):
                return {r["dimension_values"][0]: r["value"]
                        for b in tv["breakdowns"] for r in b.get("results", [])} or tv.get("value")
            return tv.get("value")
        vals = row.get("values") or []
        return vals[-1].get("value") if vals else None
    except InstagramError as e:
        return {"error": str(e)[:200]}


def snapshot() -> dict:
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ.get("IG_GRAPH_HOST", ""))
    uid = ig.resolve_user_id()
    now = datetime.now(TZ)
    since = now - timedelta(hours=24)
    profile = ig._get(uid, fields="username,followers_count,follows_count,media_count")
    acct = {}
    for m in ACCOUNT_METRICS:
        extra = {"breakdown": "follow_type"} if m == "follows_and_unfollows" else {}
        acct[m] = _metric(ig, f"{uid}/insights", m, period="day", metric_type="total_value",
                          since=int(since.timestamp()), until=int(now.timestamp()), **extra)
    media = ig._get(f"{uid}/media", fields="id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count",
                    limit=25).get("data", [])
    cutoff = now - timedelta(days=7)
    posts = []
    for p in media:
        ts = datetime.strptime(p["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        if ts < cutoff:
            continue
        is_reel = p.get("media_product_type") == "REELS"
        ins = {m: _metric(ig, f"{p['id']}/insights", m) for m in POST_METRICS + (REEL_EXTRA if is_reel else [])}
        posts.append({
            "id": p["id"], "type": "REEL" if is_reel else p.get("media_type"), "permalink": p.get("permalink"),
            "posted": ts.astimezone(TZ).isoformat(), "first_line": (p.get("caption") or "").split("\n")[0][:90],
            "likes": p.get("like_count"), "comments": p.get("comments_count"), "insights": ins,
        })
    # follower delta vs. the previous snapshot
    OUT.mkdir(parents=True, exist_ok=True)
    prev = sorted(OUT.glob("20*.json"))
    prev_followers = None
    if prev:
        try:
            prev_followers = json.loads(prev[-1].read_text())["profile"]["followers_count"]
        except Exception:
            pass
    report = {
        "generated": now.isoformat(), "window": [since.isoformat(), now.isoformat()],
        "profile": profile,
        "followers_change": None if prev_followers is None else profile["followers_count"] - prev_followers,
        "account_24h": acct, "posts_7d": posts,
    }
    path = OUT / f"{now:%Y-%m-%d}.json"
    path.write_text(json.dumps(report, indent=1))
    print(f"wrote {path}")
    return report


if __name__ == "__main__":
    snapshot()

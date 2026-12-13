"""One-off: dump every post with its insights -> state/analytics/history.json"""
from __future__ import annotations
import json, os
from datetime import datetime, timedelta
from .analytics import _metric, POST_METRICS, REEL_EXTRA, OUT, TZ
from .instagram import Instagram

def main():
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ.get("IG_GRAPH_HOST", ""))
    uid = ig.resolve_user_id()
    media = ig._get(f"{uid}/media", fields="id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count,children{id}", limit=100).get("data", [])
    posts = []
    for p in media:
        is_reel = p.get("media_product_type") == "REELS"
        ins = {m: _metric(ig, f"{p['id']}/insights", m) for m in POST_METRICS + (REEL_EXTRA if is_reel else [])}
        posts.append({"id": p["id"], "type": "REEL" if is_reel else p.get("media_type"),
                      "slides": len((p.get("children") or {}).get("data", [])) or 1,
                      "posted": p["timestamp"], "permalink": p.get("permalink"),
                      "caption": p.get("caption") or "", "likes": p.get("like_count"),
                      "comments": p.get("comments_count"), "insights": ins})
    now = datetime.now(TZ)
    daily = {}
    for d in range(28):
        end = (now - timedelta(days=d)).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        start = end - timedelta(days=1)
        daily[start.strftime("%Y-%m-%d")] = {m: _metric(ig, f"{uid}/insights", m, period="day", metric_type="total_value",
                                        since=int(start.timestamp()), until=int(end.timestamp())) for m in ("reach", "views", "follows_and_unfollows")}
    demo = {b: _metric(ig, f"{uid}/insights", "follower_demographics", period="lifetime", metric_type="total_value", breakdown=b, timeframe="this_month") for b in ("city", "age")}
    OUT.mkdir(parents=True, exist_ok=True)
    try:  # keep a copy of the Instagram profile picture (used to match the Facebook Page)
        import requests
        pic = ig._get(uid, fields="profile_picture_url").get("profile_picture_url")
        if pic:
            (OUT.parent / "profile_picture.jpg").write_bytes(requests.get(pic, timeout=60).content)
    except Exception as e:
        print("profile picture fetch failed:", e)
    (OUT / "history.json").write_text(json.dumps({"generated": now.isoformat(), "posts": posts, "daily": daily, "demographics": demo}, indent=1))

if __name__ == "__main__":
    main()

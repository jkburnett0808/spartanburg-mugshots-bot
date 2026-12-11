"""Keyword auto-replies on comments.

Someone comments a keyword (e.g. MERCH) on a recent post -> they get one private
DM from the account with the reply text, plus a short public reply on the comment.
Instagram allows one private reply per comment, within 7 days of the comment.

Config: state/autoreply_config.json  {"enabled": bool, "rules": [{"keywords": [...], "dm": str, "public": str}]}
Memory: state/autoreply_done.json    comment ids already handled
DRY_RUN=1 lists what would be sent without sending.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .instagram import Instagram, InstagramError

ROOT = Path(__file__).resolve().parent.parent
CFG = ROOT / "state" / "autoreply_config.json"
DONE = ROOT / "state" / "autoreply_done.json"


def match(text: str, rules: list[dict]) -> dict | None:
    words = set(re.findall(r"[a-z]+", (text or "").lower()))
    for r in rules:
        if any(k.lower() in words for k in r["keywords"]):
            return r
    return None


def run():
    cfg = json.loads(CFG.read_text())
    dry = os.environ.get("DRY_RUN") == "1" or not cfg.get("enabled")
    done = set(json.loads(DONE.read_text())) if DONE.exists() else set()
    ig = Instagram(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"], os.environ.get("IG_GRAPH_HOST", ""))
    uid = ig.resolve_user_id()
    me = ig._get(uid, fields="username").get("username", "").lower()
    cutoff = datetime.now(timezone.utc) - timedelta(days=6, hours=20)
    media = ig._get(f"{uid}/media", fields="id,timestamp,comments_count", limit=50).get("data", [])
    seen = sent = 0
    for m in media:
        if datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z") < cutoff:
            continue
        if not m.get("comments_count"):
            continue
        try:
            comments = ig._get(f"{m['id']}/comments", fields="id,text,username,timestamp", limit=50).get("data", [])
        except InstagramError as e:
            print(f"cannot read comments on {m['id']}: {e}")
            continue
        for c in comments:
            seen += 1
            if c["id"] in done or (c.get("username") or "").lower() == me:
                continue
            rule = match(c.get("text"), cfg["rules"])
            if not rule:
                continue
            print(f"{'WOULD REPLY' if dry else 'replying'} to @{c.get('username')}: {c.get('text')!r}")
            if dry:
                continue
            try:
                ig._post(f"{uid}/messages", recipient=json.dumps({"comment_id": c["id"]}),
                         message=json.dumps({"text": rule["dm"]}))
                if rule.get("public"):
                    ig._post(f"{c['id']}/replies", message=rule["public"])
                sent += 1
            except InstagramError as e:
                print(f"reply failed for {c['id']}: {e}")
            done.add(c["id"])
    DONE.write_text(json.dumps(sorted(done)))
    print(f"checked {seen} comments, sent {sent} replies, dry_run={dry}")


if __name__ == "__main__":
    run()

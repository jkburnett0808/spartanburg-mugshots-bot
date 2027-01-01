"""Daily pipeline.

  python -m mugbot.main prepare   # scrape new bookings, render cards, write queue
  python -m mugbot.main publish   # post queued cards to Instagram, mark as seen
  python -m mugbot.main run       # prepare + publish (when IMAGE_SOURCE=original
                                  #   or cards are hosted where they're written)
  python -m mugbot.main mark-existing   # mark everything listed now as posted
  python -m mugbot.main dry-run   # scrape + render into ./out, post nothing

Settings come from environment variables (see README).
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from . import scraper
from .caption import build_caption, build_carousel_caption, DEFAULT_HASHTAGS
from .instagram import Instagram
from .render import cover_theme, render_card, render_cover
from .state import SeenStore

ROOT = Path(os.environ.get("MUGBOT_ROOT", Path(__file__).resolve().parent.parent))
STATE = ROOT / "state" / "seen.json"
QUEUE = ROOT / "state" / "queue.json"
CARDS = ROOT / "cards"
TZ = ZoneInfo("America/New_York")


from .facebook import crosspost


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def log(*a):
    print(datetime.now(TZ).strftime("%H:%M:%S"), *a, flush=True)


def arrested_dt(b) -> datetime | None:
    try:
        return datetime.strptime(b.arrested, "%m/%d/%Y %H:%M").replace(tzinfo=TZ)
    except ValueError:
        return None


def select_new(seen: SeenStore, session: requests.Session) -> list[scraper.Booking]:
    max_age = float(env("MAX_AGE_HOURS", "48"))
    repeat_hours = float(env("SKIP_SAME_PERSON_HOURS", "24"))
    cutoff = datetime.now(TZ) - timedelta(hours=max_age)
    listed = scraper.fetch_bookings(session)
    log(f"{len(listed)} bookings listed on the site")
    picked: list[scraper.Booking] = []
    inmates_this_run: set[str] = set()
    for b in listed:
        if seen.is_seen(b.booking_number):
            continue
        scraper.fetch_detail(b, session)
        time.sleep(0.5)  # be polite
        when = arrested_dt(b)
        if when and when < cutoff:
            seen.mark(b.booking_number, b.inmate_number, skipped="too_old")
            continue
        if b.inmate_number and (b.inmate_number in inmates_this_run
                                or seen.inmate_posted_since(b.inmate_number, repeat_hours)):
            seen.mark(b.booking_number, b.inmate_number, skipped="same_person")
            continue
        if b.inmate_number:
            inmates_this_run.add(b.inmate_number)
        picked.append(b)
    picked.sort(key=lambda b: arrested_dt(b) or datetime.max.replace(tzinfo=TZ))
    log(f"{len(picked)} new bookings to post")
    return picked


def get_photo(b, session) -> bytes | None:
    url = b.photo_url or ""
    if not url.lower().endswith((".jpg", ".jpeg")):
        return None
    try:
        data = scraper.fetch_photo(url, session)
    except requests.RequestException:
        return None
    return data if data[:2] == b"\xff\xd8" else None


def prepare() -> list[dict]:
    seen = SeenStore(STATE)
    session = requests.Session()
    queue = json.loads(QUEUE.read_text()) if QUEUE.exists() else []
    queued = {q["booking_number"] for q in queue}
    CARDS.mkdir(exist_ok=True)
    try:
        for b in select_new(seen, session):
            if b.booking_number in queued:
                continue
            photo = get_photo(b, session)
            if photo is None:
                # No mugshot yet; try again on a later run (not marked as seen).
                log(f"no photo yet for {b.booking_number}, will retry later")
                continue
            item = b.to_dict()
            if env("IMAGE_SOURCE", "card") == "card":
                (CARDS / f"{b.booking_number}.jpg").write_bytes(render_card(b, photo, env("CARD_HEADER") or "BOOKED", env("IG_HANDLE", "@spartanburg_mugshots"),
                                                                                theme=cover_theme(datetime.now(TZ))))
                item["card"] = f"cards/{b.booking_number}.jpg"
            queue.append(item)
    finally:
        QUEUE.parent.mkdir(parents=True, exist_ok=True)
        QUEUE.write_text(json.dumps(queue, indent=1))
        seen.save()
    log(f"queue now has {len(queue)} item(s)")
    return queue


def _image_url(item: dict) -> str:
    if env("IMAGE_SOURCE", "card") == "original":
        return item["photo_url"]
    base = env("PUBLIC_BASE_URL").rstrip("/")
    if not base:
        sys.exit("PUBLIC_BASE_URL must be set when IMAGE_SOURCE=card")
    return f"{base}/{item['card']}"


DISCLAIMER = "Arrested, not convicted. All persons are presumed innocent until proven guilty."


def with_disclaimer(caption: str | None, b) -> str | None:
    """Approved custom captions always keep the facts and the disclaimer."""
    if not caption:
        return None
    if DISCLAIMER not in caption:
        caption = f"{caption.rstrip()}\n\nBooking #{b.booking_number} via Spartanburg County Sheriff's Office public records.\n{DISCLAIMER}"
    from .caption import cap_hashtags
    return cap_hashtags(caption)[:2200]


def with_carousel_extras(caption: str | None, bookings, part: int = 1) -> str | None:
    """Approved carousel caption + who is in it + disclaimer."""
    if not caption:
        return None
    from .caption import cap_hashtags, hashtag_set, SEARCH_LINE
    names = "\n".join(f"{n}. {b.name}" for n, b in enumerate(bookings, 1))
    body, tags = caption.rstrip(), ""
    lines = body.split("\n")
    if lines and lines[-1].lstrip().startswith("#"):
        tags = lines.pop()
        body = "\n".join(lines).rstrip()
    text = (f"{keyword_line()}\n{body}\n\nSwipe to see who was booked.\n{names}\n\n"
            f"Source: Spartanburg County Sheriff's Office public booking records.\n{DISCLAIMER}\n\n"
            f"{SEARCH_LINE}\n{tags or hashtag_set(part, day=datetime.now(TZ))}")
    return cap_hashtags(text)[:2200]


def keyword_line(day: datetime | None = None) -> str:
    """Plain-words first line: Instagram search reads caption words, and it shows above "more"."""
    day = day or datetime.now(TZ)
    return f"Spartanburg County, SC · arrests · {day:%a, %b} {day.day} · {'PM' if day.hour >= 12 else 'AM'}"


def _booking(item: dict) -> scraper.Booking:
    charges = [scraper.Charge(**c) for c in item.get("charges", [])]
    fields = {k: v for k, v in item.items() if k in scraper.Booking.__dataclass_fields__ and k != "charges"}
    return scraper.Booking(**fields, charges=charges)


def publish():
    queue = json.loads(QUEUE.read_text()) if QUEUE.exists() else []
    held: list[dict] = []
    if env("REQUIRE_APPROVAL", "true").lower() == "true":
        held = [q for q in queue if not q.get("approved")]
        queue = [q for q in queue if q.get("approved")]
        log(f"{len(queue)} approved, {len(held)} waiting for approval")
    if not queue:
        log("nothing approved to post")
        return
    ig = Instagram(env("IG_USER_ID"), env("IG_ACCESS_TOKEN"), env("IG_GRAPH_HOST"))
    ig.resolve_user_id()
    seen = SeenStore(STATE)
    mode = env("POST_MODE", "single")
    hashtags = env("HASHTAGS") or DEFAULT_HASHTAGS
    max_posts = int(env("MAX_POSTS_PER_RUN", "25"))
    quota = ig.quota_remaining()
    if quota is not None:
        log(f"Instagram publishing quota remaining: {quota}")
        max_posts = min(max_posts, quota)
    gap = float(env("SECONDS_BETWEEN_POSTS", "20"))

    posted = 0
    remaining = list(queue)
    per_post = min(20, int(env("CAROUSEL_SIZE", "20"))) - 1  # one slide for the cover
    part, covers = 0, []
    if mode == "carousel" and env("IMAGE_SOURCE", "card") == "card":
        covers = make_covers(remaining, per_post)
    try:
        while remaining and posted < max_posts:
            if mode == "carousel":
                batch = remaining[:per_post]
                part += 1
                bookings = [_booking(i) for i in batch]
                urls = [_image_url(i) for i in batch]
                if covers:
                    urls.insert(0, _image_url({"card": covers[part - 1], "photo_url": urls[0]}))
                caption = with_carousel_extras(batch[0].get("carousel_caption"), bookings, part) \
                    or build_carousel_caption(bookings, hashtags)
                media_id = ig.post_carousel(urls, caption)
                from .facebook import fb_short, fb_tags
                fb_text = batch[0].get("carousel_caption") or f"{len(bookings)} booked in Spartanburg County. Swipe to see who 👉"
                crosspost("photos", urls, fb_short(fb_text, fb_tags(part, day=datetime.now(TZ))), log)
            else:
                batch = remaining[:1]
                b = _booking(batch[0])
                media_id = ig.post_image(_image_url(batch[0]), with_disclaimer(batch[0].get("caption"), b)
                                         or build_caption(b, hashtags=hashtags))
            for i in batch:
                seen.mark(i["booking_number"], i.get("inmate_number", ""), media_id=media_id)
            remaining = remaining[len(batch):]
            posted += 1
            log(f"posted {media_id} ({', '.join(i['name'] for i in batch)})")
            seen.save()
            QUEUE.write_text(json.dumps(remaining + held, indent=1))
            if remaining and posted < max_posts:
                time.sleep(gap)
    finally:
        seen.save()
        QUEUE.write_text(json.dumps(remaining + held, indent=1))
    if mode == "carousel" and env("REEL", "true").lower() == "true":
        reel_items = [i for i in queue if i not in remaining]
        reel_caption = next((i.get("reel_caption") for i in queue if i.get("reel_caption")), None)
        if reel_items and reel_caption:
            try:
                make_and_post_reel(ig, reel_items, reel_caption)
            except Exception as e:  # never lose the carousel run over the reel
                log(f"reel failed: {e}")
        elif reel_items:
            log("no approved reel_caption; skipping reel")
    prune_cards(seen)
    log(f"done: {posted} post(s), {len(remaining)} left in queue")


def _reel_tags_for(day) -> str:
    from .caption import hashtag_set
    from .reel import day_override
    return day_override(day).get("reel_tags") or hashtag_set(reel=True, day=day)


def reel_caption_full(caption: str) -> str:
    from .caption import cap_hashtags, hashtag_set, SEARCH_LINE
    body, tags = caption.rstrip(), ""
    lines = body.split("\n")
    if lines and lines[-1].lstrip().startswith("#"):
        tags = lines.pop()
        body = "\n".join(lines).rstrip()
    text = (f"{keyword_line()}\n{body}\n\nFull list in today's posts. Merch: link in bio.\n"
            f"Source: Spartanburg County Sheriff's Office public booking records.\n{DISCLAIMER}\n\n"
            f"{SEARCH_LINE}\n{tags or _reel_tags_for(datetime.now(TZ))}")
    return cap_hashtags(text)[:2200]


def _git_push(tries: int = 5) -> None:
    """Push, pulling first; another run may have pushed in between (Dec 20: a push race
    failed a run and sent Joey a GitHub failure email)."""
    import subprocess
    for k in range(tries):
        if subprocess.run(["git", "pull", "--rebase", "-q"], cwd=ROOT).returncode == 0 and \
                subprocess.run(["git", "push", "-q"], cwd=ROOT).returncode == 0:
            return
        time.sleep(5 * (k + 1))
    raise RuntimeError("git push failed after retries")


def make_and_post_reel(ig, items: list[dict], caption: str) -> str:
    """Render the daily reel from today's cards, push it, and post it as a Reel."""
    import subprocess
    from .reel import render_reel
    today = datetime.now(TZ)
    cards = [ROOT / i["card"] for i in items if i.get("card") and (ROOT / i["card"]).exists()]
    # unique name per reel so the 6 PM reel never reuses the noon reel's cached URL
    rel = f"cards/reel-{today:%Y%m%d-%H%M}.mp4"
    # noon reel keeps the morning look; the 6 PM reel (afternoon batch) gets the afternoon look
    look = today.replace(hour=8) if today.hour < 15 else today.replace(hour=15)
    render_reel(cards, ROOT / rel, day=look)
    if env("GITHUB_ACTIONS") == "true":
        subprocess.run(["git", "add", rel], cwd=ROOT, check=True)
        subprocess.run(["git", "commit", "-m", "Daily reel"], cwd=ROOT, check=True)
        _git_push()
        time.sleep(30)
    video_url = _image_url({"card": rel, "photo_url": ""})
    full = reel_caption_full(caption)
    # REEL_TRIAL: "off" (default, per Joey Dec 18) = regular Reels; "am" = the morning Reel is a Trial Reel shown to non-followers,
    # "all" = every Reel, "off" = none. The afternoon Reel stays a normal Reel for followers.
    trial_mode = env("REEL_TRIAL", "off").lower()
    trial = trial_mode == "all" or (trial_mode == "am" and today.hour < 12)
    media_id = ig.post_reel(video_url, full, trial=trial)
    log(f"posted reel {media_id}")
    from .facebook import fb_short, fb_tags
    crosspost("reel", [video_url], fb_short(caption, fb_tags(reel=True, day=datetime.now(TZ))), log)
    from .tiktok import crosspost_video
    save_tiktok_cut(cards, caption, look, today)
    return media_id


def save_tiktok_cut(cards: list, caption: str, look: datetime, today: datetime) -> None:
    """Render the TikTok cut, push it as cards/tiktok-*.mp4 and write its link and caption to
    state/tiktok_latest.json, so Joey can download it on his phone and post it in TikTok
    (Sandbox inbox drafts never showed up, Dec 20). Never breaks the Reel run."""
    try:
        import shutil
        import subprocess
        from .tiktok import render_tiktok, tiktok_caption, crosspost_video, enabled
        rel = f"cards/tiktok-{today:%Y%m%d-%H%M}.mp4"
        shutil.copy(render_tiktok(cards, look), ROOT / rel)
        text = tiktok_caption(caption, look, len(cards))
        info = {"video": _image_url({"card": rel, "photo_url": ""}), "caption": text,
                "made": today.isoformat(timespec="minutes")}
        (ROOT / "state" / "tiktok_latest.json").write_text(json.dumps(info, indent=2, ensure_ascii=False) + "\n")
        if env("GITHUB_ACTIONS") == "true":
            subprocess.run(["git", "add", rel, "state/tiktok_latest.json"], cwd=ROOT, check=True)
            subprocess.run(["git", "commit", "-m", "TikTok video"], cwd=ROOT, check=True)
            _git_push()
        log(f"tiktok video: {info['video']}")
        if enabled() and env("TIKTOK_MODE", "inbox").lower() == "direct":
            crosspost_video(cards, caption, log, day=look)
    except Exception as e:  # noqa: BLE001
        log(f"tiktok video failed: {e}")


def prune_cards(seen: SeenStore, keep_days: int = 3):
    """Delete card images of posted bookings after a few days (Instagram has its own copy)."""
    cutoff = datetime.now().astimezone() - timedelta(days=keep_days)
    for p in [*CARDS.glob("cover-*.jpg"), *CARDS.glob("reel-*.mp4"), *CARDS.glob("tiktok-*.mp4")]:
        if datetime.fromtimestamp(p.stat().st_mtime).astimezone() < cutoff:
            p.unlink()
    for bn, meta in seen.data["bookings"].items():
        p = CARDS / f"{bn}.jpg"
        if p.exists() and datetime.fromisoformat(meta["at"]) < cutoff:
            p.unlink()


def make_covers(items: list[dict], per_post: int) -> list[str]:
    """Render 'PART i OF n' covers and push them so Instagram can fetch them."""
    import math
    import subprocess
    n_items = len(items)
    parts = max(1, math.ceil(n_items / per_post))
    today = datetime.now(TZ)
    paths = []
    for i in range(1, parts + 1):
        count = min(per_post, n_items - (i - 1) * per_post)
        rel = f"cards/cover-{today:%Y%m%d-%H%M}-{i}of{parts}.jpg"
        label = today.strftime("%A · %b %-d") + (" · PM" if today.hour >= 12 else " · AM")
        (ROOT / rel).write_bytes(render_cover(label, count,
                                              env("IG_HANDLE", "@spartanburg_mugshots"), i, parts, day=today,
                                              cards=[ROOT / it["card"] for it in items[(i - 1) * per_post:i * per_post] if it.get("card")]))
        paths.append(rel)
    if env("GITHUB_ACTIONS") == "true":
        subprocess.run(["git", "add", *paths], cwd=ROOT, check=True)
        subprocess.run(["git", "commit", "-m", "Carousel covers"], cwd=ROOT, check=True)
        _git_push()
        time.sleep(30)  # let raw.githubusercontent.com pick them up
    return paths


def mark_existing():
    seen = SeenStore(STATE)
    n = 0
    for b in scraper.fetch_bookings():
        if not seen.is_seen(b.booking_number):
            seen.mark(b.booking_number, skipped="baseline")
            n += 1
    seen.save()
    log(f"marked {n} currently listed booking(s) as already posted")


def dry_run():
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    session = requests.Session()
    seen = SeenStore(out / "dry-seen.json")
    for b in select_new(seen, session)[: int(env("DRY_RUN_LIMIT", "5"))]:
        photo = get_photo(b, session)
        (out / f"{b.booking_number}.jpg").write_bytes(render_card(b, photo))
        (out / f"{b.booking_number}.txt").write_text(build_caption(b))
        log("rendered", b.booking_number, b.name)


def reel_only():
    """Post a one-off reel from state/reel_request.json: {"caption": ..., "cards": [paths]}."""
    req_path = ROOT / "state" / "reel_request.json"
    req = json.loads(req_path.read_text())
    ig = Instagram(env("IG_USER_ID"), env("IG_ACCESS_TOKEN"), env("IG_GRAPH_HOST"))
    ig.resolve_user_id()
    make_and_post_reel(ig, [{"card": c} for c in req["cards"]], req["caption"])
    req_path.unlink()


def special_post():
    """Post one image from state/special_post.json: {"image": "cards/x.jpg", "caption": ...} (e.g. Throwback Thursday)."""
    req_path = ROOT / "state" / "special_post.json"
    req = json.loads(req_path.read_text())
    ig = Instagram(env("IG_USER_ID"), env("IG_ACCESS_TOKEN"), env("IG_GRAPH_HOST"))
    ig.resolve_user_id()
    url = _image_url({"card": req["image"], "photo_url": ""})
    media_id = ig.post_image(url, req["caption"])
    log(f"posted special {media_id}")
    from .facebook import fb_short, fb_tags
    crosspost("photos", [url], fb_short(req["caption"], fb_tags(day=datetime.now(TZ))), log)
    req_path.unlink()


def main(argv=None):
    cmd = (argv or sys.argv[1:] or ["run"])[0]
    if cmd == "prepare":
        prepare()
    elif cmd == "publish":
        publish()
    elif cmd == "run":
        prepare()
        publish()
    elif cmd == "reel":
        reel_only()
    elif cmd == "mark-existing":
        mark_existing()
    elif cmd == "dry-run":
        dry_run()
    elif cmd == "fb-copy-today":
        from .facebook import copy_today
        copy_today()
    elif cmd == "special":
        special_post()
    elif cmd == "fb-retag":
        from .facebook import retag_recent
        retag_recent()
    elif cmd == "fb-reels":
        from .facebook import reels_report, posts_report
        reels_report()
        posts_report()
    elif cmd == "fb-place-search":
        from .facebook import place_search
        place_search(env("PLACE_QUERY", "Spartanburg County, South Carolina"))
    elif cmd == "tiktok-video":  # TikTok cut of the newest 12 cards, pushed with its link (preview)
        cards = sorted(CARDS.glob("26-*.jpg"))[-12:]
        now = datetime.now(TZ)
        save_tiktok_cut(cards, "Fresh off the booking list.", now, now)
        print((ROOT / "state" / "tiktok_latest.json").read_text())
    elif cmd in ("tiktok-check", "tiktok-post-latest"):
        from .tiktok import main as tiktok_main
        tiktok_main([cmd.removeprefix("tiktok-"), *os.environ.get("TIKTOK_IDS", "").split()])
    elif cmd == "ig-check":  # read-only: is the Instagram token/app still allowed? (no posting)
        from .instagram import Instagram, InstagramError
        ig = Instagram(env("IG_USER_ID", ""), env("IG_ACCESS_TOKEN", ""), env("IG_GRAPH_HOST", ""))
        print("host:", ig.base, "| token type:", "Instagram-login" if ig.token.startswith("IG") else "Facebook-login")
        raw = os.environ.get("IG_ACCESS_TOKEN", "")
        print("token starts with:", repr(ig.token[:2]), "| length:", len(ig.token), "| had spaces/newlines around it:", raw != raw.strip(),
              "| IG_GRAPH_HOST var:", repr(env("IG_GRAPH_HOST", "")))
        import requests as _rq
        for h in ("graph.instagram.com", "graph.facebook.com"):
            r = _rq.get(f"https://{h}/v26.0/me", params={"fields": "id", "access_token": ig.token}, timeout=30)
            print("probe", h, r.status_code, (r.json().get("error") or {}).get("message", "ok"))
        for path, params in [("me", {"fields": "user_id,username,account_type"}),
                             (ig.user_id or "me", {"fields": "username,followers_count,media_count"}),
                             (f"{ig.user_id}/content_publishing_limit", {"fields": "quota_usage,config"}),
                             (f"{ig.user_id}/media", {"fields": "id,timestamp", "limit": 2}),
                             ("me/permissions", {})]:
            try:
                print("OK  ", path, ig._get(path, **params))
            except InstagramError as e:
                print("FAIL", path, e)
    elif cmd == "fb-check":
        from .facebook import check
        check()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()

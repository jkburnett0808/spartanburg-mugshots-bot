"""Ready-to-go posts for when the sheriff's page is down or has no new mugshots.

    python -m mugbot.source_posts down preview.jpg     # preview only
    python -m mugbot.source_posts stale --queue        # after Joey approves: writes the image
                                                       # and state/special_post.json, then run
                                                       # daily.yml with step=special
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw

from .caption import hashtag_set
from .render import FG, H, LINE, MUTED, W, WALL, _caution_tape, _fit_font, _font, cover_theme

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("America/New_York")
HANDLE = "@spartanburg_mugshots"

POSTS = {
    "down": {
        "headline": ("BOOKINGS PAGE", "IS DOWN"),
        "sub": "THE COUNTY'S MUGSHOT PAGE ISN'T LOADING",
        "caption": "Even the bookings page needed a day off 📺\n\n"
                   "The Spartanburg County bookings page isn't loading right now, so there are no new "
                   "mugshots to share yet. We'll be back when it is.\n\n"
                   "Send this to whoever checks the line-up before their coffee ☕",
    },
    "stale": {
        "headline": ("NO NEW", "MUGSHOTS"),
        "sub": "NOTHING NEW ON THE COUNTY'S PAGE YET",
        "caption": "The line-up is empty 👀\n\n"
                   "No new mugshots have shown up on the Spartanburg County bookings page since our last "
                   "check. We'll post as soon as they do.\n\n"
                   "Drop this in the group chat that's been waiting on today's post 📲",
    },
}


def caption(kind: str, day: datetime) -> str:
    return f"{POSTS[kind]['caption']}\n\n{hashtag_set(3, day=day)}"  # slot 3 is rarely used by the daily carousels


def _tv(d: ImageDraw.ImageDraw, box, accent):
    """Old TV showing colour bars and NO SIGNAL."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) // 2
    d.line([cx, y0, cx - 130, y0 - 105], fill=MUTED, width=10)
    d.line([cx, y0, cx + 130, y0 - 105], fill=MUTED, width=10)
    d.rounded_rectangle(box, 50, fill=(38, 38, 42), outline=accent, width=8)
    sx0, sy0, sx1, sy1 = x0 + 50, y0 + 50, x1 - 50, y1 - 50
    bars = [(235, 235, 235), (235, 220, 40), (40, 215, 220), (50, 200, 70), (215, 60, 205), (215, 40, 45), (45, 70, 215)]
    step = (sx1 - sx0) / len(bars)
    for i, c in enumerate(bars):
        d.rectangle([sx0 + i * step, sy0, sx0 + (i + 1) * step, sy1], fill=c)
    my = (sy0 + sy1) // 2
    d.rectangle([sx0, my - 62, sx1, my + 62], fill=(14, 14, 16))
    d.text((cx, my), "NO SIGNAL", font=_font(84, True), fill=FG, anchor="mm")


def _empty_lineup(d: ImageDraw.ImageDraw, box, accent):
    """The height-chart wall with an empty photo frame."""
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=WALL)
    for i, inch in enumerate(range(78, 53, -2)):
        y = y0 + 24 + i * (y1 - y0 - 48) / 12
        major = inch % 6 == 0
        d.line([x0, y, x1, y], fill=LINE, width=3 if major else 1)
        if major:
            label = f"{inch // 12}'{inch % 12}\""
            d.text((x0 + 10, y - 4), label, font=_font(22, True), fill=LINE, anchor="ls")
            d.text((x1 - 10, y - 4), label, font=_font(22, True), fill=LINE, anchor="rs")
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    d.rectangle([cx - 190, y0 + 40, cx + 190, y1 - 40], fill=(38, 38, 42), outline=accent, width=8)
    d.text((cx, cy - 30), "?", font=_font(230, True), fill=accent, anchor="mm")
    d.text((cx, cy + 135), "NOBODY YET", font=_font(38, True), fill=FG, anchor="mm")


def render(kind: str, day: datetime) -> Image.Image:
    post, t = POSTS[kind], cover_theme(day)
    bg, accent = t["bg"], t["accent"]
    if sum(bg) > 380:
        bg = (14, 14, 16)
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    _caution_tape(d, 0, 70, "SPARTANBURG COUNTY", accent)
    if kind == "down":
        _tv(d, (150, 235, W - 150, 740), accent)
    else:
        _empty_lineup(d, (120, 130, W - 120, 740), accent)
    top, big = post["headline"]
    d.text((W // 2, 840), top, font=_fit_font(d, top, W - 120, 96), fill=FG, anchor="mm")
    d.text((W // 2, 970), big, font=_fit_font(d, big, W - 100, 150), fill=accent, anchor="mm")
    d.text((W // 2, 1080), post["sub"], font=_fit_font(d, post["sub"], W - 120, 34), fill=FG, anchor="mm")
    d.text((W // 2, 1138), day.strftime("%A · %b %-d").upper(), font=_font(32, True), fill=MUTED, anchor="mm")
    _caution_tape(d, H - 150, 50, "", accent)
    d.text((W // 2, H - 52), HANDLE, font=_font(38, True), fill=FG, anchor="mm")
    return img


def main(argv: list[str]) -> None:
    kind, target = argv
    day = datetime.now(TZ)
    img, text = render(kind, day), caption(kind, day)
    if target == "--queue":
        # a new name each time, so Instagram never fetches an old cached image
        rel = f"cards/cover-source-{kind}-{day:%Y%m%d-%H%M}.jpg"
        img.save(ROOT / rel, "JPEG", quality=92)
        (ROOT / "state" / "special_post.json").write_text(
            json.dumps({"image": rel, "caption": text}, ensure_ascii=False, indent=1))
    else:
        img.save(target, "JPEG", quality=92)
    print(text)


if __name__ == "__main__":
    main(sys.argv[1:])

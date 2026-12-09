"""Render a 1080x1350 (4:5) JPEG card for one booking.

Look: caution-tape borders, a big BOOKED banner with the day, the mugshot on a
line-up height chart, the name in yellow, and the charges as red tags.
"""
from __future__ import annotations

import io
import re
import textwrap
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
BG = (14, 14, 16)
FG = (245, 245, 245)
MUTED = (160, 160, 168)
YELLOW = (255, 210, 0)
RED = (215, 25, 35)
WALL = (205, 208, 212)
LINE = (60, 62, 66)

_FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans{b}.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-{B}.ttf",
    "/Library/Fonts/Arial{sp}{B}.ttf",
    "C:/Windows/Fonts/arial{bd}.ttf",
]
_CONDENSED = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf",
]

# Turn jail shorthand into words people understand.
_ABBREV = [
    (r"\bB/W\b", "BENCH WARRANT"),
    (r"\bSPTBG\b", "SPARTANBURG"),
    (r"\bMAG CT\b", "MAGISTRATE COURT"),
    (r"\bMUN CT\b", "MUNICIPAL COURT"),
    (r"\bFAMILY CT\b", "FAMILY COURT"),
    (r"\bGS CT\b", "GENERAL SESSIONS"),
    (r"\bCT\b", "COURT"),
    (r"\bDUS\b", "DRIVING UNDER SUSPENSION"),
    (r"\bDUI\b", "DUI"),
    (r"\bPOSS\b", "POSSESSION"),
    (r"\bMAL INJ PER PROP\b", "MALICIOUS INJURY TO PROPERTY"),
    (r"\bOBT\b", "OBTAINING"),
    (r"\b2D OFF\b", "2ND OFFENSE"),
    (r"\b1ST\b", "1ST"),
    (r"=>", "≥"),
]


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for p in _FONT_PATHS:
        path = p.format(b="-Bold" if bold else "", B="Bold" if bold else "Regular",
                        sp=" " if bold else "", bd="bd" if bold else "")
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def _condensed(size: int) -> ImageFont.FreeTypeFont:
    for p in _CONDENSED:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return _font(size, True)


def humanize(offense: str) -> str:
    o = offense.upper().strip()
    for pat, rep in _ABBREV:
        o = re.sub(pat, rep, o)
    return re.sub(r"\s+", " ", o)


def unique_offenses(booking) -> list[str]:
    seen, out = set(), []
    for c in booking.charges:
        o = c.offense.strip()
        if o and o not in seen:
            seen.add(o)
            out.append(o)
    return out


def _caution_tape(d: ImageDraw.ImageDraw, y0: int, h: int, text: str = ""):
    d.rectangle([0, y0, W, y0 + h], fill=YELLOW)
    step = 60
    for x in range(-h, W + h, step):
        d.polygon([(x, y0 + h), (x + h, y0), (x + h + step // 2, y0), (x + step // 2, y0 + h)], fill=(20, 20, 20))
    if text:
        f = _font(int(h * 0.55), True)
        tw = d.textlength(text, font=f) + 40
        d.rectangle([(W - tw) // 2, y0, (W + tw) // 2, y0 + h], fill=YELLOW)
        d.text((W // 2, y0 + h // 2), text, font=f, fill=(20, 20, 20), anchor="mm")


def _height_inches(h: str) -> int | None:
    m = re.match(r"(\d)'\s*(\d{1,2})", h or "")
    return int(m.group(1)) * 12 + int(m.group(2)) if m else None


def _day_line(arrested: str) -> str:
    try:
        dt = datetime.strptime(arrested, "%m/%d/%Y %H:%M")
        return dt.strftime("%A · %b %-d · %-I:%M %p").upper()
    except ValueError:
        return ""


def render_card(booking, photo_bytes: bytes | None, header: str = "BOOKED",
                handle: str = "@spartanburg_mugshots") -> bytes:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # caution tape top
    _caution_tape(d, 0, 56, "SPARTANBURG COUNTY")

    # BOOKED banner + day
    y = 80
    d.text((W // 2, y), (header or "BOOKED").upper(), font=_font(96, True), fill=RED, anchor="ma")
    y += 108
    day = _day_line(booking.arrested)
    if day:
        d.text((W // 2, y), day, font=_font(30, True), fill=FG, anchor="ma")
    y += 52

    # line-up height chart wall
    wx0, wx1, wy0, wy1 = 90, W - 90, y, y + 640
    d.rectangle([wx0, wy0, wx1, wy1], fill=WALL)
    top_in, bot_in = 78, 48  # 6'6" at top, 4'0" at bottom
    for inch in range(bot_in, top_in + 1, 2):
        yy = wy1 - (inch - bot_in) * (wy1 - wy0) / (top_in - bot_in)
        major = inch % 6 == 0
        d.line([wx0, yy, wx1, yy], fill=LINE, width=3 if major else 1)
        if major:
            lab = f"{inch // 12}'{inch % 12}\""
            d.text((wx0 + 10, yy - 4), lab, font=_font(22, True), fill=LINE, anchor="ls")
            d.text((wx1 - 10, yy - 4), lab, font=_font(22, True), fill=LINE, anchor="rs")

    # mugshot
    pw, ph = 470, 588
    px, py = (W - pw) // 2, wy0 + 26
    if photo_bytes:
        photo = Image.open(io.BytesIO(photo_bytes)).convert("RGB").resize((pw, ph), Image.LANCZOS)
        img.paste(photo, (px, py))
    else:
        d.rectangle([px, py, px + pw, py + ph], fill=(70, 70, 75))
        d.text((W // 2, py + ph // 2), "NO PHOTO", font=_font(40, True), fill=FG, anchor="mm")
    d.rectangle([px - 6, py - 6, px + pw + 6, py + ph + 6], outline=(20, 20, 20), width=6)

    # height marker
    hin = _height_inches(booking.height)
    if hin and bot_in <= hin <= top_in:
        yy = wy1 - (hin - bot_in) * (wy1 - wy0) / (top_in - bot_in)
        d.polygon([(px + pw + 14, yy), (px + pw + 40, yy - 14), (px + pw + 40, yy + 14)], fill=RED)
        d.text((px + pw + 46, yy), booking.height, font=_font(26, True), fill=RED, anchor="lm")

    # booking number plate
    plate = f"#{booking.booking_number}"
    f = _font(30, True)
    tw = d.textlength(plate, font=f) + 36
    d.rectangle([(W - tw) // 2, wy1 - 24, (W + tw) // 2, wy1 + 24], fill=(20, 20, 20))
    d.text((W // 2, wy1), plate, font=f, fill=FG, anchor="mm")

    # name
    y = wy1 + 44
    name = booking.name.upper()
    size = 70
    while size > 38 and d.textlength(name, font=_condensed(size)) > W - 80:
        size -= 3
    d.text((W // 2, y), name, font=_condensed(size), fill=YELLOW, anchor="ma")
    y += size + 10
    if booking.agency:
        d.text((W // 2, y), booking.agency.upper(), font=_font(24), fill=MUTED, anchor="ma")
        y += 40

    # charge tags
    offenses = [humanize(o) for o in unique_offenses(booking)]
    ft = _font(26, True)
    bottom_limit = H - 120
    shown = 0
    for i, o in enumerate(offenses):
        lines = textwrap.wrap(o, 52)[:2]
        bh = 16 + 32 * len(lines)
        if y + bh > bottom_limit or (shown == 3 and len(offenses) > 4):
            more = len(offenses) - shown
            d.text((W // 2, y + 4), f"+ {more} MORE CHARGE{'S' if more > 1 else ''}", font=ft, fill=RED, anchor="ma")
            break
        widest = max(d.textlength(l, font=ft) for l in lines)
        x0 = (W - widest) // 2 - 22
        d.rounded_rectangle([x0, y, W - x0, y + bh], radius=10, fill=RED)
        for j, l in enumerate(lines):
            d.text((W // 2, y + 8 + 32 * j), l, font=ft, fill=FG, anchor="ma")
        y += bh + 10
        shown += 1

    # footer
    _caution_tape(d, H - 100, 40)
    if handle:
        d.text((W // 2, H - 52), handle, font=_font(26, True), fill=FG, anchor="mt")
    d.text((W // 2, H - 22), "ARRESTED, NOT CONVICTED · PRESUMED INNOCENT", font=_font(18), fill=MUTED, anchor="mt")

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def render_cover(day_text: str, count: int | None = None, handle: str = "@spartanburg_mugshots",
                 part: int | None = None, parts: int | None = None) -> bytes:
    """First slide of a carousel: tells people to swipe."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    _caution_tape(d, 0, 70, "SPARTANBURG COUNTY")
    # faint height-chart lines in the background
    for i, yy in enumerate(range(200, 1150, 40)):
        d.line([0, yy, W, yy], fill=(40, 40, 46), width=3 if i % 3 == 0 else 1)
    d.text((W // 2, 300), "DAILY", font=_font(70, True), fill=FG, anchor="mm")
    d.text((W // 2, 440), "BOOKINGS", font=_font(150, True), fill=RED, anchor="mm")
    d.rectangle([140, 540, W - 140, 620], fill=YELLOW)
    d.text((W // 2, 580), day_text.upper(), font=_font(46, True), fill=(20, 20, 20), anchor="mm")
    if parts and parts > 1:
        d.text((W // 2, 700), f"{part} OF {parts}", font=_font(88, True), fill=FG, anchor="mm")
    if count:
        d.text((W // 2, 790), f"{count} BOOKED", font=_font(40, True), fill=MUTED, anchor="mm")
    d.text((W // 2, 900), "SWIPE", font=_font(96, True), fill=YELLOW, anchor="mm")
    ax = W // 2
    d.polygon([(ax - 60, 980), (ax + 60, 980), (ax + 60, 960), (ax + 130, 1010), (ax + 60, 1060), (ax + 60, 1040), (ax - 60, 1040)], fill=YELLOW)
    _caution_tape(d, H - 150, 50)
    d.text((W // 2, H - 80), handle, font=_font(36, True), fill=FG, anchor="mm")
    d.text((W // 2, H - 35), "ARRESTED, NOT CONVICTED · PRESUMED INNOCENT", font=_font(20), fill=MUTED, anchor="mm")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue()

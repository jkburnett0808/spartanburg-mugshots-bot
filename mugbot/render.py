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


def _caution_tape(d: ImageDraw.ImageDraw, y0: int, h: int, text: str = "", color=None):
    color = color or YELLOW
    d.rectangle([0, y0, W, y0 + h], fill=color)
    step = 60
    for x in range(-h, W + h, step):
        d.polygon([(x, y0 + h), (x + h, y0), (x + h + step // 2, y0), (x + step // 2, y0 + h)], fill=(20, 20, 20))
    if text:
        f = _font(int(h * 0.55), True)
        tw = d.textlength(text, font=f) + 40
        d.rectangle([(W - tw) // 2, y0, (W + tw) // 2, y0 + h], fill=color)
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


def card_colors(theme: dict | None) -> tuple:
    """(background, accent, second color) for a person card. No theme = the classic
    black / yellow / red card."""
    if not theme or theme.get("name") in ("classic", "lineup"):
        return BG, YELLOW, RED
    bg, accent = theme["bg"], theme["accent"]
    if sum(bg) > 380:  # light cover (ink): keep the card dark so white text stays readable
        bg = (20, 20, 20)
    if theme.get("name") in ("ink",):
        return bg, accent, accent
    return bg, accent, tuple(int(c * 0.72) for c in accent)


def render_card(booking, photo_bytes: bytes | None, header: str = "BOOKED",
                handle: str = "@spartanburg_mugshots", theme: dict | None = None) -> bytes:
    """theme: that post's cover theme, so the person cards match the cover's colors
    (Joey, Dec 21: "make the person cards color scheme match the cover color scheme")."""
    bg, accent, deep = card_colors(theme)
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)

    # caution tape top
    _caution_tape(d, 0, 56, "SPARTANBURG COUNTY", accent)

    # BOOKED banner + day
    y = 80
    d.text((W // 2, y), (header or "BOOKED").upper(), font=_font(96, True), fill=deep, anchor="ma")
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
        d.polygon([(px + pw + 14, yy), (px + pw + 40, yy - 14), (px + pw + 40, yy + 14)], fill=deep)
        d.text((px + pw + 46, yy), booking.height, font=_font(26, True), fill=deep, anchor="lm")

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
    d.text((W // 2, y), name, font=_condensed(size), fill=accent, anchor="ma")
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
            d.text((W // 2, y + 4), f"+ {more} MORE CHARGE{'S' if more > 1 else ''}", font=ft, fill=deep, anchor="ma")
            break
        widest = max(d.textlength(l, font=ft) for l in lines)
        x0 = (W - widest) // 2 - 22
        d.rounded_rectangle([x0, y, W - x0, y + bh], radius=10, fill=deep)
        for j, l in enumerate(lines):
            d.text((W // 2, y + 8 + 32 * j), l, font=ft, fill=FG, anchor="ma")
        y += bh + 10
        shown += 1

    # footer
    _caution_tape(d, H - 100, 40, "", accent)
    if handle:
        d.text((W // 2, H - 52), handle, font=_font(26, True), fill=FG, anchor="mt")
    d.text((W // 2, H - 22), "ARRESTED, NOT CONVICTED · PRESUMED INNOCENT", font=_font(18), fill=MUTED, anchor="mt")

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue()


# Cover themes: a different look every day (picked by date, cycles every 10 days;
# weekday-specific headlines on Mon/Fri/Sat/Sun).
COVER_THEMES = [
    {"name": "classic", "bg": (14, 14, 16), "accent": RED, "band": YELLOW, "pattern": "lines", "headline": ("DAILY", "BOOKINGS")},
    {"name": "blueline", "bg": (8, 18, 44), "accent": (60, 140, 255), "band": FG, "pattern": "diag", "headline": ("HUB CITY", "ROLL CALL")},
    {"name": "siren", "bg": (30, 6, 8), "accent": (255, 60, 60), "band": (60, 140, 255), "pattern": "burst", "headline": ("FRESH", "BATCH")},
    {"name": "lineup", "bg": (24, 24, 28), "accent": YELLOW, "band": RED, "pattern": "grid", "headline": ("LINE-UP", "TIME")},
    {"name": "neon", "bg": (10, 10, 10), "accent": (0, 230, 140), "band": (255, 0, 140), "pattern": "dots", "headline": ("WHO GOT", "BOOKED?")},
    {"name": "orange", "bg": (20, 16, 12), "accent": (255, 120, 0), "band": FG, "pattern": "diag", "headline": ("THE DAILY", "LINE-UP")},
    {"name": "purple", "bg": (22, 10, 36), "accent": (190, 90, 255), "band": YELLOW, "pattern": "burst", "headline": ("SPARTANBURG", "BOOKINGS")},
    {"name": "teal", "bg": (6, 26, 28), "accent": (0, 210, 210), "band": (255, 120, 0), "pattern": "grid", "headline": ("BOOKED &", "LOADED")},
    {"name": "ink", "bg": (240, 236, 226), "accent": RED, "band": (20, 20, 20), "pattern": "lines", "headline": ("TODAY'S", "BOOKINGS")},
    {"name": "gold", "bg": (16, 14, 6), "accent": (255, 200, 40), "band": RED, "pattern": "dots", "headline": ("NEW DAY", "NEW FACES")},
]
AFTERNOON_HEADLINES = [("AFTERNOON", "UPDATE"), ("3 O'CLOCK", "DROP"), ("SINCE THIS", "MORNING"), ("PM", "BOOKINGS"), ("ROUND", "TWO")]
PATTERNS = ["lines", "diag", "burst", "grid", "dots"]
WEEKDAY_HEADLINES = {0: ("MUGSHOT", "MONDAY"), 4: ("FRIDAY", "FILES"), 5: ("SATURDAY", "SHIFT"), 6: ("SUNDAY", "ROUNDUP")}


def cover_theme(day: datetime | None = None) -> dict:
    """One theme per day: the 8 AM and 3 PM posts share the design, colours and pattern,
    and every day gets a new one (Joey, Dec 21: "Each day I want the am and pm themes to
    match but everyday needs a new theme"). Only the headline text says AM or PM."""
    day = day or datetime.now()
    i = day.toordinal() % (len(COVER_THEMES) * len(PATTERNS))
    t = dict(COVER_THEMES[i % len(COVER_THEMES)])
    t["pattern"] = PATTERNS[(i + i // len(COVER_THEMES)) % len(PATTERNS)]
    if day.weekday() in WEEKDAY_HEADLINES:
        t["headline"] = WEEKDAY_HEADLINES[day.weekday()]
    if day.hour >= 12:  # afternoon post: same look, its own headline
        t["headline"] = AFTERNOON_HEADLINES[day.toordinal() % len(AFTERNOON_HEADLINES)]
    t.update(post_colors(day))
    t["layout"] = cover_layout(day)
    if day.date().isoformat() == "2026-12-21":  # match the morning post that went out under the old rules
        t.update(name="blueline", bg=(8, 18, 44), accent=(60, 140, 255), band=FG, pattern="grid", layout="mosaic")
    from .reel import day_override
    if day_override(day).get("layout"):  # carousel cover and Reel opener stay matched
        t["layout"] = day_override(day)["layout"]
    return t


def post_colors(day: datetime) -> dict:
    """A fresh color scheme for every day (AM and PM share it), not just 10 (Joey, Dec 21: "Don't limit yourself
    to 10 colors"). The hue steps by the golden ratio each post, so back-to-back posts are far
    apart on the color wheel and a hue never exactly repeats; saturation and the background
    shade vary too."""
    import colorsys
    k = day.toordinal()  # one scheme per day, shared by the AM and PM posts
    h = (k * 0.6180339887) % 1.0
    sat = 0.65 + 0.3 * ((k * 0.7548776662) % 1.0)
    dark = 0.10 + 0.08 * ((k * 0.5698402910) % 1.0)

    def rgb(hh, ss, vv):
        return tuple(int(c * 255) for c in colorsys.hsv_to_rgb(hh % 1.0, ss, vv))
    accent = rgb(h, sat, 1.0)
    # keep very dark hues (deep blue/purple) bright enough to read on a dark background
    if sum(accent) < 330:
        accent = rgb(h, sat * 0.7, 1.0)
    return {"name": f"hue-{int(h * 360)}", "accent": accent,
            "bg": rgb(h, 0.75, dark), "band": rgb(h + 0.5, 0.8, 1.0)}


def cover_layout(day: datetime | None = None) -> str:
    """Which cover design to use. Changes every post; the 3 PM post uses a different
    design from that morning's. Works for any number of designs."""
    from .covers import LAYOUT_ORDER
    day = day or datetime.now()
    import math
    n = len(LAYOUT_ORDER)
    stride = next(s for s in (7, 5, 11, 13, 3, 1) if math.gcd(s, n) == 1)  # visits every design
    k = day.toordinal() * stride  # same design for the day's AM and PM posts
    return LAYOUT_ORDER[k % n]


def _shade(c, amt):
    return tuple(max(0, min(255, v + amt)) for v in c)


def _pattern(d: ImageDraw.ImageDraw, kind: str, bg):
    light = sum(bg) > 380
    c = _shade(bg, -22 if light else 26)
    if kind == "lines":
        for i, yy in enumerate(range(200, 1150, 40)):
            d.line([0, yy, W, yy], fill=c, width=3 if i % 3 == 0 else 1)
    elif kind == "diag":
        for x in range(-H, W, 70):
            d.line([x, H, x + H, 0], fill=c, width=18)
    elif kind == "grid":
        for x in range(0, W, 90):
            d.line([x, 0, x, H], fill=c, width=2)
        for y in range(0, H, 90):
            d.line([0, y, W, y], fill=c, width=2)
    elif kind == "dots":
        for y in range(160, H - 160, 50):
            for x in range(25 if (y // 50) % 2 else 50, W, 50):
                d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=c)
    elif kind == "burst":
        import math
        cx, cy = W // 2, 560
        for k in range(24):
            a0, a1 = math.tau * k / 24, math.tau * (k + 0.5) / 24
            d.polygon([(cx, cy), (cx + 1600 * math.cos(a0), cy + 1600 * math.sin(a0)),
                       (cx + 1600 * math.cos(a1), cy + 1600 * math.sin(a1))], fill=c)


def _fit_font(d, text, max_w, size):
    while size > 40 and d.textlength(text, font=_font(size, True)) > max_w:
        size -= 6
    return _font(size, True)


# designs whose headline runs the full width up top get the badge lower down instead
# Which corner the AM/PM ribbon sits in, per cover design (default top-right).
_BADGE_CORNER = {}


def _ampm_badge(img, t: dict, day_text: str, layout: str = "") -> None:
    """Diagonal corner ribbon reading "AM BOOKINGS" / "PM BOOKINGS" on every cover
    (Joey, Dec 23: "Change the 8am to just am bookings or something and more towards
    the corners or edge")."""
    import re
    m = re.search(r"\b(AM|PM)$", day_text.strip())
    if not m:
        return
    label = m.group(1) + " BOOKINGS"
    fill = t.get("accent", YELLOW)
    edge = t.get("band", FG)
    if sum(fill) > 600 and sum(edge) > 600:
        edge = (20, 20, 20)
    ink = (20, 20, 20) if sum(fill) > 380 else FG
    L, h = 500, 72
    strip = Image.new("RGBA", (L, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(strip)
    sd.rectangle([0, 0, L, h], fill=edge + (255,))
    sd.rectangle([0, 7, L, h - 8], fill=fill + (255,))
    sd.text((L // 2, h // 2), label, font=_font(33, True), fill=ink, anchor="mm")
    corner = _BADGE_CORNER.get(layout, "br")
    off = 116
    if corner == "tr":
        rot, c = strip.rotate(-45, expand=True, resample=Image.BICUBIC), (W - off, off)
    elif corner == "tl":
        rot, c = strip.rotate(45, expand=True, resample=Image.BICUBIC), (off, off)
    elif corner == "br":
        rot, c = strip.rotate(45, expand=True, resample=Image.BICUBIC), (W - off, H - off)
    else:
        rot, c = strip.rotate(-45, expand=True, resample=Image.BICUBIC), (off, H - off)
    img.paste(rot, (c[0] - rot.width // 2, c[1] - rot.height // 2), rot)


def _no_swipe(s: str) -> str:
    """Drop swipe cues and arrows from a line of cover text (for Reel openers)."""
    import re
    s = re.sub(r"(?i)\bswipe\b(\s+(to|for)\b[^·.?]*)?\.?", "", s)
    s = re.sub(r"[➜→👉]", "", s)
    s = re.sub(r"\s*·\s*(·\s*)+", " · ", s)
    return re.sub(r"^[\s·]+|[\s·]+$", "", s).replace("  ", " ").strip()


def render_cover(day_text: str, count: int | None = None, handle: str = "@spartanburg_mugshots",
                 part: int | None = None, parts: int | None = None, day: datetime | None = None,
                 theme: dict | None = None, cards: list | None = None,
                 layout: str | None = None, reel: bool = False) -> bytes:
    """First slide of a carousel: tells people to swipe. Design and colours change daily.
    `cards` = paths of this carousel's booking cards (faces are cropped from them).
    reel=True: the same cover for a Reel opener, with every "swipe" cue and arrow taken out
    (Joey, Jan 1: "remove the swipe note on the reel its auto")."""
    if reel:
        from . import covers as _cv
        orig_text, orig_arrow = ImageDraw.ImageDraw.text, _cv._arrow
        def text(self, xy, txt, *a, **k):
            if isinstance(txt, str):
                txt = _no_swipe(txt)
                if not txt:
                    return
            return orig_text(self, xy, txt, *a, **k)
        ImageDraw.ImageDraw.text, _cv._arrow = text, (lambda *a, **k: None)
        try:
            return render_cover(day_text, count, handle, part, parts, day, theme, cards, layout)
        finally:
            ImageDraw.ImageDraw.text, _cv._arrow = orig_text, orig_arrow
    t = dict(theme or cover_theme(day))
    layout = layout or t.get("layout") or "poster"
    from .covers import LAYOUTS, load_faces, _save
    fn = LAYOUTS.get(layout)
    if fn is not None:
        faces = load_faces(cards or [])
        img = fn(t, day_text, count, part, parts, faces, handle)
        _ampm_badge(img, t, day_text, layout)
        return _save(img)
    bg, accent, band = t["bg"], t["accent"], t["band"]
    light = sum(bg) > 380
    fg = (20, 20, 20) if light else FG
    muted = (90, 90, 90) if light else MUTED
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    _pattern(d, t["pattern"], bg)
    _caution_tape(d, 0, 70, "SPARTANBURG COUNTY")
    top, big = t["headline"]
    d.text((W // 2, 290), top, font=_fit_font(d, top, W - 160, 84), fill=fg, anchor="mm")
    d.text((W // 2, 430), big, font=_fit_font(d, big, W - 100, 150), fill=accent, anchor="mm")
    band_txt = (20, 20, 20) if sum(band) > 380 else FG
    d.rectangle([140, 540, W - 140, 620], fill=band)
    d.text((W // 2, 580), day_text.upper(), font=_font(46, True), fill=band_txt, anchor="mm")
    if parts and parts > 1:
        d.text((W // 2, 700), f"{part} OF {parts}", font=_font(88, True), fill=fg, anchor="mm")
    if count:
        d.text((W // 2, 790), f"{count} BOOKED", font=_font(40, True), fill=muted, anchor="mm")
    d.text((W // 2, 900), "SWIPE", font=_font(96, True), fill=accent, anchor="mm")
    ax = W // 2
    d.polygon([(ax - 60, 980), (ax + 60, 980), (ax + 60, 960), (ax + 130, 1010), (ax + 60, 1060), (ax + 60, 1040), (ax - 60, 1040)], fill=accent)
    _caution_tape(d, H - 150, 50)
    d.rectangle([0, H - 100, W, H], fill=bg)
    d.text((W // 2, H - 70), handle, font=_font(36, True), fill=fg, anchor="mm")
    d.text((W // 2, H - 28), "ARRESTED, NOT CONVICTED · PRESUMED INNOCENT", font=_font(20), fill=muted, anchor="mm")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue()

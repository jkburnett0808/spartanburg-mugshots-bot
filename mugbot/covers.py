"""Ten distinct carousel cover layouts. One is picked per day (see render.cover_layout),
then painted in that day's colour theme, so both the design and the colours change.

Every layout keeps the same job: say what day it is, how many were booked, which part
this is, tell people to swipe, and carry the handle + presumed-innocent line.
"""
from __future__ import annotations

import io
import math
import random
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .render import (FG, MUTED, RED, YELLOW, W, H, _caution_tape, _condensed, _fit_font,
                     _font, _pattern, _shade)

# where the mugshot sits on a rendered booking card
PHOTO_BOX = (305, 266, 775, 854)
DISCLAIMER = "ARRESTED, NOT CONVICTED · PRESUMED INNOCENT"
INK = (20, 20, 20)
PAPER = (241, 234, 218)


def _ttf(name: str, size: int, fallback_bold=True):
    p = Path("/usr/share/fonts/truetype/dejavu") / name
    if p.exists():
        return ImageFont.truetype(str(p), size)
    alt = {"DejaVuSerif-Bold.ttf": "LiberationSerif-Bold.ttf",
           "DejaVuSansMono-Bold.ttf": "LiberationMono-Bold.ttf"}.get(name)
    if alt and (Path("/usr/share/fonts/truetype/liberation") / alt).exists():
        return ImageFont.truetype(str(Path("/usr/share/fonts/truetype/liberation") / alt), size)
    return _font(size, fallback_bold)


def serif(size):
    return _ttf("DejaVuSerif-Bold.ttf", size)


def mono(size):
    return _ttf("DejaVuSansMono-Bold.ttf", size)


def _fit(d, text, max_w, size, maker=None, floor=28):
    maker = maker or (lambda s: _font(s, True))
    while size > floor and d.textlength(text, font=maker(size)) > max_w:
        size -= 4
    return maker(size)


def load_faces(card_paths, limit=20) -> list[Image.Image]:
    """Crop the mugshot out of rendered booking cards."""
    faces = []
    for p in card_paths[:limit]:
        try:
            im = Image.open(p).convert("RGB")
            if im.size == (W, H):
                faces.append(im.crop(PHOTO_BOX))
            else:
                faces.append(ImageOps.fit(im, (470, 588)))
        except Exception:
            continue
    return faces


def _fitface(face, w, h):
    return ImageOps.fit(face, (w, h), Image.LANCZOS, centering=(0.5, 0.35))


def _paste_rotated(img, tile, xy, angle):
    rot = tile.convert("RGBA").rotate(angle, expand=True, resample=Image.BICUBIC)
    img.paste(rot, (int(xy[0] - rot.width / 2), int(xy[1] - rot.height / 2)), rot)


def _arrow(d, cx, cy, color, s=1.0):
    pts = [(-60, -30), (60, -30), (60, -50), (130, 0), (60, 50), (60, 30), (-60, 30)]
    d.polygon([(cx + x * s, cy + y * s) for x, y in pts], fill=color)


def _footer(img, d, bg, handle, tape=True):
    light = sum(bg) > 380
    fg, muted = (INK, (90, 90, 90)) if light else (FG, MUTED)
    if tape:
        _caution_tape(d, H - 150, 50)
    d.rectangle([0, H - 100, W, H], fill=bg)
    d.text((W // 2, H - 70), handle, font=_font(36, True), fill=fg, anchor="mm")
    d.text((W // 2, H - 28), DISCLAIMER, font=_font(20), fill=muted, anchor="mm")


def _part_text(part, parts):
    return f"{part} OF {parts}" if parts and parts > 1 else ""


def _save(img):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return buf.getvalue()


def _face_row(img, faces, y, h, n=4, x0=60, x1=W - 60, gap=16, border=FG):
    """Row of n mugshots with a thin border."""
    if not faces:
        return
    n = min(n, max(1, len(faces)))
    w = (x1 - x0 - (n - 1) * gap) // n
    d = ImageDraw.Draw(img)
    for i in range(n):
        x = x0 + i * (w + gap)
        d.rectangle([x - 5, y - 5, x + w + 5, y + h + 5], fill=border)
        img.paste(_fitface(faces[i % len(faces)], w, h), (x, y))


# ---------------------------------------------------------------- layouts

def poster(t, day_text, count, part, parts, faces, handle):
    """The original poster look, now with a row of today's faces."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    _pattern(d, t["pattern"], bg)
    _caution_tape(d, 0, 70, "SPARTANBURG COUNTY")
    fg = INK if sum(bg) > 380 else FG
    top_l, big = t["headline"]
    d.text((W // 2, 160), top_l, font=_fit(d, top_l, W - 160, 76), fill=fg, anchor="mm")
    d.text((W // 2, 275), big, font=_fit(d, big, W - 100, 140), fill=accent, anchor="mm")
    d.rectangle([140, 365, W - 140, 435], fill=band)
    d.text((W // 2, 400), day_text.upper(), font=_fit(d, day_text.upper(), W - 320, 42), fill=INK if sum(band) > 380 else FG, anchor="mm")
    _face_row(img, faces, 480, 300, n=4)
    d = ImageDraw.Draw(img)
    pt = _part_text(part, parts)
    line = " · ".join(x for x in (pt, f"{count} BOOKED" if count else "") if x)
    d.text((W // 2, 850), line, font=_font(48, True), fill=fg, anchor="mm")
    d.text((W // 2, 950), "SWIPE", font=_font(92, True), fill=accent, anchor="mm")
    _arrow(d, W // 2, 1060, accent, 0.8)
    _footer(img, d, bg, handle)
    return img


def face_grid(t, day_text, count, part, parts, faces, handle):
    """3x3 wall of today's faces with a headline band across the middle."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    cw, ch, gap, top = 352, 330, 12, 18
    # Fill the fully visible top and bottom rows first, so with 6 or fewer people
    # nobody shows twice; the middle row is mostly hidden behind the band.
    slots = [0, 1, 2, 6, 7, 8, 3, 4, 5]
    for k, i in enumerate(slots):
        r, c = divmod(i, 3)
        x, y = 6 + c * (cw + gap // 2 + 1), top + r * (ch + gap)
        if faces:
            img.paste(_fitface(faces[k % len(faces)], cw, ch), (x, y))
        else:
            d.rectangle([x, y, x + cw, y + ch], fill=_shade(bg, 30))
    # darken the grid a touch so the band pops
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle([0, 0, W, top + 3 * ch + 2 * gap], fill=(0, 0, 0, 70))
    img.paste(shade, (0, 0), shade)
    d = ImageDraw.Draw(img)
    top_l, big = t["headline"]
    d.rectangle([0, 400, W, 650], fill=band)
    btxt = INK if sum(band) > 380 else FG
    d.text((W // 2, 465), top_l, font=_fit(d, top_l, W - 120, 70), fill=btxt, anchor="mm")
    d.text((W // 2, 570), big, font=_fit(d, big, W - 80, 130), fill=accent if accent != band else btxt, anchor="mm")
    y = top + 3 * ch + 2 * gap + 22
    d.rectangle([0, y - 22, W, H], fill=bg)
    line = f"{day_text.upper()}   ·   {count} BOOKED" if count else day_text.upper()
    d.text((W // 2, y + 20), line, font=_fit(d, line, W - 80, 40), fill=FG if sum(bg) < 380 else INK, anchor="mm")
    pt = _part_text(part, parts)
    d.text((W // 2 - 40, y + 82), ("SWIPE" + (f"  ·  {pt}" if pt else "")), font=_font(44, True), fill=accent, anchor="mm")
    _footer(img, d, bg, handle)
    return img


def spotlight(t, day_text, count, part, parts, faces, handle):
    """One big face, mugshot-board style, with '+N more inside'."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    _pattern(d, t["pattern"], bg)
    _caution_tape(d, 0, 70, "SPARTANBURG COUNTY")
    top_l, big = t["headline"]
    d.text((W // 2, 140), f"{top_l} {big}", font=_fit(d, f"{top_l} {big}", W - 100, 84), fill=accent, anchor="mm")
    fw, fh = 600, 700
    fx, fy = (W - fw) // 2, 200
    d.rectangle([fx - 14, fy - 14, fx + fw + 14, fy + fh + 14], fill=FG)
    if faces:
        img.paste(_fitface(faces[0], fw, fh), (fx, fy))
    else:
        d.rectangle([fx, fy, fx + fw, fy + fh], fill=(70, 70, 75))
    d.rectangle([fx - 14, fy + fh - 90, fx + fw + 14, fy + fh + 14], fill=band)
    btxt = INK if sum(band) > 380 else FG
    more = (count or 1) - 1
    d.text((W // 2, fy + fh - 38), f"+{more} MORE INSIDE" if more > 0 else "SWIPE", font=_font(58, True), fill=btxt, anchor="mm")
    fg = FG if sum(bg) < 380 else INK
    d.text((W // 2, 985), day_text.upper(), font=_fit(d, day_text.upper(), W - 100, 46), fill=fg, anchor="mm")
    pt = _part_text(part, parts)
    sw = "SWIPE" + (f" · {pt}" if pt else "")
    f = _font(64, True)
    tw = d.textlength(sw, font=f)
    x0 = W // 2 - (tw + 30 + 95) / 2
    d.text((x0, 1065), sw, font=f, fill=accent, anchor="lm")
    _arrow(d, x0 + tw + 30 + 40, 1065, accent, 0.5)
    _footer(img, d, bg, handle)
    return img


def newspaper(t, day_text, count, part, parts, faces, handle):
    """Front page of 'The Hub City Blotter'."""
    accent = t["accent"]
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.text((W // 2, 95), "THE HUB CITY BLOTTER", font=_fit(d, "THE HUB CITY BLOTTER", W - 90, 96, serif), fill=INK, anchor="mm")
    d.line([45, 160, W - 45, 160], fill=INK, width=5)
    d.line([45, 170, W - 45, 170], fill=INK, width=2)
    d.text((50, 195), day_text.upper(), font=_font(26, True), fill=INK, anchor="lm")
    d.text((W - 50, 195), "DAILY EDITION · FREE", font=_font(26, True), fill=INK, anchor="rm")
    d.line([45, 220, W - 45, 220], fill=INK, width=2)
    head1 = f"{count} BOOKED IN" if count else "TODAY'S BOOKINGS"
    head2 = "SPARTANBURG COUNTY" if count else "ARE IN"
    d.text((W // 2, 300), head1, font=_fit(d, head1, W - 90, 120, serif), fill=INK, anchor="mm")
    d.text((W // 2, 410), head2, font=_fit(d, head2, W - 90, 92, serif), fill=accent if sum(accent) < 600 else RED, anchor="mm")
    pt = _part_text(part, parts)
    sub = "Full line-up inside" + (f", part {part} of {parts}" if pt else "") + ". Swipe to read on."
    d.text((W // 2, 485), sub, font=_ttf("DejaVuSerif.ttf", 34, False), fill=(60, 60, 60), anchor="mm")
    # two photos + text columns
    pw, ph = 300, 375
    for k, x in enumerate((60, W - 60 - pw)):
        y = 540
        if faces:
            g = ImageOps.grayscale(_fitface(faces[k % len(faces)], pw, ph)).convert("RGB")
            img.paste(g, (x, y))
        else:
            d.rectangle([x, y, x + pw, y + ph], fill=(150, 150, 150))
        d.rectangle([x, y, x + pw, y + ph], outline=INK, width=3)
    rng = random.Random(count or 7)
    cx0, cx1 = 60 + pw + 30, W - 60 - pw - 30
    for i, y in enumerate(range(548, 912, 26)):
        w = cx1 - cx0 if i % 6 != 5 else int((cx1 - cx0) * rng.uniform(0.4, 0.8))
        d.rectangle([cx0, y, cx0 + w, y + 10], fill=(150, 145, 135))
    d.rectangle([60, 945, W - 60, 1050], fill=INK)
    d.text((W // 2, 997), "SWIPE FOR THE FULL STORY  ➜", font=_fit(d, "SWIPE FOR THE FULL STORY  ➜", W - 160, 52), fill=PAPER, anchor="mm")
    d.line([45, 1090, W - 45, 1090], fill=INK, width=2)
    d.text((W // 2, 1135), "Everyone shown is presumed innocent until proven guilty in court.", font=_ttf("DejaVuSerif.ttf", 26, False), fill=(60, 60, 60), anchor="mm")
    _footer(img, d, PAPER, handle, tape=False)
    return img


def booking_slip(t, day_text, count, part, parts, faces, handle):
    """Typed booking report with a rubber stamp."""
    accent = t["accent"]
    img = Image.new("RGB", (W, H), (60, 62, 66))
    d = ImageDraw.Draw(img)
    sx0, sy0, sx1, sy1 = 70, 60, W - 70, H - 170
    d.rectangle([sx0 + 12, sy0 + 12, sx1 + 12, sy1 + 12], fill=(30, 30, 32))
    d.rectangle([sx0, sy0, sx1, sy1], fill=(250, 248, 240))
    d.rectangle([sx0, sy0, sx1, sy0 + 110], fill=INK)
    d.text((W // 2, sy0 + 55), "DAILY BOOKING REPORT", font=_fit(d, "DAILY BOOKING REPORT", sx1 - sx0 - 60, 64, mono), fill=(250, 248, 240), anchor="mm")
    rows = [("AGENCY", "SPARTANBURG CO."), ("DATE", day_text.upper()), ("TOTAL BOOKED", str(count or "-")),
            ("SHEET", f"{part} OF {parts}" if parts and parts > 1 else "1 OF 1"), ("STATUS", "PRESUMED INNOCENT")]
    y = sy0 + 160
    for k, v in rows:
        d.text((sx0 + 40, y), k + ":", font=mono(34), fill=(90, 90, 90), anchor="lm")
        d.text((sx0 + 380, y), v, font=_fit(d, v, sx1 - sx0 - 420, 40, mono), fill=INK, anchor="lm")
        d.line([sx0 + 375, y + 28, sx1 - 40, y + 28], fill=(180, 180, 180), width=2)
        y += 92
    # small photo strip
    if faces:
        n = min(4, len(faces))
        tw = (sx1 - sx0 - 80 - (n - 1) * 16) // n
        for i in range(n):
            img.paste(_fitface(faces[i], tw, int(tw * 1.2)), (sx0 + 40 + i * (tw + 16), y + 10))
    # stamp
    stamp = Image.new("RGBA", (500, 160), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    col = accent if sum(accent) < 600 and accent != (20, 20, 20) else RED
    sd.rounded_rectangle([8, 8, 492, 152], radius=20, outline=col + (225,), width=10)
    sd.text((250, 80), "BOOKED", font=_font(104, True), fill=col + (225,), anchor="mm")
    _paste_rotated(img, stamp, (W // 2 + 150, sy1 - 215), 9)
    d = ImageDraw.Draw(img)
    d.text((W // 2, sy1 - 50), "SWIPE TO SEE THE LINE-UP  ➜", font=_fit(d, "SWIPE TO SEE THE LINE-UP  ➜", sx1 - sx0 - 60, 48, mono), fill=INK, anchor="mm")
    _footer(img, d, (60, 62, 66), handle, tape=True)
    return img


def scoreboard(t, day_text, count, part, parts, faces, handle):
    """Stadium LED scoreboard showing today's count."""
    accent = t["accent"]
    led = accent if sum(accent) > 200 else YELLOW
    img = Image.new("RGB", (W, H), (8, 8, 10))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([50, 60, W - 50, 1130], radius=30, fill=(28, 28, 32), outline=(90, 90, 96), width=8)
    d.text((W // 2, 140), "HUB CITY", font=_font(60, True), fill=FG, anchor="mm")
    d.text((W // 2, 205), "BOOKINGS BOARD", font=_font(40, True), fill=MUTED, anchor="mm")
    # dot-matrix number
    num = str(count or 0)
    big = Image.new("L", (900, 420), 0)
    bd = ImageDraw.Draw(big)
    f = _fit(bd, num, 860, 400)
    bd.text((450, 210), num, font=f, fill=255, anchor="mm")
    step = 14
    for y in range(0, 420, step):
        for x in range(0, 900, step):
            on = big.getpixel((x, y)) > 128
            c = led if on else (40, 40, 44)
            d.ellipse([90 + x, 260 + y, 90 + x + step - 4, 260 + y + step - 4], fill=c)
    d.text((W // 2, 730), "BOOKED", font=_font(90, True), fill=led, anchor="mm")
    pt = _part_text(part, parts)
    bar = day_text.upper() + (f" · {pt.replace(' OF ', '/')}" if pt else "")
    d.rectangle([110, 790, W - 110, 850], fill=(14, 14, 16))
    d.text((W // 2, 820), bar, font=_fit(d, bar, W - 260, 40), fill=FG, anchor="mm")
    _face_row(img, faces, 880, 175, n=5, x0=100, x1=W - 100, gap=12, border=led)
    d = ImageDraw.Draw(img)
    d.text((W // 2, 1095), "SWIPE  ➜", font=_font(44, True), fill=FG, anchor="mm")
    _footer(img, d, (8, 8, 10), handle)
    return img


def polaroids(t, day_text, count, part, parts, faces, handle):
    """Cork board with pinned instant photos and a sticky note."""
    img = Image.new("RGB", (W, H), (176, 128, 82))
    d = ImageDraw.Draw(img)
    rng = random.Random((count or 3) * 31 + (part or 1))
    for _ in range(2600):
        x, y = rng.randrange(W), rng.randrange(H)
        c = rng.choice([(150, 105, 64), (196, 148, 100), (165, 118, 74)])
        d.ellipse([x, y, x + 4, y + 4], fill=c)
    spots = [(260, 250, -8), (800, 230, 7), (540, 500, 3), (240, 740, 6), (830, 760, -6)]
    for i, (x, y, a) in enumerate(spots):
        tile = Image.new("RGB", (330, 390), (250, 250, 246))
        if faces:
            tile.paste(_fitface(faces[i % len(faces)], 290, 300), (20, 20))
        else:
            ImageDraw.Draw(tile).rectangle([20, 20, 310, 320], fill=(90, 90, 95))
        _paste_rotated(img, tile, (x, y), a)
        d = ImageDraw.Draw(img)
        d.ellipse([x - 14, y - 205, x + 14, y - 177], fill=RED, outline=(120, 10, 10), width=3)
    # sticky note
    note = Image.new("RGB", (470, 300), t["band"] if sum(t["band"]) > 380 else YELLOW)
    nd = ImageDraw.Draw(note)
    top_l, big = t["headline"]
    nd.text((235, 70), top_l, font=_fit(nd, top_l, 420, 56), fill=INK, anchor="mm")
    nd.text((235, 145), big, font=_fit(nd, big, 420, 72), fill=RED, anchor="mm")
    nd.text((235, 215), day_text.upper(), font=_fit(nd, day_text.upper(), 420, 30), fill=INK, anchor="mm")
    nd.text((235, 262), (f"{count} BOOKED" if count else "") + (f" · {_part_text(part, parts)}" if _part_text(part, parts) else ""), font=_font(28, True), fill=INK, anchor="mm")
    _paste_rotated(img, note, (W // 2, 1080), -4)
    d = ImageDraw.Draw(img)
    _footer(img, d, (30, 22, 14), handle, tape=False)
    return img


def big_number(t, day_text, count, part, parts, faces, handle):
    """The count, huge, filling the frame."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), accent)
    d = ImageDraw.Draw(img)
    fg = INK if sum(accent) > 380 else FG
    d.text((W // 2, 60), "SPARTANBURG COUNTY", font=_font(40, True), fill=fg, anchor="mm")
    d.text((W // 2, 115), day_text.upper(), font=_fit(d, day_text.upper(), W - 120, 40), fill=fg, anchor="mm")
    num = str(count or "?")
    d.text((W // 2, 390), num, font=_fit(d, num, W - 200, 470), fill=bg, anchor="mm")
    d.rectangle([0, 630, W, 740], fill=bg)
    word = "PEOPLE BOOKED TODAY" if count else "BOOKED TODAY"
    d.text((W // 2, 685), word, font=_fit(d, word, W - 100, 80), fill=band if band != bg else FG, anchor="mm")
    _face_row(img, faces, 790, 230, n=4, border=bg)
    d = ImageDraw.Draw(img)
    pt = _part_text(part, parts)
    sw = "SWIPE" + (f" · {pt}" if pt else "")
    f = _font(64, True)
    tw = d.textlength(sw, font=f)
    x0 = (W - tw - 130) // 2
    d.text((x0, 1110), sw, font=f, fill=fg, anchor="lm")
    _arrow(d, x0 + tw + 70, 1110, fg, 0.5)
    _footer(img, d, bg, handle)
    return img


def tape_x(t, day_text, count, part, parts, faces, handle):
    """Crime-scene tape crossing the frame over a blurred face wall."""
    bg, accent = t["bg"], t["accent"]
    img = Image.new("RGB", (W, H), bg)
    if faces:
        cw, ch = 270, 338
        # Most visible rows first (top, then the one below the headline box). Once
        # 8+ people fill those, leave the half-hidden rows plain instead of repeating faces.
        rows = [0, 2, 1, 3]
        n = 16 if len(faces) >= 16 else (len(faces) if len(faces) >= 8 else 16)
        for k in range(n):
            r, c = rows[k // 4], k % 4
            img.paste(_fitface(faces[k % len(faces)], cw, ch), (c * cw, r * ch))
        dark = Image.new("RGBA", (W, H), bg + (90,))
        img.paste(dark, (0, 0), dark)
    d = ImageDraw.Draw(img)
    for ang, yc in ((-18, 420), (14, 860)):
        tape = Image.new("RGBA", (1700, 120), YELLOW + (255,))
        td = ImageDraw.Draw(tape)
        txt = "SPARTANBURG BOOKINGS  ✱  " * 6
        td.text((20, 60), txt, font=_font(54, True), fill=INK, anchor="lm")
        _paste_rotated(img, tape, (W // 2, yc), ang)
    d = ImageDraw.Draw(img)
    top_l, big = t["headline"]
    d.rectangle([90, 520, W - 90, 760], fill=bg)
    d.text((W // 2, 585), top_l, font=_fit(d, top_l, W - 240, 68), fill=FG if sum(bg) < 380 else INK, anchor="mm")
    d.text((W // 2, 690), big, font=_fit(d, big, W - 220, 116), fill=accent, anchor="mm")
    line = day_text.upper() + (f" · {count} BOOKED" if count else "")
    d.rectangle([0, 1020, W, 1200], fill=bg)
    d.text((W // 2, 1070), line, font=_fit(d, line, W - 100, 44), fill=FG, anchor="mm")
    pt = _part_text(part, parts)
    d.text((W // 2, 1145), "SWIPE" + (f" · {pt}" if pt else ""), font=_font(56, True), fill=accent, anchor="mm")
    _footer(img, d, bg, handle, tape=False)
    return img


def split(t, day_text, count, part, parts, faces, handle):
    """Colour block with stacked headline on the left, a strip of faces on the right."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    lw = 560
    d.rectangle([0, 0, lw, H - 100], fill=accent)
    fg = INK if sum(accent) > 380 else FG
    top_l, big = t["headline"]
    words = (top_l + " " + big).split()
    y = 120
    for wd in words:
        f = _fit(d, wd, lw - 80, 150)
        d.text((40, y), wd, font=f, fill=fg, anchor="lt")
        y += f.size + 18
    d.line([40, y + 10, lw - 40, y + 10], fill=fg, width=6)
    d.text((40, y + 50), day_text.upper(), font=_fit(d, day_text.upper(), lw - 80, 38), fill=fg, anchor="lt")
    if count:
        d.text((40, y + 110), f"{count} BOOKED", font=_font(52, True), fill=fg, anchor="lt")
    pt = _part_text(part, parts)
    d.text((40, H - 230), "SWIPE" + (f" · {pt}" if pt else ""), font=_fit(d, "SWIPE · 1 OF 3", lw - 80, 60), fill=fg, anchor="lt")
    fh = (H - 100) // 3
    for i in range(3):
        x0 = lw + 10
        if faces:
            img.paste(_fitface(faces[i % len(faces)], W - x0, fh - 10), (x0, i * fh + 5))
        else:
            d.rectangle([x0, i * fh + 5, W, (i + 1) * fh - 5], fill=_shade(bg, 30))
    d = ImageDraw.Draw(img)
    d.rectangle([lw, 0, lw + 10, H - 100], fill=band)
    _footer(img, d, bg, handle, tape=False)
    return img


def lineup(t, day_text, count, part, parts, faces, handle):
    """Police line-up: five faces against a height chart with number plates."""
    bg, accent = t["bg"], t["accent"]
    img = Image.new("RGB", (W, H), (34, 34, 38))
    d = ImageDraw.Draw(img)
    top_l, big = t["headline"]
    head = f"{top_l} {big}"
    d.text((W // 2, 80), head, font=_fit(d, head, W - 100, 80), fill=accent, anchor="mm")
    d.text((W // 2, 150), day_text.upper(), font=_fit(d, day_text.upper(), W - 200, 38), fill=FG, anchor="mm")
    wy0, wy1 = 200, 900
    d.rectangle([0, wy0, W, wy1], fill=(205, 208, 212))
    for k, inch in enumerate(range(48, 79, 3)):
        y = wy1 - (inch - 48) * (wy1 - wy0 - 40) / 30
        d.line([0, y, W, y], fill=(60, 62, 66), width=3 if inch % 6 == 0 else 1)
        if inch % 6 == 0:
            d.text((12, y - 4), f"{inch // 12}'{inch % 12}\"", font=_font(22, True), fill=(60, 62, 66), anchor="ls")
    n = 5
    fw, fh, gap = 176, 230, 22
    x0 = (W - (n * fw + (n - 1) * gap)) // 2
    rng = random.Random(count or 5)
    for i in range(n):
        x = x0 + i * (fw + gap)
        y = 300 + rng.randint(-40, 60)
        if faces:
            img.paste(_fitface(faces[i % len(faces)], fw, fh), (x, y))
        d.rectangle([x + 18, y + fh + 20, x + fw - 18, y + fh + 80], fill=INK)
        d.text((x + fw // 2, y + fh + 50), str(i + 1), font=_font(44, True), fill=FG, anchor="mm")
    pt = _part_text(part, parts)
    line = (f"{count} BOOKED" if count else "") + (f" · {pt}" if pt else "")
    d.text((W // 2, 975), line, font=_font(54, True), fill=FG, anchor="mm")
    d.text((W // 2, 1075), "WHO'S IN TODAY'S LINE-UP? SWIPE ➜", font=_fit(d, "WHO'S IN TODAY'S LINE-UP? SWIPE ➜", W - 100, 46), fill=accent, anchor="mm")
    _footer(img, d, (34, 34, 38), handle)
    return img


def film_strip(t, day_text, count, part, parts, faces, handle):
    """35mm film strip running down the frame."""
    bg, accent = t["bg"], t["accent"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    sx0, sx1 = 520, 960
    d.rectangle([sx0, 0, sx1, H - 100], fill=(16, 16, 16))
    for y in range(14, H - 110, 48):
        d.rounded_rectangle([sx0 + 14, y, sx0 + 40, y + 24], radius=4, fill=(230, 230, 220))
        d.rounded_rectangle([sx1 - 40, y, sx1 - 14, y + 24], radius=4, fill=(230, 230, 220))
    fh = 270
    for i in range(4):
        y = 40 + i * (fh + 30)
        if faces:
            img.paste(_fitface(faces[i % len(faces)], sx1 - sx0 - 120, fh), (sx0 + 60, y))
        d.text((sx0 + 70, y + fh + 4), f"{i + 1}A", font=_font(20, True), fill=(255, 170, 0), anchor="lt")
    fg = INK if sum(bg) > 380 else FG
    top_l, big = t["headline"]
    y = 160
    for wd in (top_l + " " + big).split():
        f = _fit(d, wd, sx0 - 100, 110)
        d.text((60, y), wd, font=f, fill=accent, anchor="lt")
        y += f.size + 14
    d.text((60, y + 30), day_text.upper(), font=_fit(d, day_text.upper(), sx0 - 100, 34), fill=fg, anchor="lt")
    if count:
        d.text((60, y + 90), f"{count} BOOKED", font=_font(48, True), fill=fg, anchor="lt")
    pt = _part_text(part, parts)
    d.text((60, 1060), "SWIPE" + (f" · {pt}" if pt else ""), font=_fit(d, "SWIPE · 1 OF 3", sx0 - 100, 52), fill=accent, anchor="lt")
    _footer(img, d, bg, handle, tape=False)
    return img


def breaking_news(t, day_text, count, part, parts, faces, handle):
    """TV news: face on screen with a BREAKING lower third and a ticker."""
    accent = t["accent"]
    img = Image.new("RGB", (W, H), (10, 14, 30))
    d = ImageDraw.Draw(img)
    if faces:
        img.paste(_fitface(faces[0], W, 760), (0, 0))
    d.rounded_rectangle([40, 40, 220, 100], radius=8, fill=RED)
    d.text((130, 70), "● LIVE", font=_font(36, True), fill=FG, anchor="mm")
    d.rectangle([0, 680, 330, 760], fill=RED)
    d.text((165, 720), "BREAKING", font=_font(46, True), fill=FG, anchor="mm")
    d.rectangle([0, 760, W, 900], fill=FG)
    head = f"{count} BOOKED IN SPARTANBURG COUNTY" if count else "NEW BOOKINGS IN SPARTANBURG COUNTY"
    d.text((40, 830), head, font=_fit(d, head, W - 80, 64), fill=INK, anchor="lm")
    d.rectangle([0, 900, W, 960], fill=(20, 40, 110))
    tick = f"{day_text.upper()}  ·  FULL LINE-UP IN THIS POST  ·  ALL PRESUMED INNOCENT  ·  "
    d.text((30, 930), tick * 2, font=_font(30, True), fill=FG, anchor="lm")
    _face_row(img, faces[1:] or faces, 990, 150, n=6, x0=40, x1=W - 40, gap=10, border=accent)
    d = ImageDraw.Draw(img)
    pt = _part_text(part, parts)
    d.text((W // 2, 1185), "SWIPE FOR THE STORY" + (f" · {pt}" if pt else ""), font=_font(40, True), fill=FG, anchor="mm")
    _footer(img, d, (10, 14, 30), handle, tape=False)
    return img


def magazine(t, day_text, count, part, parts, faces, handle):
    """Glossy magazine cover with one face and cover lines."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    if faces:
        img.paste(_fitface(faces[0], W, H - 100), (0, 0))
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    sd.rectangle([0, 0, W, 260], fill=(0, 0, 0, 120))
    sd.rectangle([0, 820, W, H], fill=(0, 0, 0, 150))
    img.paste(shade, (0, 0), shade)
    d = ImageDraw.Draw(img)
    d.text((W // 2, 120), "HUB CITY", font=_fit(d, "HUB CITY", W - 80, 200, serif), fill=accent, anchor="mm")
    d.text((W // 2, 230), day_text.upper() + " ISSUE", font=_fit(d, day_text.upper() + " ISSUE", W - 200, 34), fill=FG, anchor="mm")
    top_l, big = t["headline"]
    d.text((60, 880), top_l, font=_fit(d, top_l, W - 120, 64), fill=FG, anchor="lt")
    d.text((60, 950), big, font=_fit(d, big, W - 120, 110), fill=band if sum(band) > 200 else accent, anchor="lt")
    pt = _part_text(part, parts)
    more = f"+ {count - 1} MORE INSIDE" if count and count > 1 else "INSIDE"
    d.text((60, 1090), more + (f"  ·  {pt}" if pt else "") + "  ·  SWIPE ➜", font=_fit(d, more + "  ·  1 OF 3  ·  SWIPE ➜", W - 120, 40), fill=FG, anchor="lt")
    _footer(img, d, bg, handle, tape=False)
    return img


def trading_cards(t, day_text, count, part, parts, faces, handle):
    """Four collectible-style cards on a felt table."""
    accent, band = t["accent"], t["band"]
    img = Image.new("RGB", (W, H), (20, 70, 45))
    d = ImageDraw.Draw(img)
    rng = random.Random((count or 2) + 11)
    for _ in range(1500):
        x, y = rng.randrange(W), rng.randrange(H)
        d.point((x, y), fill=(28, 84, 55))
    spots = [(290, 330, -6), (790, 320, 5), (290, 800, 4), (790, 790, -5)]
    for i, (x, y, a) in enumerate(spots):
        card = Image.new("RGB", (400, 440), accent)
        cd = ImageDraw.Draw(card)
        cd.rectangle([14, 14, 386, 426], fill=(250, 248, 240))
        if faces:
            card.paste(_fitface(faces[i % len(faces)], 344, 320), (28, 28))
        cd.rectangle([28, 356, 372, 412], fill=accent)
        cd.text((200, 384), f"#{i + 1} OF {count or '?'}", font=_font(30, True), fill=INK if sum(accent) > 380 else FG, anchor="mm")
        _paste_rotated(img, card, (x, y), a)
    d = ImageDraw.Draw(img)
    top_l, big = t["headline"]
    d.rectangle([0, 1040, W, 1150], fill=(12, 40, 26))
    line = f"{top_l} {big} · {day_text.upper()}"
    d.text((W // 2, 1070), line, font=_fit(d, line, W - 80, 40), fill=FG, anchor="mm")
    pt = _part_text(part, parts)
    d.text((W // 2, 1122), "COLLECT 'EM ALL? SWIPE" + (f" · {pt}" if pt else ""), font=_font(36, True), fill=band if sum(band) > 200 else YELLOW, anchor="mm")
    _footer(img, d, (12, 40, 26), handle, tape=False)
    return img


def mosaic(t, day_text, count, part, parts, faces, handle):
    """Every face in this post, small, with the count over the top."""
    bg, accent = t["bg"], t["accent"]
    img = Image.new("RGB", (W, H), bg)
    n = max(1, len(faces))
    cols = 5 if n > 12 else 4
    rows = math.ceil(n / cols)
    cw = W // cols
    ch = (H - 100) // max(1, rows)
    for i, f in enumerate(faces):
        r, c = divmod(i, cols)
        img.paste(_fitface(f, cw - 4, ch - 4), (c * cw + 2, r * ch + 2))
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle([0, 470, W, 780], fill=bg + (225,))
    img.paste(shade, (0, 0), shade)
    d = ImageDraw.Draw(img)
    big = f"{count} BOOKED" if count else "TODAY'S BOOKINGS"
    d.text((W // 2, 570), big, font=_fit(d, big, W - 100, 140), fill=accent, anchor="mm")
    pt = _part_text(part, parts)
    sub = day_text.upper() + (f" · {pt}" if pt else "") + " · SWIPE ➜"
    d.text((W // 2, 700), sub, font=_fit(d, sub, W - 100, 44), fill=FG if sum(bg) < 380 else INK, anchor="mm")
    _footer(img, d, bg, handle, tape=False)
    return img



# ---------------------------------------------------------------- more layouts (Dec 21: "Don't limit to 16")

def _fg(bg):
    return INK if sum(bg) > 380 else FG


def _swipe_line(d, y, color, part, parts, size=60):
    pt = _part_text(part, parts)
    sw = "SWIPE" + (f" · {pt}" if pt else "")
    f = _font(size, True)
    tw = d.textlength(sw, font=f)
    x0 = (W - tw - 130 * size / 64) // 2
    d.text((x0, y), sw, font=f, fill=color, anchor="lm")
    _arrow(d, x0 + tw + 70 * size / 64, y, color, 0.5 * size / 64)


def headline_stack(t, day_text, count, part, parts, faces, handle):
    """Giant stacked words, left-aligned, with a column of faces on the right."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    fg = _fg(bg)
    words = [str(count or "NEW"), "BOOKED", day_text.split(" · ")[0].upper()]
    ys = [230, 470, 680]
    for w_, y, c in zip(words, ys, [accent, fg, band]):
        d.text((60, y), w_, font=_fit(d, w_, 620, 260 if w_ == words[0] else 150), fill=c, anchor="lm")
    for i, f in enumerate(faces[:4]):
        y = 60 + i * 250
        d.rectangle([724, y - 6, W - 54, y + 236], fill=accent)
        img.paste(_fitface(f, 290, 230), (730, y))
    d.text((60, 850), day_text.upper(), font=_fit(d, day_text.upper(), 620, 44), fill=fg, anchor="lm")
    _swipe_line(d, 1080, accent, part, parts)
    _footer(img, d, bg, handle)
    return img


def circles(t, day_text, count, part, parts, faces, handle):
    """Faces in circles around a big count."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    _pattern(d, t["pattern"], bg)
    cx, cy, R, r = W // 2, 560, 360, 105
    n = min(8, max(1, len(faces)))
    for i in range(n):
        a = -math.pi / 2 + 2 * math.pi * i / n
        x, y = int(cx + R * math.cos(a)), int(cy + R * math.sin(a))
        tile = _fitface(faces[i % len(faces)], 2 * r, 2 * r) if faces else Image.new("RGB", (2 * r, 2 * r), MUTED)
        m = Image.new("L", (2 * r, 2 * r), 0)
        ImageDraw.Draw(m).ellipse([0, 0, 2 * r - 1, 2 * r - 1], fill=255)
        d.ellipse([x - r - 8, y - r - 8, x + r + 8, y + r + 8], fill=accent)
        img.paste(tile, (x - r, y - r), m)
    d.ellipse([cx - 190, cy - 190, cx + 190, cy + 190], fill=band)
    ink = _fg(band)
    num = str(count or "?")
    d.text((cx, cy - 30), num, font=_fit(d, num, 300, 220), fill=ink, anchor="mm")
    d.text((cx, cy + 110), "BOOKED", font=_font(56, True), fill=ink, anchor="mm")
    d.text((W // 2, 1010), day_text.upper(), font=_fit(d, day_text.upper(), W - 120, 50), fill=_fg(bg), anchor="mm")
    _swipe_line(d, 1100, accent, part, parts, 56)
    _footer(img, d, bg, handle, tape=False)
    return img


def phone_alert(t, day_text, count, part, parts, faces, handle):
    """A phone lock screen with a news alert."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), accent)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([170, 40, W - 170, H - 170], radius=70, fill=(15, 15, 18))
    d.rounded_rectangle([190, 60, W - 190, H - 190], radius=56, fill=bg)
    d.rounded_rectangle([W // 2 - 80, 78, W // 2 + 80, 108], radius=15, fill=(15, 15, 18))
    fg = _fg(bg)
    hm = "3:00" if day_text.endswith("PM") else "8:00"
    d.text((W // 2, 230), hm, font=_font(130, True), fill=fg, anchor="mm")
    d.text((W // 2, 330), day_text.upper(), font=_fit(d, day_text, 600, 36), fill=fg, anchor="mm")
    y = 400
    d.rounded_rectangle([220, y, W - 220, y + 210], radius=30, fill=(245, 245, 245))
    d.rounded_rectangle([245, y + 25, 305, y + 85], radius=14, fill=accent)
    d.text((325, y + 55), "SPARTANBURG MUGSHOTS · now", font=_font(26, True), fill=(90, 90, 90), anchor="lm")
    msg = f"{count} new bookings in Spartanburg County" if count else "New bookings in Spartanburg County"
    d.text((245, y + 130), msg, font=_fit(d, msg, W - 500, 34), fill=INK, anchor="lm")
    d.text((245, y + 172), "Tap to see the line-up", font=_font(28), fill=(90, 90, 90), anchor="lm")
    n = min(6, len(faces))
    for i in range(n):
        r_, c_ = divmod(i, 3)
        x, yy = 250 + c_ * 200, 640 + r_ * 212
        img.paste(_fitface(faces[i], 180, 200), (x, yy))
    _swipe_line(d, H - 250, accent if accent != bg else fg, part, parts, 48)
    d.rectangle([0, H - 150, W, H], fill=bg)
    _footer(img, d, bg, handle, tape=False)
    return img


def calendar_page(t, day_text, count, part, parts, faces, handle):
    """Tear-off desk calendar page for today, with faces pinned below."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    _pattern(d, t["pattern"], bg)
    x0, x1 = 200, W - 200
    d.rectangle([x0, 70, x1, 640], fill=PAPER)
    d.rectangle([x0, 70, x1, 210], fill=accent)
    parts_ = re.sub(r" · (AM|PM|3PM)$", "", day_text).split(" · ")
    wk = parts_[0].upper()
    md = parts_[1].upper() if len(parts_) > 1 else ""
    mon, dd = (md.split(" ") + [""])[:2]
    d.text((W // 2, 140), mon or wk, font=_font(80, True), fill=_fg(accent), anchor="mm")
    d.text((W // 2, 390), dd or str(count), font=_font(300, True), fill=INK, anchor="mm")
    d.text((W // 2, 580), wk, font=_font(50, True), fill=(90, 90, 90), anchor="mm")
    for k in range(8):
        cx = x0 + 40 + k * ((x1 - x0 - 80) // 7)
        d.ellipse([cx - 12, 58, cx + 12, 82], fill=(30, 30, 30))
    line = f"{count} BOOKED" if count else "BOOKED"
    d.text((W // 2, 720), line, font=_fit(d, line, W - 120, 110), fill=accent, anchor="mm")
    _face_row(img, faces, 820, 210, n=4, border=band)
    d = ImageDraw.Draw(img)
    _swipe_line(d, 1110, _fg(bg), part, parts, 56)
    _footer(img, d, bg, handle)
    return img


def checkerboard(t, day_text, count, part, parts, faces, handle):
    """Faces and solid colour squares in a checkerboard."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    s_ = W // 4
    k = 0
    for r in range(4):
        for c in range(4):
            x, y = c * s_, r * s_
            if (r + c) % 2 == 0 and faces:
                img.paste(_fitface(faces[k % len(faces)], s_, s_), (x, y))
                k += 1
            else:
                d.rectangle([x, y, x + s_, y + s_], fill=accent if (r * 4 + c) % 3 else band)
    d.rectangle([0, 360, W, 720], fill=bg)
    num = f"{count} BOOKED" if count else "BOOKED"
    d.text((W // 2, 480), num, font=_fit(d, num, W - 80, 150), fill=accent, anchor="mm")
    d.text((W // 2, 620), day_text.upper(), font=_fit(d, day_text.upper(), W - 100, 54), fill=_fg(bg), anchor="mm")
    d.rectangle([0, 1080, W, H], fill=bg)
    _swipe_line(d, 1130, accent, part, parts, 52)
    _footer(img, d, bg, handle, tape=False)
    return img


def ticket(t, day_text, count, part, parts, faces, handle):
    """A big perforated ticket stub: 'NOW SHOWING' today's line-up."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    _pattern(d, t["pattern"], bg)
    x0, y0, x1, y1 = 70, 110, W - 70, 1060
    d.rounded_rectangle([x0, y0, x1, y1], radius=40, fill=accent)
    for y in range(y0 + 30, y1 - 20, 46):
        d.ellipse([x0 - 16, y, x0 + 16, y + 26], fill=bg)
        d.ellipse([x1 - 16, y, x1 + 16, y + 26], fill=bg)
    ink = _fg(accent)
    d.text((W // 2, 200), "NOW SHOWING", font=_font(60, True), fill=ink, anchor="mm")
    d.text((W // 2, 300), "SPARTANBURG COUNTY", font=_fit(d, "SPARTANBURG COUNTY", W - 240, 70), fill=ink, anchor="mm")
    _face_row(img, faces, 380, 300, n=3, x0=130, x1=W - 130, border=bg)
    d = ImageDraw.Draw(img)
    for x in range(110, W - 110, 34):
        d.line([x, 740, x + 16, 740], fill=ink, width=4)
    num = f"{count} BOOKED" if count else "BOOKED"
    d.text((W // 2, 840), num, font=_fit(d, num, W - 240, 110), fill=ink, anchor="mm")
    d.text((W // 2, 960), day_text.upper(), font=_fit(d, day_text.upper(), W - 240, 46), fill=ink, anchor="mm")
    _swipe_line(d, 1110, _fg(bg), part, parts, 52)
    _footer(img, d, bg, handle, tape=False)
    return img


def diagonal(t, day_text, count, part, parts, faces, handle):
    """A tilted band of faces across the frame."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    _pattern(d, t["pattern"], bg)
    strip = Image.new("RGB", (1700, 330), accent)
    for i in range(6):
        if faces:
            strip.paste(_fitface(faces[i % len(faces)], 260, 290), (20 + i * 280, 20))
    _paste_rotated(img, strip, (W // 2, 560), 12)
    d = ImageDraw.Draw(img)
    fg = _fg(bg)
    num = str(count or "")
    d.text((70, 170), num, font=_font(200, True), fill=accent, anchor="lm")
    d.text((70 + d.textlength(num, font=_font(200, True)) + 30, 170), "BOOKED", font=_font(90, True), fill=fg, anchor="lm")
    d.text((W - 70, 900), day_text.upper(), font=_fit(d, day_text.upper(), W - 140, 52), fill=fg, anchor="rm")
    d.rectangle([W - 470, 950, W - 70, 1010], fill=band)
    d.text((W - 270, 980), "FULL LIST INSIDE", font=_font(36, True), fill=_fg(band), anchor="mm")
    _swipe_line(d, 1110, accent, part, parts, 56)
    _footer(img, d, bg, handle)
    return img


def postcard(t, day_text, count, part, parts, faces, handle):
    """'Greetings from Spartanburg' postcard with a stamp of the count."""
    bg, accent, band = t["bg"], t["accent"], t["band"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([60, 120, W - 60, 1000], fill=PAPER)
    d.rectangle([80, 140, W - 80, 980], outline=accent, width=6)
    d.text((W // 2, 220), "GREETINGS FROM", font=serif(56), fill=INK, anchor="mm")
    d.text((W // 2, 320), "SPARTANBURG", font=_fit(d, "SPARTANBURG", W - 220, 130, serif), fill=accent, anchor="mm")
    n = min(4, len(faces))
    for i in range(n):
        x = 130 + i * 210
        img.paste(_fitface(faces[i], 190, 240), (x, 420))
    d.rectangle([W - 330, 700, W - 120, 930], fill=band)
    d.rectangle([W - 315, 715, W - 135, 915], outline=_fg(band), width=3)
    d.text((W - 225, 790), str(count or ""), font=_font(110, True), fill=_fg(band), anchor="mm")
    d.text((W - 225, 875), "BOOKED", font=_font(32, True), fill=_fg(band), anchor="mm")
    d.text((130, 740), day_text.upper(), font=_fit(d, day_text.upper(), 560, 40), fill=INK, anchor="lm")
    for y in (800, 860, 920):
        d.line([130, y, W - 380, y], fill=(150, 150, 150), width=2)
    d.text((130, 830), "Wish you weren't here.", font=_font(34), fill=(80, 80, 80), anchor="lm")
    _swipe_line(d, 1090, _fg(bg), part, parts, 56)
    _footer(img, d, bg, handle)
    return img

LAYOUTS = {
    "poster": poster,
    "face_grid": face_grid,
    "spotlight": spotlight,
    "newspaper": newspaper,
    "booking_slip": booking_slip,
    "scoreboard": scoreboard,
    "polaroids": polaroids,
    "big_number": big_number,
    "tape_x": tape_x,
    "split": split,
    "lineup": lineup,
    "film_strip": film_strip,
    "breaking_news": breaking_news,
    "magazine": magazine,
    "trading_cards": trading_cards,
    "mosaic": mosaic,
    "headline_stack": headline_stack,
    "circles": circles,
    "phone_alert": phone_alert,
    "calendar_page": calendar_page,
    "checkerboard": checkerboard,
    "ticket": ticket,
    "diagonal": diagonal,
    "postcard": postcard,
}
LAYOUT_ORDER = list(LAYOUTS)  # order of the daily rotation

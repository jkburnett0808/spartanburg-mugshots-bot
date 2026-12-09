"""Render a 1080x1350 (4:5) JPEG card for one booking.

The sheriff's photos are only 200x250, so they are upscaled and framed with
the name, booking date and charges.
"""
from __future__ import annotations

import io
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
BG = (18, 18, 20)
FG = (245, 245, 245)
MUTED = (170, 170, 175)
ACCENT = (200, 30, 40)

_FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans{b}.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-{B}.ttf",
    "/Library/Fonts/Arial{sp}{B}.ttf",
    "C:/Windows/Fonts/arial{bd}.ttf",
]


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for p in _FONT_PATHS:
        path = p.format(
            b="-Bold" if bold else "",
            B="Bold" if bold else "Regular",
            sp=" " if bold else "",
            bd="bd" if bold else "",
        )
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def unique_offenses(booking) -> list[str]:
    seen, out = set(), []
    for c in booking.charges:
        o = c.offense.strip()
        if o and o not in seen:
            seen.add(o)
            out.append(o)
    return out


def render_card(booking, photo_bytes: bytes | None, header: str = "SPARTANBURG COUNTY BOOKING",
                handle: str = "@spartanburg_mugshots") -> bytes:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # header bar
    d.rectangle([0, 0, W, 90], fill=ACCENT)
    f = _font(40, True)
    d.text((W // 2, 45), header, font=f, fill=FG, anchor="mm")

    # photo (4:5) centred
    pw, ph = 560, 700
    px, py = (W - pw) // 2, 120
    if photo_bytes:
        photo = Image.open(io.BytesIO(photo_bytes)).convert("RGB")
        photo = photo.resize((pw, ph), Image.LANCZOS)
        img.paste(photo, (px, py))
    else:
        d.rectangle([px, py, px + pw, py + ph], fill=(50, 50, 55))
        d.text((W // 2, py + ph // 2), "NO PHOTO", font=_font(40, True), fill=MUTED, anchor="mm")
    d.rectangle([px - 4, py - 4, px + pw + 4, py + ph + 4], outline=FG, width=4)

    y = py + ph + 30
    name = booking.name.upper()
    size = 64
    while size > 36 and d.textlength(name, font=_font(size, True)) > W - 80:
        size -= 4
    d.text((W // 2, y), name, font=_font(size, True), fill=FG, anchor="ma")
    y += size + 18

    sub = " · ".join(x for x in [f"Booked {booking.arrested}" if booking.arrested else "", booking.agency] if x)
    if sub:
        d.text((W // 2, y), sub, font=_font(30), fill=MUTED, anchor="ma")
        y += 50

    offenses = unique_offenses(booking)
    fo = _font(30)
    lines: list[str] = []
    for o in offenses:
        lines += textwrap.wrap("• " + o, width=52) or []
    max_lines = max(1, (H - 120 - y) // 40)
    if len(lines) > max_lines:
        lines = lines[: max_lines - 1] + [f"+ more charges"]
    for line in lines:
        d.text((70, y), line, font=fo, fill=FG)
        y += 40

    if handle:
        d.text((W // 2, H - 70), handle, font=_font(32, True), fill=FG, anchor="mb")
    d.text((W // 2, H - 30), "Arrested, not convicted. All persons are presumed innocent.",
           font=_font(24), fill=MUTED, anchor="mb")

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()

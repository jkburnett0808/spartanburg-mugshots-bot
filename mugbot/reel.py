"""Daily Reel: a ~15 second 9:16 video flipping through the day's booking cards.

Built from the same cards as the carousels, with an intro in the day's cover
theme and an outro with the disclaimer. Audio is a synthesized beat (no
licensed music), one hit per card cut.
"""
from __future__ import annotations

import io
import subprocess
import tempfile
import wave
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .render import FG, MUTED, YELLOW, _caution_tape, _fit_font, _font, _pattern, cover_theme

RW, RH = 1080, 1920
FPS = 30
OUTRO = 1.8
HOOK = 1.3  # the first card stays up a bit longer under the "N booked" hook banner
TARGET_CARDS = 13.0  # seconds on cards in total (~15 s Reel; slowed down per Joey, Dec 18)
MIN_CARD, MAX_CARD = 0.55, 1.1


def _canvas(t: dict) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (RW, RH), t["bg"])
    d = ImageDraw.Draw(img)
    # reuse the cover pattern on the taller canvas
    _pattern(d, t["pattern"], t["bg"])
    big = Image.new("RGB", (RW, RH), t["bg"])
    big.paste(img.crop((0, 0, RW, 1350)), (0, 0))
    big.paste(img.crop((0, 0, RW, RH - 1350)), (0, 1350))
    return big, ImageDraw.Draw(big)


def _fg(t):
    return (20, 20, 20) if sum(t["bg"]) > 380 else FG


def intro_frame(t: dict, day_text: str, count: int) -> Image.Image:
    img, d = _canvas(t)
    _caution_tape(d, 120, 80, "SPARTANBURG COUNTY")
    top, big = t["headline"]
    d.text((RW // 2, 560), top, font=_fit_font(d, top, RW - 160, 96), fill=_fg(t), anchor="mm")
    d.text((RW // 2, 720), big, font=_fit_font(d, big, RW - 80, 170), fill=t["accent"], anchor="mm")
    band = t["band"]
    d.rectangle([120, 850, RW - 120, 940], fill=band)
    d.text((RW // 2, 895), day_text.upper(), font=_font(52, True),
           fill=(20, 20, 20) if sum(band) > 380 else FG, anchor="mm")
    d.text((RW // 2, 1120), str(count), font=_font(260, True), fill=_fg(t), anchor="mm")
    d.text((RW // 2, 1300), "BOOKED TODAY", font=_font(70, True), fill=t["accent"], anchor="mm")
    _caution_tape(d, RH - 260, 70)
    d.text((RW // 2, RH - 140), "@spartanburg_mugshots", font=_font(44, True), fill=_fg(t), anchor="mm")
    return img


BLACK = (14, 14, 16)  # matches the booking cards' own background, so the card fills the screen

# Comment prompt shown under every card (Joey, Dec 18: Meta's "question overlay" tip).
# General only: never about a person pictured, their charge, race or looks.
REEL_QUESTIONS = [
    ("IS SPARTANBURG GETTING", "SAFER OR WORSE? COMMENT"),
    ("SHOULD MUGSHOTS BE", "PUBLIC? COMMENT BELOW"),
    ("CASH BAIL: KEEP IT", "OR SCRAP IT? COMMENT"),
    ("TOUGHER SENTENCES OR", "MORE REHAB? COMMENT"),
    ("WHAT WOULD MAKE THE UPSTATE", "SAFER? COMMENT BELOW"),
    ("SHOULD FIRST OFFENSES GET", "A SECOND CHANCE? COMMENT"),
    # share prompts for local Facebook groups (Joey, Dec 20: keep the Facebook tips in mind)
    ("SEND THIS TO YOUR", "SPARTANBURG GROUP CHAT"),
    ("SHARE THIS IN YOUR", "LOCAL FACEBOOK GROUP"),
]


def reel_colors(t: dict) -> tuple[tuple, tuple, tuple]:
    """Background, accent and text colors for a Reel, taken from that day's cover theme
    so the Reels change look every post (Joey, Dec 20: "the posts are too similar")."""
    accent = YELLOW if t.get("name") == "classic" else t["accent"]
    return t["bg"], accent, _fg(t)


def reel_question(day: datetime) -> tuple[str, str]:
    k = day.toordinal() * 2 + (1 if day.hour >= 12 else 0)
    return REEL_QUESTIONS[k % len(REEL_QUESTIONS)]


def card_frame(t: dict, card: Image.Image, i: int, n: int, day_text: str, hook: bool = False,
               question: tuple[str, str] | None = None) -> Image.Image:
    """Full-screen 9:16 frame in the day's cover colors: the card edge to edge, a comment
    or share prompt below."""
    bg, accent, text = reel_colors(t)
    img = Image.new("RGB", (RW, RH), bg)
    d = ImageDraw.Draw(img)
    if hook:  # first frame: a face plus the hook, no text-only intro
        line = f"{n} BOOKED IN SPARTANBURG"
        d.text((RW // 2, 140), line, font=_fit_font(d, line, RW - 60, 96), fill=accent, anchor="mm")
        d.text((RW // 2, 240), day_text.upper(), font=_font(56, True), fill=text, anchor="mm")
    else:
        d.text((RW // 2, 130), day_text.upper(), font=_font(60, True), fill=text, anchor="mm")
        d.text((RW // 2, 230), f"{i} / {n}", font=_font(72, True), fill=accent, anchor="mm")
    d.rectangle([0, 282, RW, 290], fill=accent)
    d.rectangle([0, 1640, RW, 1648], fill=accent)
    img.paste(card.resize((RW, 1350)), (0, 290))
    if question:
        y = 1758
        ink = (20, 20, 20) if sum(accent) > 380 else FG
        d.rounded_rectangle([50, y - 84, RW - 50, y + 84], radius=40, fill=accent)
        d.text((RW // 2, y - 30), question[0], font=_fit_font(d, question[0], RW - 160, 52), fill=ink, anchor="mm")
        d.text((RW // 2, y + 32), question[1], font=_fit_font(d, question[1], RW - 160, 52), fill=ink, anchor="mm")
    else:
        d.text((RW // 2, 1740), "FULL LIST IN TODAY'S POSTS", font=_font(52, True), fill=text, anchor="mm")
    d.text((RW // 2, 1880), "ARRESTED, NOT CONVICTED · PRESUMED INNOCENT", font=_font(28), fill=MUTED, anchor="mm")
    return img


def outro_frame(t: dict) -> Image.Image:
    """End screen built for sharing into local Facebook groups (Joey, Dec 20)."""
    bg, accent, text = reel_colors(t)
    img = Image.new("RGB", (RW, RH), bg)
    d = ImageDraw.Draw(img)
    _caution_tape(d, 120, 80, "SPARTANBURG COUNTY")
    rows = [(520, "KNOW SOMEONE", 96, text), (640, "WHO FOLLOWS LOCAL NEWS?", 72, accent),
            (840, "SHARE THIS TO YOUR", 64, text), (930, "SPARTANBURG GROUP", 84, accent),
            (1090, "FOLLOW · 8 AM & 3 PM DAILY", 60, text)]
    for y, s, size, c in rows:
        d.text((RW // 2, y), s, font=_fit_font(d, s, RW - 120, size), fill=c, anchor="mm")
    d.rectangle([180, 1190, RW - 180, 1290], fill=accent)
    d.text((RW // 2, 1240), "MERCH: LINK IN BIO", font=_font(54, True),
           fill=(20, 20, 20) if sum(accent) > 380 else FG, anchor="mm")
    d.text((RW // 2, 1420), "Arrested, not convicted.", font=_font(44, True), fill=text, anchor="mm")
    d.text((RW // 2, 1480), "All persons are presumed innocent", font=_font(38), fill=MUTED, anchor="mm")
    d.text((RW // 2, 1530), "until proven guilty.", font=_font(38), fill=MUTED, anchor="mm")
    d.text((RW // 2, 1620), "Source: Spartanburg County Sheriff's Office", font=_font(30), fill=MUTED, anchor="mm")
    _caution_tape(d, RH - 260, 70)
    d.text((RW // 2, RH - 140), "@spartanburg_mugshots", font=_font(44, True), fill=text, anchor="mm")
    return img


def _beat(cuts: list[float], total: float, sr: int = 44100) -> bytes:
    """Synthesized kick on each cut plus a low pulse; returns WAV bytes."""
    n = int(total * sr)
    out = np.zeros(n, dtype=np.float32)
    tt = np.arange(int(0.25 * sr)) / sr
    kick = np.sin(2 * np.pi * (50 + 120 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
    tick = np.random.default_rng(1).standard_normal(int(0.03 * sr)) * np.exp(-np.arange(int(0.03 * sr)) / (0.004 * sr))
    for k, c in enumerate(cuts):
        s = int(c * sr)
        seg = kick if k % 2 == 0 or k < 2 else tick * 0.4
        e = min(n, s + len(seg))
        out[s:e] += seg[: e - s]
    out *= 0.6 / max(1e-6, np.abs(out).max())
    fade = int(0.5 * sr)
    out[-fade:] *= np.linspace(1, 0, fade)
    pcm = (out * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def _wav(out: np.ndarray, sr: int = 44100, normalize: bool = True) -> bytes:
    out = out.astype(np.float32)
    peak = np.abs(out).max()
    if normalize and peak > 0:
        out *= 0.5 / peak
    fi, fo = int(0.3 * sr), int(1.2 * sr)
    out[:fi] *= np.linspace(0, 1, fi)
    out[-fo:] *= np.linspace(1, 0, fo)
    pcm = (np.clip(out, -1, 1) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def _lowpass(x: np.ndarray, a: float) -> np.ndarray:
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):  # one-pole; fine for ~20 s of audio
        acc += a * (x[i] - acc)
        y[i] = acc
    return y


def _echo(x: np.ndarray, sr: int, delay=0.28, fb=0.35, taps=4) -> np.ndarray:
    out = x.copy()
    d = int(delay * sr)
    for k in range(1, taps + 1):
        out[d * k:] += x[: len(x) - d * k] * (fb ** k)
    return out


def _keys(freq: float, dur: float, sr: int) -> np.ndarray:
    """Soft electric-piano note."""
    t = np.arange(int(dur * sr)) / sr
    env = np.exp(-t * 2.2) * (1 - np.exp(-t * 200))
    trem = 1 + 0.06 * np.sin(2 * np.pi * 5 * t)
    return (np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(2 * np.pi * 2 * freq * t)
            + 0.08 * np.sin(2 * np.pi * 3 * freq * t)) * env * trem


def _hz(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _lofi(total: float, sr: int = 44100) -> bytes:
    """Mellow lo-fi: jazzy chords, soft kick/snare, quiet hats, vinyl crackle. ~78 BPM."""
    n = int(total * sr)
    out = np.zeros(n + sr * 3, dtype=np.float32)
    beat = 60 / 78
    chords = [[57, 60, 64, 67], [53, 57, 60, 64], [48, 52, 55, 59], [55, 59, 62, 65]]  # Am7 Fmaj7 Cmaj7 G7
    rng = np.random.default_rng(7)
    k, t0 = 0, 0.0
    while t0 < total:
        for m in chords[k % 4]:
            note = _keys(_hz(m), beat * 4, sr) * 0.22
            s = int((t0 + rng.uniform(0, 0.02)) * sr)
            out[s:s + len(note)] += note
        bass = _keys(_hz(chords[k % 4][0] - 12), beat * 4, sr) * 0.35
        out[int(t0 * sr):int(t0 * sr) + len(bass)] += bass
        t0 += beat * 4
        k += 1
    tt = np.arange(int(0.3 * sr)) / sr
    kick = np.sin(2 * np.pi * (45 + 60 * np.exp(-tt * 25)) * tt) * np.exp(-tt * 9) * 0.5
    nz = rng.standard_normal(int(0.2 * sr))
    snare = _lowpass(nz, 0.25) * np.exp(-np.arange(len(nz)) / (0.05 * sr)) * 0.25
    hat = rng.standard_normal(int(0.04 * sr)) * np.exp(-np.arange(int(0.04 * sr)) / (0.006 * sr)) * 0.05
    b = 0
    while b * beat < total:
        s = int(b * beat * sr)
        if b % 4 in (0, 2) or (b % 8 == 7):
            out[s:s + len(kick)] += kick
        if b % 2 == 1:
            out[s:s + len(snare)] += snare
        for h in (0, 0.5):
            hs = int((b + h) * beat * sr)
            out[hs:hs + len(hat)] += hat
        b += 1
    crackle = (rng.random(len(out)) > 0.9993) * rng.standard_normal(len(out)) * 0.08
    out += _lowpass(rng.standard_normal(len(out)), 0.02) * 0.01 + crackle
    return _wav(_echo(out, sr, 0.33, 0.25, 2)[:n], sr)


def _suspense(total: float, sr: int = 44100) -> bytes:
    """True-crime suspense: low drone, slow heartbeat, sparse piano pings with echo."""
    n = int(total * sr)
    t = np.arange(n) / sr
    swell = 0.6 + 0.4 * np.sin(2 * np.pi * t / 8 - np.pi / 2)
    drone = (np.sin(2 * np.pi * 55 * t) + 0.5 * np.sin(2 * np.pi * 82.4 * t)
             + 0.25 * np.sin(2 * np.pi * 110.3 * t)) * swell * 0.25
    out = drone.astype(np.float32)
    tt = np.arange(int(0.18 * sr)) / sr
    thump = np.sin(2 * np.pi * (40 + 30 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 18)
    b = 0.4
    while b < total:
        for off, g in ((0, 0.7), (0.28, 0.45)):
            s = int((b + off) * sr)
            e = min(n, s + len(thump))
            out[s:e] += thump[: e - s] * g
        b += 1.25
    pings = [81, 76, 77, 74, 81, 72, 76, 69]
    for k, start in enumerate(np.arange(1.0, total, 2.5)):
        note = _keys(_hz(pings[k % len(pings)]), 2.2, sr) * 0.18
        s = int(start * sr)
        e = min(n, s + len(note))
        out[s:e] += note[: e - s]
    return _wav(_echo(out, sr, 0.42, 0.4, 4), sr)


def _silent(total: float, sr: int = 44100) -> bytes:
    """Near-silent track (Instagram wants an audio stream). Add trending audio in the app instead."""
    n = int(total * sr)
    return _wav(np.zeros(n, dtype=np.float32), sr, normalize=False)


AUDIO_STYLES = {"beat": None, "lofi": _lofi, "suspense": _suspense, "silent": _silent}


def _ffmpeg() -> str:
    import shutil
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg  # bundled static ffmpeg binary
    return imageio_ffmpeg.get_ffmpeg_exe()


# Four Reel formats with different intros, layouts, motion and pacing. They rotate by post,
# so two Reels in a row never look alike (Joey, Dec 20: "The reels are exactly the same").
# "duo" (two people per screen) is still in the code but out of the rotation: Joey, Dec 20:
# "Don't do the duo format again".
# "slide" and "duo" stay in the code but out of rotation (Joey: "Don't do the duo format
# again", Dec 20; "I dont like the sliding style", Dec 23).
REEL_FORMATS = ["slideshow", "lineup"]


# One-day copies of a past Reel (Joey, Dec 29, about the Dec 21 3 PM Reel, the best so far:
# "Copy the format and tags for tomorrow"). Dec 21 PM was a slideshow opening on the mosaic
# face-grid cover ("N FACES · KEEP WATCHING") with these hashtags.
DAY_OVERRIDES = {
    "2026-12-30": {"fmt": "slideshow", "layout": "mosaic",
                   "reel_tags": "#SpartanburgSC #HubCity #Inman #UpstateSC #mugshot",
                   "reel_style": "county-wide"},  # caption style of that Reel; used when drafting
}


def day_override(day: datetime | None) -> dict:
    return DAY_OVERRIDES.get(day.date().isoformat(), {}) if day else {}


def reel_format(day: datetime) -> str:
    if day_override(day).get("fmt"):
        return day_override(day)["fmt"]
    k = day.toordinal() + 1  # +1: Dec 23 follows Dec 22 lineup. Same format for the day's AM and PM Reels
    return REEL_FORMATS[k % len(REEL_FORMATS)]


def _ease(f: float) -> float:
    return 1 - (1 - f) ** 3


def _zoom(card: Image.Image, z: float) -> Image.Image:
    w, h = card.size
    cw, ch = w / z, h / z
    x, y = (w - cw) / 2, (h - ch) * 0.35
    return card.resize((RW, 1350), box=(x, y, x + cw, y + ch))


def _count_intro(t: dict, n: int, day_text: str) -> Image.Image:
    bg, accent, text = reel_colors(t)
    img = Image.new("RGB", (RW, RH), bg)
    d = ImageDraw.Draw(img)
    _caution_tape(d, 260, 80, "SPARTANBURG COUNTY")
    d.text((RW // 2, 800), str(n), font=_font(420, True), fill=accent, anchor="mm")
    d.text((RW // 2, 1100), "BOOKED IN SPARTANBURG", font=_fit_font(d, "BOOKED IN SPARTANBURG", RW - 100, 92), fill=text, anchor="mm")
    d.text((RW // 2, 1210), day_text.upper(), font=_font(60, True), fill=accent, anchor="mm")
    d.text((RW // 2, 1400), "WATCH TO THE END ↓", font=_font(56, True), fill=text, anchor="mm")
    _caution_tape(d, RH - 300, 70)
    return img


def _lineup_intro(t: dict, cover: Image.Image, n: int, day_text: str, q) -> Image.Image:
    bg, accent, text = reel_colors(t)
    img = Image.new("RGB", (RW, RH), bg)
    d = ImageDraw.Draw(img)
    line = f"{n} BOOKED IN SPARTANBURG"
    d.text((RW // 2, 130), line, font=_fit_font(d, line, RW - 60, 96), fill=accent, anchor="mm")
    d.text((RW // 2, 230), day_text.upper(), font=_font(56, True), fill=text, anchor="mm")
    img.paste(cover.resize((RW, 1350)), (0, 290))
    d.text((RW // 2, 1758), f"{n} FACES · KEEP WATCHING", font=_font(64, True), fill=accent, anchor="mm")
    return img


def _duo_frame(t: dict, a: Image.Image, b: Image.Image | None, i: int, n: int, day_text: str) -> Image.Image:
    bg, accent, text = reel_colors(t)
    img = Image.new("RGB", (RW, RH), bg)
    d = ImageDraw.Draw(img)
    label = f"{i}-{i + 1} / {n}" if b else f"{i} / {n}"
    d.text((RW // 2, 60), f"{day_text.upper()}  ·  {label}", font=_font(48, True), fill=accent, anchor="mm")
    w, h = 676, 845
    x = (RW - w) // 2
    d.rectangle([x - 6, 104, x + w + 6, 104 + h + 12], fill=accent)
    img.paste(a.resize((w, h)), (x, 110))
    if b:
        d.rectangle([x - 6, 960, x + w + 6, 960 + h + 12], fill=accent)
        img.paste(b.resize((w, h)), (x, 966))
    d.text((RW // 2, 1880), "ARRESTED, NOT CONVICTED · PRESUMED INNOCENT", font=_font(28), fill=MUTED, anchor="mm")
    return img


def _segments(fmt: str, t: dict, cards: list, card_paths: list, day: datetime, day_text: str, q) -> list:
    """A list of (duration, frame) where frame is an Image or a function of progress 0..1."""
    n = len(cards)
    segs = []
    # Every Reel opens on the same cover as that post's carousel, so the two match
    # (Joey, Dec 21: "Why didn't the reel format match the post format").
    from .render import render_cover
    label = day.strftime("%A · %b %-d") + (" · PM" if day.hour >= 12 else " · AM")
    cover = Image.open(io.BytesIO(render_cover(label, n, "@spartanburg_mugshots", 1, 1, day=day,
                                               cards=card_paths, reel=True))).convert("RGB")
    segs.append((1.6, _lineup_intro(t, cover, n, day_text, q)))
    if fmt == "lineup":  # then each card with a slow push-in
        per = max(0.7, min(1.2, 12.0 / max(1, n)))
        for i, c in enumerate(cards, 1):
            segs.append((per, lambda f, c=c, i=i: card_frame(t, _zoom(c, 1 + 0.10 * f), i, n, day_text, question=q)))
    elif fmt == "slide":  # each card slides in from the right; numbered as a countdown
        per = max(0.6, min(1.1, 12.5 / max(1, n)))
        prev = None
        for i, c in enumerate(cards, 1):
            fr = card_frame(t, c, n - i + 1, n, day_text, question=q)
            if prev is not None:
                def slide(f, a=prev, b=fr):
                    x = int(RW * (1 - _ease(f)))
                    out = a.copy()
                    out.paste(b.crop((0, 0, RW - x, RH)), (x, 0))
                    return out
                segs.append((0.25, slide))
            segs.append((per, fr))
            prev = fr
    elif fmt == "duo":  # big count intro, then two people per screen
        segs.append((1.2, _count_intro(t, n, day_text)))
        pairs = [(cards[k], cards[k + 1] if k + 1 < n else None) for k in range(0, n, 2)]
        per = max(1.0, min(1.8, 12.0 / max(1, len(pairs))))
        for k, (a, b) in enumerate(pairs):
            segs.append((per, _duo_frame(t, a, b, 2 * k + 1, n, day_text)))
    else:  # slideshow: hook on the first card, quick flips
        per = max(MIN_CARD, min(MAX_CARD, TARGET_CARDS / max(1, n)))
        for i, c in enumerate(cards, 1):
            segs.append((per, card_frame(t, c, i, n, day_text, question=q)))
    segs.append((OUTRO, outro_frame(t)))
    return segs


# TikTok cut (Joey, Dec 20): a big hook line over the top for the first 2 seconds, and
# 10-20 seconds long. General hooks only: never about a person pictured or their charge.
TIKTOK_HOOK_SECONDS = 2.0
TIKTOK_MAX_SECONDS = 20.0
TIKTOK_HOOKS = [
    ("{n} BOOKED IN SPARTANBURG", "TODAY · WATCH TO THE END"),
    ("WHO GOT BOOKED IN", "SPARTANBURG TODAY?"),
    ("SPARTANBURG COUNTY'S", "NEWEST BOOKINGS"),
    ("{n} NEW FACES AT THE", "SPARTANBURG COUNTY JAIL"),
    ("TODAY IN SPARTANBURG:", "{n} BOOKINGS"),
]


def tiktok_hook(day: datetime, n: int) -> tuple[str, str]:
    k = day.toordinal() * 2 + (1 if day.hour >= 12 else 0)
    a, b = TIKTOK_HOOKS[k % len(TIKTOK_HOOKS)]
    return a.format(n=n), b.format(n=n)


def _hook_overlay(frame: Image.Image, t: dict, hook: tuple[str, str]) -> Image.Image:
    """Cover the top header band with the hook in big type."""
    _, accent, _ = reel_colors(t)
    img = frame.copy()
    d = ImageDraw.Draw(img)
    ink = (20, 20, 20) if sum(accent) > 380 else FG
    d.rectangle([0, 0, RW, 290], fill=accent)
    d.text((RW // 2, 95), hook[0], font=_fit_font(d, hook[0], RW - 70, 96), fill=ink, anchor="mm")
    d.text((RW // 2, 210), hook[1], font=_fit_font(d, hook[1], RW - 70, 88), fill=ink, anchor="mm")
    return img


def _tiktok_segments(segs: list, t: dict, hook: tuple[str, str]) -> list:
    """Squeeze the cards so the whole video fits in TIKTOK_MAX_SECONDS, then put the hook
    over everything that plays in the first TIKTOK_HOOK_SECONDS."""
    total = sum(d for d, _ in segs)
    if total > TIKTOK_MAX_SECONDS:
        outro = segs[-1][0]
        k = (TIKTOK_MAX_SECONDS - outro) / (total - outro)
        segs = [(d * k, f) for d, f in segs[:-1]] + [segs[-1]]
    out, start = [], 0.0
    for dur, fr in segs:
        if start < TIKTOK_HOOK_SECONDS:
            if callable(fr):
                fr = (lambda f, g=fr: _hook_overlay(g(f), t, hook))
            else:
                fr = _hook_overlay(fr, t, hook)
        out.append((dur, fr))
        start += dur
    return out


def render_reel(card_paths: list[Path], out: Path, day: datetime | None = None,
                day_text: str | None = None, audio: str | None = None, fmt: str | None = None,
                tiktok: bool = False) -> Path:
    import os
    audio = audio or os.environ.get("REEL_AUDIO") or "beat"
    day = day or datetime.now()
    day_text = day_text or day.strftime("%A · %b %-d") + (" · PM" if day.hour >= 12 else " · AM")
    t = cover_theme(day)
    q = reel_question(day)
    fmt = fmt or reel_format(day)
    cards = [Image.open(p).convert("RGB") for p in card_paths]
    segs = _segments(fmt, t, cards, list(card_paths), day, day_text, q)
    if tiktok:
        segs = _tiktok_segments(segs, t, tiktok_hook(day, len(cards)))
    total, cuts = 0.0, []
    for dur, _ in segs:
        cuts.append(total)
        total += dur
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        fn = AUDIO_STYLES.get(audio)
        (tmp / "beat.wav").write_bytes(fn(total) if fn else _beat(cuts, total))
        proc = subprocess.Popen([
            _ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{RW}x{RH}", "-r", str(FPS), "-i", "-", "-i", str(tmp / "beat.wav"),
            "-vf", "format=yuv420p", "-c:v", "libx264", "-profile:v", "high", "-preset", "medium",
            "-crf", "20", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart",
            "-t", f"{total:.2f}", str(out),
        ], stdin=subprocess.PIPE)
        done = 0  # frames written; keeps cumulative timing exact
        for (dur, frame), start in zip(segs, cuts):
            end = round((start + dur) * FPS)
            count = end - done
            if callable(frame):
                for k in range(count):
                    proc.stdin.write(frame(k / max(1, count - 1)).tobytes())
            else:
                raw = frame.tobytes()
                for _ in range(count):
                    proc.stdin.write(raw)
            done = end
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed to encode the Reel")
    return out

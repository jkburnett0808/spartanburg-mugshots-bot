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


def render_reel(card_paths: list[Path], out: Path, day: datetime | None = None,
                day_text: str | None = None, audio: str | None = None) -> Path:
    import os
    audio = audio or os.environ.get("REEL_AUDIO") or "beat"
    day = day or datetime.now()
    day_text = day_text or day.strftime("%A · %b %-d")
    t = cover_theme(day)
    q = reel_question(day)
    n = len(card_paths)
    per = max(MIN_CARD, min(MAX_CARD, TARGET_CARDS / max(1, n)))
    slides = []
    for i, p in enumerate(card_paths, 1):
        slides.append((card_frame(t, Image.open(p).convert("RGB"), i, n, day_text, hook=i == 1, question=q),
                       HOOK if i == 1 else per))
    slides.append((outro_frame(t), OUTRO))
    total, cuts = 0.0, []
    for _, dur in slides:
        cuts.append(total)
        total += dur
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        lines = []
        for k, (img, dur) in enumerate(slides):
            f = tmp / f"s{k:03d}.png"
            img.save(f)
            lines += [f"file '{f}'", f"duration {dur:.3f}"]
        lines.append(f"file '{tmp / f's{len(slides) - 1:03d}.png'}'")
        (tmp / "list.txt").write_text("\n".join(lines))
        fn = AUDIO_STYLES.get(audio)
        (tmp / "beat.wav").write_bytes(fn(total) if fn else _beat(cuts, total))
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            _ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"),
            "-i", str(tmp / "beat.wav"), "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264",
            "-profile:v", "high", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "128k",
            "-ar", "44100", "-movflags", "+faststart", "-t", f"{total:.2f}", str(out),
        ], check=True)
    return out

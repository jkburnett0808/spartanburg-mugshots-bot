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
INTRO, OUTRO = 1.8, 2.4
TARGET_CARDS = 12.0  # seconds spent on cards in total
MIN_CARD, MAX_CARD = 0.30, 0.8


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


def card_frame(t: dict, card: Image.Image, i: int, n: int, day_text: str) -> Image.Image:
    img, d = _canvas(t)
    d.rectangle([0, 0, RW, 250], fill=t["bg"])
    d.text((RW // 2, 110), day_text.upper(), font=_font(54, True), fill=_fg(t), anchor="mm")
    d.text((RW // 2, 190), f"{i} / {n}", font=_font(60, True), fill=t["accent"], anchor="mm")
    img.paste(card.resize((1000, 1250)), (40, 290))
    d.rectangle([0, 1580, RW, RH], fill=t["bg"])
    d.text((RW // 2, 1660), "FULL LIST IN TODAY'S POSTS", font=_font(44, True), fill=_fg(t), anchor="mm")
    d.text((RW // 2, 1730), "ARRESTED, NOT CONVICTED · PRESUMED INNOCENT", font=_font(28), fill=MUTED, anchor="mm")
    return img


def outro_frame(t: dict) -> Image.Image:
    img, d = _canvas(t)
    _caution_tape(d, 120, 80, "THAT'S TODAY'S LINE-UP")
    d.text((RW // 2, 560), "SEE EVERYONE", font=_font(96, True), fill=_fg(t), anchor="mm")
    d.text((RW // 2, 690), "IN TODAY'S POSTS", font=_font(80, True), fill=t["accent"], anchor="mm")
    d.text((RW // 2, 900), "FOLLOW FOR DAILY", font=_font(64, True), fill=_fg(t), anchor="mm")
    d.text((RW // 2, 980), "BOOKINGS AT 9AM", font=_font(64, True), fill=_fg(t), anchor="mm")
    d.rectangle([180, 1120, RW - 180, 1230], fill=YELLOW)
    d.text((RW // 2, 1175), "MERCH: LINK IN BIO", font=_font(56, True), fill=(20, 20, 20), anchor="mm")
    d.text((RW // 2, 1420), "Arrested, not convicted.", font=_font(44, True), fill=_fg(t), anchor="mm")
    d.text((RW // 2, 1480), "All persons are presumed innocent", font=_font(38), fill=MUTED, anchor="mm")
    d.text((RW // 2, 1530), "until proven guilty.", font=_font(38), fill=MUTED, anchor="mm")
    d.text((RW // 2, 1620), "Source: Spartanburg County Sheriff's Office", font=_font(30), fill=MUTED, anchor="mm")
    _caution_tape(d, RH - 260, 70)
    d.text((RW // 2, RH - 140), "@spartanburg_mugshots", font=_font(44, True), fill=_fg(t), anchor="mm")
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


def _ffmpeg() -> str:
    import shutil
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg  # bundled static ffmpeg binary
    return imageio_ffmpeg.get_ffmpeg_exe()


def render_reel(card_paths: list[Path], out: Path, day: datetime | None = None,
                day_text: str | None = None) -> Path:
    day = day or datetime.now()
    day_text = day_text or day.strftime("%A · %b %-d")
    t = cover_theme(day)
    n = len(card_paths)
    per = max(MIN_CARD, min(MAX_CARD, TARGET_CARDS / max(1, n)))
    slides = [(intro_frame(t, day_text, n), INTRO)]
    for i, p in enumerate(card_paths, 1):
        slides.append((card_frame(t, Image.open(p).convert("RGB"), i, n, day_text), per))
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
        (tmp / "beat.wav").write_bytes(_beat(cuts, total))
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            _ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"),
            "-i", str(tmp / "beat.wav"), "-vf", f"fps={FPS},format=yuv420p", "-c:v", "libx264",
            "-profile:v", "high", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "128k",
            "-ar", "44100", "-movflags", "+faststart", "-t", f"{total:.2f}", str(out),
        ], check=True)
    return out

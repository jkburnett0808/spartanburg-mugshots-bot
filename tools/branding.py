"""Weekly Instagram highlight covers + Fourthwall store banner.

python tools/branding.py OUTDIR [week_index]
Style rotates weekly (6 cover styles x 4 banners). Output is for Joey to upload by hand
(Instagram and Fourthwall don't allow setting these through their APIs).
"""
from __future__ import annotations
import math, random, sys
from datetime import date
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mugbot.render as R
from mugbot.render import _font, YELLOW, RED, FG

S = 720  # design square, centered on a 1080x1920 story canvas
LABELS = [("MERCH", "SHOP"), ("DAILY", "8 & 3"), ("ABOUT", "#864"), ("FAQ", "ASK US")]


def neon(label, sub, k):
    col = [(255, 40, 160), (0, 230, 255), (120, 255, 80), (255, 200, 0)][k % 4]
    bg = (8, 6, 18)
    img = Image.new("RGB", (S, S), bg); g = Image.new("RGB", (S, S), (0, 0, 0)); d = ImageDraw.Draw(g)
    d.ellipse([90, 90, S - 90, S - 90], outline=col, width=18)
    d.text((S // 2, S // 2 - 30), label, font=_font(120, True), fill=col, anchor="mm")
    img = Image.blend(img, g.filter(ImageFilter.GaussianBlur(18)), 0.9); d2 = ImageDraw.Draw(img)
    d2.ellipse([90, 90, S - 90, S - 90], outline=(255, 255, 255), width=5)
    d2.text((S // 2, S // 2 - 30), label, font=_font(120, True), fill=(255, 255, 255), anchor="mm")
    d2.text((S // 2, S // 2 + 90), sub, font=_font(54, True), fill=col, anchor="mm")
    return img, bg


def placard(label, sub, k):
    bg = (200, 202, 206); img = Image.new("RGB", (S, S), bg); d = ImageDraw.Draw(img)
    for y in range(0, S, 36): d.line([0, y, S, y], fill=(160, 162, 168), width=3)
    d.rectangle([110, 230, S - 110, 490], fill=(15, 15, 15))
    d.text((S // 2, 310), label, font=_font(92, True), fill=FG, anchor="mm")
    d.text((S // 2, 420), sub, font=_font(46, True), fill=YELLOW, anchor="mm")
    return img, bg


def tape(label, sub, k):
    bg = (14, 14, 16); img = Image.new("RGB", (S, S), bg)
    t = Image.new("RGBA", (S * 2, 150), (0, 0, 0, 0)); old = R.W; R.W = S * 2
    R._caution_tape(ImageDraw.Draw(t), 0, 150, label); R.W = old
    t = t.rotate(30, expand=True); img.paste(t, ((S - t.width) // 2, (S - t.height) // 2), t)
    return img, bg


def star(label, sub, k):
    a, b = ((230, 180, 40), (20, 24, 48)) if k % 2 == 0 else ((20, 24, 48), (230, 180, 40))
    img = Image.new("RGB", (S, S), b); d = ImageDraw.Draw(img); cx = cy = S // 2
    pts = [(cx + (250 if i % 2 == 0 else 110) * math.cos(math.radians(-90 + i * 36)),
            cy + (250 if i % 2 == 0 else 110) * math.sin(math.radians(-90 + i * 36))) for i in range(10)]
    d.polygon(pts, fill=a); d.text((cx, cy + 250), label, font=_font(64, True), fill=a, anchor="mm")
    return img, b


def sunset(label, sub, k):
    img = Image.new("RGB", (S, S)); d = ImageDraw.Draw(img)
    for y in range(S):
        t = y / S; d.line([0, y, S, y], fill=(int(255 - 60 * t), int(120 - 90 * t), int(60 + 80 * t)))
    d.ellipse([200, 180, 520, 500], fill=(255, 210, 60))
    for j in range(6): d.rectangle([180, 380 + j * 24, 540, 390 + j * 24], fill=(219, 66, 108))
    d.text((S // 2, 580), label, font=_font(80, True), fill=(30, 10, 40), anchor="mm")
    return img, (190, 40, 150)


def chalk(label, sub, k):
    bg = (34, 46, 40); img = Image.new("RGB", (S, S), bg); d = ImageDraw.Draw(img); rnd = random.Random(k)
    for _ in range(3000): d.point((rnd.randrange(S), rnd.randrange(S)), fill=(52, 66, 58))
    d.text((S // 2, S // 2 - 40), label, font=_font(110, True), fill=(235, 235, 225), anchor="mm")
    d.line([180, S // 2 + 40, S - 180, S // 2 + 40], fill=(235, 235, 225), width=6)
    d.text((S // 2, S // 2 + 110), sub, font=_font(48, True), fill=(250, 220, 120), anchor="mm")
    return img, bg


def synthwave(label, sub, k):
    """80s arcade / synthwave: purple sky, striped sun, neon grid floor."""
    img = Image.new("RGB", (S, S)); d = ImageDraw.Draw(img)
    for y in range(S):
        t = y / S; d.line([0, y, S, y], fill=(int(30 + 60 * t), int(8 + 10 * t), int(60 + 40 * t)))
    sun = Image.new("RGB", (300, 300)); sd = ImageDraw.Draw(sun)
    for y in range(300):
        t = y / 300; sd.line([0, y, 300, y], fill=(255, int(220 - 150 * t), int(60 + 120 * t)))
    m = Image.new("L", (300, 300), 0); md = ImageDraw.Draw(m); md.ellipse([0, 0, 299, 299], fill=255)
    for j in range(5): md.rectangle([0, 170 + j * 26, 300, 170 + j * 26 + 4 + j * 2], fill=0)
    img.paste(sun, (S // 2 - 150, 90), m)
    hz = 390; d.rectangle([0, hz, S, S], fill=(14, 4, 30))
    grid = (255, 50, 200)
    for i in range(-12, 13): d.line([S // 2 + i * 30, hz, S // 2 + i * 150, S], fill=grid, width=3)
    y, step = hz, 8
    while y < S: d.line([0, y, S, y], fill=grid, width=3); step = int(step * 1.35) + 2; y += step
    g = Image.new("RGB", (S, S), (0, 0, 0)); gd = ImageDraw.Draw(g)
    gd.text((S // 2, 470), label, font=_font(120, True), fill=(0, 240, 255), anchor="mm")
    glow = g.filter(ImageFilter.GaussianBlur(14))
    img = Image.fromarray(__import__("numpy").clip(__import__("numpy").asarray(img, dtype="int16") + __import__("numpy").asarray(glow, dtype="int16"), 0, 255).astype("uint8"))
    d = ImageDraw.Draw(img)
    d.text((S // 2 + 5, 475), label, font=_font(120, True), fill=(255, 40, 160), anchor="mm")
    d.text((S // 2, 470), label, font=_font(120, True), fill=(230, 255, 255), anchor="mm")
    d.text((S // 2, 600), sub, font=_font(54, True), fill=(255, 220, 90), anchor="mm")
    return img, (14, 4, 30)


def synthwave_banner():
    BW, BH = 1920, 640
    sq, _ = synthwave("", "", 0)
    img = sq.resize((BW, BW)).crop((0, 640, BW, 640 + BH)); d = ImageDraw.Draw(img)
    g = Image.new("RGB", (BW, BH), (0, 0, 0)); gd = ImageDraw.Draw(g)
    gd.text((BW // 2, 220), "SPARTANBURG", font=_font(160, True), fill=(0, 240, 255), anchor="mm")
    glow = g.filter(ImageFilter.GaussianBlur(20)); import numpy as np
    img = Image.fromarray(np.clip(np.asarray(img, dtype="int16") + np.asarray(glow, dtype="int16"), 0, 255).astype("uint8")); d = ImageDraw.Draw(img)
    d.text((BW // 2 + 7, 227), "SPARTANBURG", font=_font(160, True), fill=(255, 40, 160), anchor="mm")
    d.text((BW // 2, 220), "SPARTANBURG", font=_font(160, True), fill=(235, 255, 255), anchor="mm")
    d.rectangle([BW // 2 - 560, 380, BW // 2 + 560, 490], fill=(14, 4, 30), outline=(255, 50, 200), width=5)
    d.text((BW // 2, 435), "MUGSHOTS MERCH · INSERT COIN", font=_font(58, True), fill=(255, 220, 90), anchor="mm")
    return img, "Synthwave arcade"


COVER_STYLES = [("Neon", neon), ("Booking placard", placard), ("Police tape", tape),
                ("Sheriff star", star), ("Retro sunset", sunset), ("Chalkboard", chalk),
                ("80s synthwave", synthwave)]


def banner(k):
    BW, BH = 1920, 640; old = R.W; R.W = BW
    k %= 4
    if k == 0:
        img = Image.new("RGB", (BW, BH), (8, 6, 18)); g = Image.new("RGB", (BW, BH), (0, 0, 0)); gd = ImageDraw.Draw(g)
        gd.text((BW // 2, 250), "SPARTANBURG", font=_font(150, True), fill=(255, 40, 160), anchor="mm")
        gd.text((BW // 2, 420), "AFTER DARK MERCH", font=_font(100, True), fill=(0, 230, 255), anchor="mm")
        img.paste(g.filter(ImageFilter.GaussianBlur(22))); d = ImageDraw.Draw(img)
        d.text((BW // 2, 250), "SPARTANBURG", font=_font(150, True), fill=(255, 220, 240), anchor="mm")
        d.text((BW // 2, 420), "AFTER DARK MERCH", font=_font(100, True), fill=(220, 250, 255), anchor="mm")
        name = "Neon sign"
    elif k == 1:
        img = Image.new("RGB", (BW, BH), (214, 186, 132)); d = ImageDraw.Draw(img)
        d.rectangle([30, 30, BW - 30, BH - 30], outline=(80, 50, 20), width=10)
        d.text((BW // 2, 150), "WANTED", font=_font(170, True), fill=(70, 40, 15), anchor="mm")
        d.text((BW // 2, 330), "YOU, IN ONE OF THESE TEES", font=_font(80, True), fill=(70, 40, 15), anchor="mm")
        d.text((BW // 2, 460), "REWARD: LOOKING GOOD IN THE 864", font=_font(54, True), fill=(150, 30, 20), anchor="mm")
        name = "Wanted poster"
    elif k == 2:
        img = Image.new("RGB", (BW, BH), (14, 14, 16)); d = ImageDraw.Draw(img)
        for i, c in enumerate([(255, 210, 0), (215, 25, 35), (245, 245, 245), (60, 140, 255)]):
            d.rectangle([i * BW // 4, 0, (i + 1) * BW // 4, 40], fill=c)
        d.text((140, 230), "864", font=_font(300, True), fill=YELLOW, anchor="lm"); d.line([820, 120, 820, 520], fill=(80, 80, 90), width=6)
        d.text((880, 230), "SPARTANBURG", font=_font(110, True), fill=FG, anchor="lm")
        d.text((880, 360), "MUGSHOTS SHOP", font=_font(90, True), fill=RED, anchor="lm")
        d.text((880, 470), "Tees · Pick your color · Printed to order", font=_font(40), fill=(170, 170, 180), anchor="lm")
        name = "Area code split"
    else:
        img = Image.new("RGB", (BW, BH), (240, 234, 220)); d = ImageDraw.Draw(img)
        d.text((BW // 2, 70), "THE SPARTANBURG MUGSHOTS GAZETTE", font=_font(60, True), fill=(20, 20, 20), anchor="mm")
        d.line([60, 120, BW - 60, 120], fill=(20, 20, 20), width=5); d.line([60, 130, BW - 60, 130], fill=(20, 20, 20), width=2)
        d.text((BW // 2, 260), "LOCAL PAGE DROPS MERCH", font=_font(118, True), fill=(20, 20, 20), anchor="mm")
        d.text((BW // 2, 390), "Spartanburg residents report \"looking good\" in new tees", font=_font(46), fill=(60, 60, 60), anchor="mm")
        d.text((BW // 2, 520), "@SPARTANBURG_MUGSHOTS · EXTRA! EXTRA!", font=_font(40, True), fill=RED, anchor="mm")
        name = "Newspaper"
    R.W = old
    return img, name


def make_week(out: Path, week: int, style: str | None = None):
    out.mkdir(parents=True, exist_ok=True)
    sname, fn = next((c for c in COVER_STYLES if style and c[0].lower() == style.lower()),
                     COVER_STYLES[week % len(COVER_STYLES)])
    previews = []
    for k, (label, sub) in enumerate(LABELS):
        sq, bg = fn(label, sub, k)
        full = Image.new("RGB", (1080, 1920), bg); full.paste(sq.resize((1080, 1080)), (0, 420))
        full.save(out / f"highlight-{k + 1}-{label.lower()}.jpg", quality=93)
        previews.append(sq)
    b, bname = synthwave_banner() if fn is synthwave else banner(week)
    b.save(out / "store-banner.jpg", quality=93)
    sheet = Image.new("RGB", (1240, 300 + 440), (255, 255, 255))
    for k, sq in enumerate(previews):
        c = sq.resize((260, 260)); m = Image.new("L", (260, 260), 0); ImageDraw.Draw(m).ellipse([0, 0, 259, 259], fill=255)
        sheet.paste(c, (30 + k * 300, 20), m)
    sheet.paste(b.resize((1180, 393)), (30, 320))
    sheet.save(out / "preview.jpg", quality=90)
    return sname, bname


if __name__ == "__main__":
    out = Path(sys.argv[1])
    week = int(sys.argv[2]) if len(sys.argv) > 2 else date.today().isocalendar()[1]
    style = sys.argv[3] if len(sys.argv) > 3 else None
    print(*make_week(out, week, style), sep=" | ")

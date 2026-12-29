import io
from pathlib import Path

from PIL import Image

from mugbot import scraper
from mugbot.caption import build_caption, build_carousel_caption
from mugbot.render import render_card
from mugbot.state import SeenStore

FIX = Path(__file__).parent / "fixtures"


def _booking():
    b = scraper.parse_list((FIX / "list.html").read_text())[0]
    return scraper.parse_detail((FIX / "detail.html").read_text(), b)


def test_parse_list():
    items = scraper.parse_list((FIX / "list.html").read_text())
    assert [i.booking_number for i in items] == ["26-10521", "26-10531"]
    assert items[1].name == "Jacob Shane Addington"
    assert items[0].detail_url.endswith("/bookings/26-10521.html")
    assert items[0].photo_url.endswith(".jpeg")


def test_parse_detail():
    b = _booking()
    assert b.inmate_number == "314210"
    assert b.arrested == "12/06/2026 04:53"
    assert b.agency == "Spartanburg County S.O."
    assert len(b.charges) == 3
    assert b.charges[0].offense == "POSS METH/COCAINE BASE<1GM 1ST"


def test_caption_dedupes_charges():
    cap = build_caption(_booking())
    assert cap.count("Sptbg Mag Ct B/W") == 1
    assert "presumed innocent" in cap
    assert len(cap) <= 2200
    assert "1. Sammie Adamson" in build_carousel_caption([_booking()])


def test_render_card_is_4x5_jpeg():
    buf = io.BytesIO()
    Image.new("RGB", (200, 250), (120, 120, 120)).save(buf, "JPEG")
    out = render_card(_booking(), buf.getvalue())
    img = Image.open(io.BytesIO(out))
    assert img.format == "JPEG" and img.size == (1080, 1350)
    assert render_card(_booking(), None)


def test_seen_store(tmp_path):
    s = SeenStore(tmp_path / "seen.json")
    assert not s.is_seen("26-1")
    s.mark("26-1", "999", media_id="m1")
    s.save()
    s2 = SeenStore(tmp_path / "seen.json")
    assert s2.is_seen("26-1")
    assert s2.inmate_posted_since("999", 24)
    assert not s2.inmate_posted_since("123", 24)


def test_custom_caption_keeps_disclaimer():
    from mugbot.main import with_disclaimer, DISCLAIMER
    out = with_disclaimer("Monday came in hot, Spartanburg. #MugshotMonday", _booking())
    assert DISCLAIMER in out and "26-10521" in out
    assert with_disclaimer(None, _booking()) is None


def test_publish_skips_unapproved(tmp_path, monkeypatch):
    import json
    from mugbot import main
    monkeypatch.setattr(main, "QUEUE", tmp_path / "queue.json")
    monkeypatch.setattr(main, "STATE", tmp_path / "seen.json")
    (tmp_path / "queue.json").write_text(json.dumps([{"booking_number": "26-1", "name": "X"}]))
    main.publish()  # must not touch Instagram
    assert json.loads((tmp_path / "queue.json").read_text())[0]["booking_number"] == "26-1"


def test_hashtags_capped_at_five():
    from mugbot.caption import cap_hashtags
    out = cap_hashtags("hi #a #b #c #d #e #f #g")
    assert out.count("#") == 5 and "#f" not in out


def test_cover_look_does_not_repeat_within_a_month():
    from datetime import datetime, timedelta
    from mugbot.render import cover_theme
    start = datetime(2026, 12, 10)
    looks = [(cover_theme(start + timedelta(k))["name"], cover_theme(start + timedelta(k))["pattern"]) for k in range(45)]
    assert len(set(looks)) == len(looks)


def test_cover_design_changes_daily_and_renders():
    from datetime import datetime, timedelta
    from mugbot.render import cover_layout, render_cover
    from mugbot.covers import LAYOUT_ORDER
    start = datetime(2026, 12, 10, 8)
    n = len(LAYOUT_ORDER)
    days = [cover_layout(start + timedelta(k)) for k in range(n)]
    assert len(set(days)) == n  # every design once in any n-day window
    for k in range(n):  # the day's AM and PM posts share a design (Joey, Dec 21)
        assert cover_layout(start + timedelta(k)) == cover_layout((start + timedelta(k)).replace(hour=15))
    for lay in LAYOUT_ORDER:  # every design renders, even with no card images
        assert render_cover("Thursday · Dec 10", 19, "@x", 1, 3, day=start, layout=lay)[:2] == b"\xff\xd8"


def test_facebook_crosspost_is_noop_without_token(monkeypatch):
    from mugbot.facebook import crosspost
    monkeypatch.delenv("FB_PAGE_TOKEN", raising=False)
    assert crosspost("photos", ["https://example.com/a.jpg"], "hi") is None


def test_facebook_carousel_builds_multi_photo_post(monkeypatch):
    import json as _j
    from mugbot import facebook
    calls = []

    class R:
        def __init__(self, j): self._j, self.status_code, self.text = j, 200, ""
        def json(self): return self._j

    def fake_post(url, data=None, **kw):
        calls.append((url, data))
        return R({"id": f"p{len(calls)}"})
    monkeypatch.setattr(facebook.requests, "post", fake_post)
    page = facebook.FacebookPage("tok", "123")
    fid = page.post_photos(["https://x/a.jpg", "https://x/b.jpg"], "cap")
    assert fid == "p3" and calls[2][0].endswith("/123/feed")
    assert _j.loads(calls[2][1]["attached_media[1]"]) == {"media_fbid": "p2"}


def test_special_post_sends_all_images_as_one_carousel(monkeypatch, tmp_path):
    import json
    from mugbot import facebook, main
    (tmp_path / "state").mkdir()
    req = tmp_path / "state" / "special_post.json"
    req.write_text(json.dumps({"images": ["cards/a.jpg", "cards/b.jpg"], "caption": "new tees", "fb_caption": "fb tees"}))
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://x.test")
    sent = {}
    monkeypatch.setattr(main.Instagram, "resolve_user_id", lambda self: "1")
    monkeypatch.setattr(main.Instagram, "post_carousel", lambda self, urls, cap: sent.update(ig=(urls, cap)) or "9")
    monkeypatch.setattr(facebook, "crosspost", lambda kind, urls, cap, log=print: sent.update(fb=(urls, cap)))
    monkeypatch.setattr(main, "crosspost", lambda kind, urls, cap, log=print: sent.update(fb=(urls, cap)))
    main.special_post()
    urls = ["https://x.test/cards/a.jpg", "https://x.test/cards/b.jpg"]
    assert sent == {"ig": (urls, "new tees"), "fb": (urls, "fb tees")}
    assert not req.exists()


def test_finished_video_posts_as_is_without_tiktok(monkeypatch, tmp_path):
    import json
    from mugbot import main
    (tmp_path / "state").mkdir()
    req = tmp_path / "state" / "reel_request.json"
    req.write_text(json.dumps({"video": "cards/x.mp4", "caption": "tees"}))
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://x.test")
    sent = []
    monkeypatch.setattr(main.Instagram, "resolve_user_id", lambda self: "1")
    monkeypatch.setattr(main.Instagram, "post_reel", lambda self, url, cap: sent.append(("ig", url, cap)) or "9")
    monkeypatch.setattr(main, "crosspost", lambda kind, urls, cap, log=print: sent.append((kind, urls[0], cap)))
    monkeypatch.setattr(main, "make_and_post_reel", lambda *a: sent.append("rendered"))
    main.reel_only()
    assert sent == [("ig", "https://x.test/cards/x.mp4", "tees"), ("reel", "https://x.test/cards/x.mp4", "tees")]
    assert not req.exists()


def test_reel_comment_goes_on_both_and_failure_does_not_stop(monkeypatch, tmp_path):
    import json
    from mugbot import main
    (tmp_path / "state").mkdir()
    req = tmp_path / "state" / "reel_request.json"
    req.write_text(json.dumps({"video": "cards/x.mp4", "caption": "tees", "comment": "song by X"}))
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://x.test")
    sent = []
    monkeypatch.setattr(main.Instagram, "resolve_user_id", lambda self: "1")
    monkeypatch.setattr(main.Instagram, "post_reel", lambda self, url, cap: "9")
    monkeypatch.setattr(main, "crosspost", lambda *a, **k: "77")

    def boom(self, path, **data):
        sent.append((path, data["message"]))
        raise RuntimeError("no permission")
    monkeypatch.setattr(main.Instagram, "_post", boom)

    class Page:
        def comment(self, oid, text):
            sent.append((oid, text))
            return "c1"
    monkeypatch.setattr(main.FacebookPage, "from_env", classmethod(lambda cls: Page()))
    main.reel_only()
    assert sent == [("9/comments", "song by X"), ("77", "song by X")]
    assert not req.exists()

from mugbot import tiktok


def test_chunk_plan_small_file_is_one_chunk():
    assert tiktok.chunk_plan(3_000_000) == (3_000_000, 1)
    assert tiktok.chunk_plan(12_000_000) == (12_000_000, 1)


def test_chunk_plan_merges_remainder_into_last_chunk():
    size = 50_000_123
    chunk, count = tiktok.chunk_plan(size)
    assert chunk == tiktok.CHUNK and count == size // tiktok.CHUNK
    assert size - chunk * (count - 1) >= tiktok.MIN_CHUNK


def test_caption_strips_hashtags_and_keeps_disclaimer():
    text = tiktok.tiktok_caption("Busy Sunday in Sparkle City 🚨\n#Spartanburg #mugshots #lots")
    assert "Busy Sunday in Sparkle City 🚨" in text
    assert "Arrested, not convicted" in text
    assert "comments" in text
    assert text.count("#") == 5


def test_disabled_without_secrets(monkeypatch):
    for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    assert tiktok.crosspost_video([], "x", log=lambda *a: None) is None

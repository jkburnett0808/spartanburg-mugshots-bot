from datetime import datetime, timedelta, timezone

import requests

from mugbot import source_posts, watch

T0 = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


def at(hours):
    return T0 + timedelta(hours=hours)


def test_quiet_page_goes_stale_then_recovers():
    s = watch.evaluate({}, ["26-1", "26-2"], "", T0)
    assert s["status"] == "ok"
    s = watch.evaluate(s, ["26-2"], "", at(9))  # old bookings dropping off is not an update
    assert s["status"] == "ok"
    s = watch.evaluate(s, ["26-2"], "", at(10))
    assert s["status"] == "stale" and s["since"] == at(10).isoformat()
    s = watch.evaluate(s, ["26-2"], "", at(11))
    assert s["since"] == at(10).isoformat()  # same incident
    s = watch.evaluate(s, ["26-2", "26-3"], "", at(12))
    assert s["status"] == "ok"


def test_down_keeps_history():
    s = watch.evaluate({}, ["26-1"], "", T0)
    s = watch.evaluate(s, None, "ConnectTimeout", at(1))
    assert (s["status"], s["detail"]) == ("down", "ConnectTimeout")
    s = watch.evaluate(s, ["26-1"], "", at(2))
    assert s["status"] == "ok" and s["last_new_at"] == T0.isoformat()


def test_empty_list_is_stale():
    s = watch.evaluate({}, ["26-1"], "", T0)
    s = watch.evaluate(s, [], "", at(1))
    assert s["status"] == "stale"
    assert watch.evaluate(s, ["26-1"], "", at(2))["last_new_at"] == T0.isoformat()


def test_probe_retries_before_calling_it_down():
    calls = []

    def flaky(*a, **k):
        calls.append(1)
        r = requests.Response()
        r.status_code, r._content = (503 if len(calls) < 3 else 200), b"<html></html>"
        return r

    assert watch.probe(get=flaky, sleep=lambda s: None) == ([], "")
    assert len(calls) == 3

    def dead(*a, **k):
        raise requests.ConnectTimeout()

    assert watch.probe(attempts=2, get=dead, sleep=lambda s: None) == (None, "ConnectTimeout")


def test_ready_posts():
    for kind in ("down", "stale"):
        assert source_posts.render(kind, T0).size == (1080, 1350)
        assert source_posts.caption(kind, T0).count("#") == 5

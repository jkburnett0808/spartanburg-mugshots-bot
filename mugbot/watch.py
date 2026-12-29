"""Watch the sheriff's bookings page: is it up, and is it still getting new mugshots?

    python -m mugbot.watch status.json     # check once and update the status file

Run by .github/workflows/watch-source.yml, which keeps the status file
on the `source-status` branch. It never posts anything.

status: "ok"    the page loads and new bookings keep appearing
        "down"  the page failed to load on three machines in a row (about 15 minutes)
        "stale" the page loads, but no new booking for STALE_HOURS, or none are listed
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import scraper

# The longest normal gap between new mugshots in Dec 2026 was 7h20m.
STALE_HOURS = float(os.environ.get("STALE_HOURS") or 10)
ATTEMPTS = 4  # per machine; the workflow tries three machines before saying "down"
WAIT_SECONDS = 45


def probe(attempts: int = ATTEMPTS, wait: float = WAIT_SECONDS, get=requests.get, sleep=time.sleep):
    """(booking numbers, "") if the page loads, else (None, the last error)."""
    error = ""
    for i in range(attempts):
        if i:
            sleep(wait)
        try:
            r = get(scraper.BASE, headers=scraper.HEADERS, timeout=30)
            r.raise_for_status()
            return [b.booking_number for b in scraper.parse_list(r.text)], ""
        except requests.HTTPError as e:
            error = f"HTTP {e.response.status_code}"
        except requests.RequestException as e:
            error = type(e).__name__
        print(f"attempt {i + 1}/{attempts}: {error}")
    return None, error


def evaluate(prev: dict, numbers: list[str] | None, error: str, now: datetime) -> dict:
    stamp = now.isoformat(timespec="seconds")
    known = prev.get("known", [])
    last_new = prev.get("last_new_at") or stamp
    if numbers is None:
        status, detail = "down", error
    else:
        if set(numbers) - set(known):
            last_new = stamp
        if numbers:
            known = sorted(numbers)
        age = now - datetime.fromisoformat(last_new)
        if not numbers:
            status, detail = "stale", "the page loads but lists no bookings"
        elif age >= timedelta(hours=STALE_HOURS):
            status, detail = "stale", f"no new booking for {age.total_seconds() / 3600:.0f} hours"
        else:
            status, detail = "ok", ""
    return {
        "status": status,
        "detail": detail,
        "since": prev["since"] if prev.get("status") == status else stamp,
        "checked_at": stamp,
        "last_new_at": last_new,
        "listed": len(numbers or []),
        "known": known,
    }


def main(path: str) -> None:
    p = Path(path)
    prev = json.loads(p.read_text()) if p.exists() and p.stat().st_size else {}
    numbers, error = probe()
    out = evaluate(prev, numbers, error, datetime.now(timezone.utc))
    p.write_text(json.dumps(out, indent=1))
    print({k: v for k, v in out.items() if k != "known"})


if __name__ == "__main__":
    main(sys.argv[1])

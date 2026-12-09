"""Remembers which bookings were already posted, so each one goes out once."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class SeenStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data: dict = {"bookings": {}, "inmates": {}}
        if self.path.exists():
            self.data.update(json.loads(self.path.read_text()))

    def is_seen(self, booking_number: str) -> bool:
        return booking_number in self.data["bookings"]

    def inmate_posted_since(self, inmate_number: str, hours: float) -> bool:
        ts = self.data["inmates"].get(inmate_number)
        if not inmate_number or not ts:
            return False
        age = datetime.now(timezone.utc) - datetime.fromisoformat(ts)
        return age.total_seconds() < hours * 3600

    def mark(self, booking_number: str, inmate_number: str = "", media_id: str = "", skipped: str = ""):
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.data["bookings"][booking_number] = {"at": now, "media_id": media_id, "skipped": skipped}
        if inmate_number and not skipped:
            self.data["inmates"][inmate_number] = now

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=1, sort_keys=True))

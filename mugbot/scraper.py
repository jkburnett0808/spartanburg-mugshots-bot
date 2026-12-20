"""Fetch bookings from the Spartanburg County Sheriff mugshot site.

The site serves plain static HTML:
  - list:   https://mugshots.spartanburgsheriff.org/bookings/
  - detail: https://mugshots.spartanburgsheriff.org/bookings/<booking-number>.html
  - photo:  https://mugshots.spartanburgsheriff.org/MugShots/...jpeg
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://mugshots.spartanburgsheriff.org/bookings/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; mugbot/1.0)"}


@dataclass
class Charge:
    statute: str = ""
    offense: str = ""
    court: str = ""
    warrant: str = ""
    bond: str = ""


@dataclass
class Booking:
    booking_number: str
    name: str
    detail_url: str
    photo_url: str | None = None
    inmate_number: str = ""
    dob: str = ""
    race_gender: str = ""
    height: str = ""
    weight: str = ""
    arrested: str = ""
    released: str = ""
    agency: str = ""
    charges: list[Charge] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _get(session: requests.Session, url: str, retries: int = 5) -> requests.Response:
    last = None
    for attempt in range(retries):
        try:
            r = session.get(url, headers=HEADERS, timeout=30)
            r.raise_for_status()
            return r
        except requests.RequestException as e:  # pragma: no cover - network
            last = e
            time.sleep(10 * (attempt + 1))
    raise last  # type: ignore[misc]


def parse_list(html: str, base: str = BASE) -> list[Booking]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Booking] = []
    for a in soup.select("a.card"):
        bn_el = a.select_one(".bnstrip")
        name_el = a.select_one(".name")
        if not bn_el or not name_el:
            continue
        img = a.select_one(".photo img")
        out.append(
            Booking(
                booking_number=bn_el.get_text(strip=True),
                name=name_el.get_text(strip=True),
                detail_url=urljoin(base, a.get("href", "")),
                photo_url=urljoin(base, img["src"]) if img and img.get("src") else None,
            )
        )
    return out


def parse_detail(html: str, booking: Booking) -> Booking:
    soup = BeautifulSoup(html, "html.parser")
    fields: dict[str, str] = {}
    for strong in soup.select("#rightCol strong"):
        span = strong.find_next_sibling("span")
        key = strong.get_text(strip=True).rstrip(":").lower()
        fields[key] = span.get_text(strip=True) if span else ""
    booking.inmate_number = fields.get("inmate number", "")
    booking.dob = fields.get("d.o.b.", "")
    booking.race_gender = fields.get("race/gender", "")
    booking.height = fields.get("height", "")
    booking.weight = fields.get("weight", "")
    booking.arrested = fields.get("arrested", "")
    booking.released = fields.get("released", "")
    booking.agency = fields.get("arresting agency", "")
    img = soup.select_one("#photo img")
    if img and img.get("src"):
        booking.photo_url = img["src"]
    booking.charges = []
    for tr in soup.select("#offense tbody tr"):
        vals = [td.select_one(".value") for td in tr.select("td")]
        vals = [v.get_text(strip=True) if v else "" for v in vals]
        vals += [""] * (5 - len(vals))
        booking.charges.append(Charge(*vals[:5]))
    return booking


def fetch_bookings(session: requests.Session | None = None) -> list[Booking]:
    session = session or requests.Session()
    return parse_list(_get(session, BASE).text)


def fetch_detail(booking: Booking, session: requests.Session | None = None) -> Booking:
    session = session or requests.Session()
    return parse_detail(_get(session, booking.detail_url).text, booking)


def fetch_photo(url: str, session: requests.Session | None = None) -> bytes:
    session = session or requests.Session()
    return _get(session, url).content

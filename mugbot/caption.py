from __future__ import annotations

from .render import unique_offenses

DEFAULT_TEMPLATE = """{name}
Booked: {arrested}
Agency: {agency}

Charges:
{charges}

Booking #{booking_number}. Source: Spartanburg County Sheriff's Office public booking records.
Arrested, not convicted. All persons are presumed innocent until proven guilty in a court of law.

{hashtags}"""

DEFAULT_HASHTAGS = "#Spartanburg #SpartanburgSC #SpartanburgCounty #UpstateSC #mugshots"
# Instagram allows only 5 hashtags per post, so each carousel of the day gets a
# different set to reach more hashtag pages.
def hashtag_set(part: int = 1, reel: bool = False, day=None) -> str:
    """Rotate the sets by day too, so every set gets used daily across the posts."""
    from datetime import datetime
    o = (day or datetime.now()).toordinal()
    i = (o + 3) if reel else (o + part - 1)
    if getattr(day, "hour", 0) >= 12:  # the 3 PM post gets different sets from the morning's
        i += 2
    return HASHTAG_SETS[i % len(HASHTAG_SETS)]


HASHTAG_SETS = [  # local tags first (a small page can rank there); one broad tag from Joey's best manual posts
    "#Spartanburg #SpartanburgSC #SpartanburgCounty #UpstateSC #mugshots",
    "#SpartanburgSC #HubCity #864 #UpstateSouthCarolina #crime",
    "#Spartanburg #SpartanburgCounty #BoilingSprings #UpstateSC #arrested",
    "#SpartanburgSC #Spartanburg #864 #SouthCarolina #mugshots",
]
# Instagram search now indexes caption keywords, so add a plain-words search line.
SEARCH_LINE = "Spartanburg SC arrests & daily bookings · Upstate South Carolina · Spartanburg County Sheriff"


def build_caption(booking, template: str = DEFAULT_TEMPLATE, hashtags: str = DEFAULT_HASHTAGS) -> str:
    charges = "\n".join(f"• {o.title()}" for o in unique_offenses(booking)) or "• (not listed)"
    text = template.format(
        name=booking.name,
        arrested=booking.arrested or "n/a",
        agency=booking.agency or "n/a",
        charges=charges,
        booking_number=booking.booking_number,
        hashtags=hashtags,
    )
    return cap_hashtags(text)[:2200]  # Instagram caption limit


def build_carousel_caption(bookings, hashtags: str = DEFAULT_HASHTAGS) -> str:
    parts = []
    for i, b in enumerate(bookings, 1):
        offs = unique_offenses(b)
        first = offs[0].title() if offs else "Charges not listed"
        more = f" (+{len(offs) - 1} more)" if len(offs) > 1 else ""
        parts.append(f"{i}. {b.name}: {first}{more}")
    text = (
        "Spartanburg County bookings\n\n" + "\n".join(parts) +
        "\n\nSource: Spartanburg County Sheriff's Office public booking records. "
        "Arrested, not convicted. All persons are presumed innocent.\n\n" + hashtags
    )
    return cap_hashtags(text)[:2200]


def cap_hashtags(text: str, limit: int = 5) -> str:
    """Instagram allows at most 5 hashtags per post (since Dec 2025); drop extras."""
    import re
    count = 0

    def keep(m):
        nonlocal count
        count += 1
        return m.group(0) if count <= limit else ""
    out = re.sub(r"(?<!\w)#\w+", keep, text)
    return re.sub(r"[ \t]{2,}", " ", out).strip()

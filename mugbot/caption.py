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
# Instagram allows only 5 hashtags per post. Every post gets its own combination
# (Joey, Dec 20: "Make every post unique"): 2 Spartanburg tags + 1 town + 1 regional + 1 broad.
# Local tags come first because a small page can rank there.
HASHTAG_CORE = ["#Spartanburg", "#SpartanburgSC", "#SpartanburgCounty", "#HubCity", "#864"]
HASHTAG_TOWNS = ["#BoilingSprings", "#Duncan", "#Inman", "#Lyman", "#Woodruff",
                 "#Chesnee", "#Landrum", "#Wellford", "#Cowpens", "#Pacolet"]
HASHTAG_REGION = ["#UpstateSC", "#UpstateSouthCarolina", "#SouthCarolina", "#SCnews", "#Upstate"]
HASHTAG_BROAD = ["#mugshots", "#crime", "#arrested", "#booked", "#mugshot"]
_CORE_PAIRS = [(a, b) for i, a in enumerate(HASHTAG_CORE) for b in HASHTAG_CORE[i + 1:]]
_COMBOS = len(_CORE_PAIRS) * len(HASHTAG_TOWNS) * len(HASHTAG_REGION) * len(HASHTAG_BROAD)  # 2500


def post_slot(part: int = 1, reel: bool = False, day=None) -> int:
    """A number unique to each post: 8 slots a day (AM carousels 1-3, AM Reel, PM carousels 1-3, PM Reel)."""
    from datetime import datetime
    day = day or datetime.now()
    k = 3 if reel else min(max(part, 1), 3) - 1
    if getattr(day, "hour", 0) >= 12:
        k += 4
    return day.toordinal() * 8 + k


def hashtag_set(part: int = 1, reel: bool = False, day=None) -> str:
    """A different 5-tag combination for every post; no combination repeats for 2,500 posts
    (about 10 months at 8 posts a day), and neighboring posts share few tags."""
    s = (post_slot(part, reel, day) * 1291) % _COMBOS  # 1291 is coprime with 2500, so this never collides
    pair = _CORE_PAIRS[s % len(_CORE_PAIRS)]; s //= len(_CORE_PAIRS)
    town = HASHTAG_TOWNS[s % len(HASHTAG_TOWNS)]; s //= len(HASHTAG_TOWNS)
    region = HASHTAG_REGION[s % len(HASHTAG_REGION)]; s //= len(HASHTAG_REGION)
    broad = HASHTAG_BROAD[s % len(HASHTAG_BROAD)]
    return " ".join([*pair, town, region, broad])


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


_EMOJI = None


def strip_emoji(text: str) -> str:
    """No emoji in captions (Joey, Dec 29: "Take out the emoji it makes it seem like AI wrote this")."""
    import re
    global _EMOJI
    if _EMOJI is None:
        _EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]")
    out = _EMOJI.sub("", text)
    out = "\n".join(re.sub(r"[ \t]{2,}", " ", l).rstrip() for l in out.split("\n"))
    return re.sub(r" +([.,!?:])", r"\1", out).strip()


def cap_hashtags(text: str, limit: int = 5) -> str:
    """Instagram allows at most 5 hashtags per post (since Dec 2025); drop extras."""
    import re
    text = strip_emoji(text)
    count = 0

    def keep(m):
        nonlocal count
        count += 1
        return m.group(0) if count <= limit else ""
    out = re.sub(r"(?<!\w)#\w+", keep, text)
    return re.sub(r"[ \t]{2,}", " ", out).strip()

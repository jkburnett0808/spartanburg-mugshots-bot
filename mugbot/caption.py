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

DEFAULT_HASHTAGS = "@spartanburg_mugshots #Spartanburg #SpartanburgCounty #SC #Mugshots"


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
    return text[:2200]  # Instagram caption limit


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
    return text[:2200]

"""All time handling lives here so every module follows one rule:

    Store times in the database as UTC. Convert to Indian time only when showing them.

Milestone 2 added the display helpers (to_ist, format_ist) for consent and verification times.
Milestone 3 added today_ist(): which calendar date it is in India right now.

One more rule for reminders: a schedule time such as "08:30" is Indian time, and a reminder
(a reminder_occurrences row) keeps the Indian calendar date and the Indian clock text exactly as
the schedule says. Those two values are NOT converted to UTC. Only moments that the system records
itself (created_at, started_at, ...) are UTC.
"""

from datetime import date, datetime, timedelta, timezone

# India is UTC+05:30 all year round (no daylight saving), so a fixed offset is enough.
IST_OFFSET = timedelta(hours=5, minutes=30)


def utcnow() -> datetime:
    """The current time in UTC, without a timezone label.

    SQLite does not remember timezones, so we always store "naive" UTC times.
    Every *_at column in the database uses this function for its default value.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_ist(moment: datetime) -> datetime:
    """A stored (naive UTC) time as Indian Standard Time, for display only."""
    return moment + IST_OFFSET


def today_ist(now: datetime | None = None) -> date:
    """The calendar date in India right now.

    India is 5 hours 30 minutes ahead of UTC, so between 18:30 and 24:00 UTC the Indian date is
    already the next day. Tests pass `now` (a naive UTC time) to check those edges.
    """
    return to_ist(now if now is not None else utcnow()).date()


def format_ist(moment: datetime | None) -> str:
    """For example "09 Nov 2026, 10:00 IST". An empty value gives an empty text."""
    if moment is None:
        return ""
    return to_ist(moment).strftime("%d %b %Y, %H:%M") + " IST"

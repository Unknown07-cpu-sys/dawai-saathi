"""The automatic dialler (real-product step R2): rings reminders by itself at the right time.

Until now a person had to press "Ring". Now, when `DIALLER_ENABLED=1`, a small background loop looks at the
clock every few seconds and does what a caregiver would expect:

    due time reached          -> the elder's phone RINGS (the voice page shows "Incoming call")
    nobody picks up in time   -> the call is recorded as "no answer"          (attempt 1)
    a few minutes later       -> it RINGS AGAIN                               (attempt 2, the retry)
    nobody picks up again     -> "no response" + ONE caregiver dashboard note (never "not taken")
    the elder picks up        -> the normal voice conversation (app/services/voice.py)

Nothing here is stored as "ringing". Whether a call is ringing is worked out from the clock and from the
call attempts that are already saved, so a restart of the server can never leave a call stuck.

Honesty rules:
    * A call is only recorded as "no answer" if its ring window really ended while the system was running.
      If the system was off (more than LATE_GRACE_SECONDS late), nothing is recorded: no call was made.
    * A missed call is never a report. Only the elder's own words are reports.
    * The channel is "simulator": the elder's phone is the browser page. Real telephone calls come later and
      will plug in at `place_call` below.
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Elder, Medicine, ReminderOccurrence, ScheduleItem
from app.services import ownership, reminders, voice
from app.timeutil import IST_OFFSET, to_ist, today_ist, utcnow

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Policy:
    """The timing rules. Defaults come from the settings (environment variables); tests pass their own."""

    ring_seconds: int
    retry_delay_seconds: int
    late_grace_seconds: int

    @classmethod
    def from_settings(cls) -> "Policy":
        return cls(settings.ring_seconds, settings.retry_delay_seconds, settings.late_grace_seconds)


@dataclass(frozen=True)
class Window:
    """When one call attempt of one reminder rings. All times are naive UTC, like everything stored."""

    occurrence: ReminderOccurrence
    attempt_no: int
    start: datetime
    end: datetime


def due_moment(occurrence: ReminderOccurrence) -> datetime:
    """The due date and clock time (which are Indian time) as a naive UTC moment."""
    hour, minute = occurrence.due_time.split(":")
    return datetime.combine(occurrence.due_date, time(int(hour), int(minute))) - IST_OFFSET


def ring_window(occurrence: ReminderOccurrence, policy: Policy) -> Window | None:
    """The attempt that is next in line for this reminder and when it rings, or None if no call is wanted.

    No call is wanted when the reminder is already resolved, when the elder has picked up (answered),
    when the attempts are used up, or when the schedule item is no longer active and verified."""
    item = occurrence.schedule_item
    if occurrence.status != "scheduled":
        return None
    if not (item.active and item.verified and item.medicine.elder.consent_given):
        return None
    attempts = sorted(occurrence.attempts, key=lambda a: a.attempt_no)
    if len(attempts) >= settings.max_call_attempts:
        return None
    if attempts and attempts[-1].outcome not in reminders.UNANSWERED:
        return None  # answered (or still in progress): nothing more to ring
    if attempts:
        start = attempts[-1].started_at + timedelta(seconds=policy.retry_delay_seconds)
    else:
        start = due_moment(occurrence)
    return Window(occurrence, len(attempts) + 1, start, start + timedelta(seconds=policy.ring_seconds))


def _candidates(db: Session, now: datetime, caregiver_id: int | None = None) -> list[ReminderOccurrence]:
    """Reminders that could be ringing now: today's and yesterday's (a call just before midnight).

    Whose (R1): with `caregiver_id` only that caregiver's elders (what the voice page of a signed-in caregiver may
    see ring). Without it every elder that has an owner (the background loop works for everybody). An elder with
    no owner is never called."""
    today = today_ist(now)
    days = [today - timedelta(days=1), today]
    owner = Elder.caregiver_id.is_not(None) if caregiver_id is None else ownership.owned_by(caregiver_id)
    return list(
        db.scalars(
            select(ReminderOccurrence)
            .join(ScheduleItem, ScheduleItem.id == ReminderOccurrence.schedule_item_id)
            .join(Medicine, Medicine.id == ScheduleItem.medicine_id)
            .join(Elder, Elder.id == Medicine.elder_id)
            .where(ReminderOccurrence.due_date.in_(days), ReminderOccurrence.status == "scheduled", owner)
            .order_by(ReminderOccurrence.due_date, ReminderOccurrence.due_time, ReminderOccurrence.id)
        )
    )


def ringing_calls(
    db: Session, now: datetime | None = None, policy: Policy | None = None, *, caregiver_id: int | None = None
) -> list[dict]:
    """The calls that are ringing right now (read only; nothing is saved).

    The web page always passes `caregiver_id`, so a caregiver's phone never rings for another caregiver's elder."""
    moment = now if now is not None else utcnow()
    rules = policy or Policy.from_settings()
    calls = []
    for occurrence in _candidates(db, moment, caregiver_id):
        window = ring_window(occurrence, rules)
        if window is None or not (window.start <= moment < window.end):
            continue
        medicine = occurrence.schedule_item.medicine
        calls.append(
            {
                "id": occurrence.id,
                "attempt_no": window.attempt_no,
                "elder": medicine.elder.name,
                "address_as": medicine.elder.address_as,
                "medicine": medicine.name,
                "spoken_name": medicine.spoken_name,
                "due_time": occurrence.due_time,
                "when": voice._due_phrase(occurrence.due_time),
                "seconds_left": max(0, int((window.end - moment).total_seconds())),
            }
        )
    return calls


@dataclass
class TickResult:
    expired: list[tuple[int, int]]  # (reminder id, attempt number) recorded as "no answer" in this tick
    skipped_late: list[int]  # reminders left alone because the system was off when they were due
    no_response: list[int]  # reminders that became "no response" in this tick


def tick(db: Session, now: datetime | None = None, policy: Policy | None = None) -> TickResult:
    """Record "no answer" for every call whose ring window has ended. Safe to run as often as you like."""
    moment = now if now is not None else utcnow()
    rules = policy or Policy.from_settings()
    result = TickResult([], [], [])
    for occurrence in _candidates(db, moment):
        window = ring_window(occurrence, rules)
        if window is None or moment < window.end:
            continue  # nothing to do, or still ringing / still waiting
        if moment > window.end + timedelta(seconds=rules.late_grace_seconds):
            result.skipped_late.append(occurrence.id)  # the system was off: no call was made, so record nothing
            continue
        try:
            outcome = voice.record_no_answer(db, occurrence.id, now=moment)
        except voice.VoiceError as error:
            # Someone picked up (or the schedule changed) a moment ago. That is fine; look at it next time.
            logger.info("Reminder %s: no-answer not recorded (%s)", occurrence.id, error.code)
            db.rollback()
            continue
        result.expired.append((occurrence.id, outcome["attempt_no"]))
        if outcome["status"] == "no_response":
            result.no_response.append(occurrence.id)
    return result


def generate_today(db: Session, now: datetime | None = None) -> int:
    """Make sure today's reminders exist (the schedule creates one per medicine and day). Returns how many are new."""
    today: date = today_ist(now)
    return reminders.generate_occurrences(db, today, today).created


def run_once(session_factory, now: datetime | None = None) -> TickResult:
    """What the background loop does each time: create today's reminders, then expire finished calls."""
    with session_factory() as db:
        generate_today(db, now)
        return tick(db, now)


def place_call(occurrence: ReminderOccurrence) -> None:  # pragma: no cover - placeholder for real telephony
    """Where a real telephone provider will be called later (a paid, approved step). Today the elder's phone is
    the browser page, which finds the ringing call by itself, so there is nothing to place."""
    raise NotImplementedError("Real telephony is not built yet")


def describe_now(db: Session, now: datetime | None = None) -> str:
    """A one-line status for the page and the logs."""
    moment = now if now is not None else utcnow()
    return f"{to_ist(moment).strftime('%H:%M:%S')} IST, {len(ringing_calls(db, moment))} ringing"

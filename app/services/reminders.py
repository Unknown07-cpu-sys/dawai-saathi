"""The reminder engine (Milestone 3): make reminder records, and manage call attempts.

Nothing in this file makes a real phone call, sends a message, listens to anyone or decides what
an elder meant. Those come in later milestones. This file only does three things:

    generate_occurrences()   turn schedule items into ONE reminder (an "occurrence") per date
    record_attempt()         record one try to reach the elder; at most two tries per reminder
    reminders_for_date()     read the reminders of one date back, for the dashboard

Rules that THIS file enforces, because the database cannot:

    1. Only schedule items that are BOTH active AND verified get reminders or call attempts.
    2. A reminder gets at most settings.max_call_attempts (2) call attempts. The third is refused.
    3. The same medicine at the same time on the same date gets ONE reminder, even when the
       caregiver typed the same schedule item twice.
    4. A missed call is never a report and never "not taken". It can only lead to "no_response".
    5. A reminder that is already resolved is never created again and never called again.

Times. A schedule time such as "08:30" is Indian time (IST). A reminder keeps the Indian calendar
date (due_date) and the Indian clock text (due_time) exactly as the schedule says; neither is
converted to UTC. Moments that the system records itself (created_at, started_at, ...) are UTC.

Every public function saves with ONE commit. If anything goes wrong it rolls back, so a request
saves everything or nothing.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import Date, DateTime, String, func, insert, literal, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, selectinload

from app.config import settings
from app.models import (
    CALL_CHANNELS,
    CALL_OUTCOMES,
    OCCURRENCE_STATUSES,
    CallAttempt,
    Elder,
    Medicine,
    ReminderOccurrence,
    ScheduleItem,
)
from app.services import ownership
from app.timeutil import utcnow

# Reminders are created for at most this many days in one request. It keeps one click small.
MAX_RANGE_DAYS = 31

# A call that did not reach the elder. Only these outcomes allow a retry.
UNANSWERED = ("no_answer", "failed")

# Words shown on the dashboard. Note: nothing here ever says "verified": a status only says
# what the elder REPORTED, and "no_response" only says that the calls were not answered.
STATUS_LABELS = {
    "scheduled": "Scheduled, nothing reported yet",
    "reported_taken": "Elder reported taken",
    "reported_not_taken": "Elder reported not taken",
    "unclear": "Answer unclear",
    "no_response": "No response (calls not answered)",
    "help_requested": "Help requested",
}
OUTCOME_LABELS = {"answered": "Answered", "no_answer": "No answer", "failed": "Call failed"}
# If the database rules ever change, these lists must change with them. Fail loudly, not silently.
assert tuple(STATUS_LABELS) == OCCURRENCE_STATUSES, "status labels must match the database rule"
assert tuple(OUTCOME_LABELS) == CALL_OUTCOMES, "outcome labels must match the database rule"


class ReminderError(Exception):
    """A request that the reminder engine refuses. Nothing was saved.

    `code` is a short word that the web routes and the tests look at (for example "attempt_limit").
    The text of the exception is a sentence that a person can read.
    """

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Small pure helpers (no database): easy to test on their own
# ---------------------------------------------------------------------------

# fullmatch (not match) and [0-9] (not \d): the same care as the schedule form.
# This is the same rule as the database CHECK on schedule_items.time_of_day (a test compares them).
_TIME = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
# What the schedule form writes: single digits 0-6 separated by commas, for example "0,2,4".
_REPEAT_DAYS = re.compile(r"[0-6](,[0-6])*")


def is_valid_time(text) -> bool:
    """Is this a clock time HH:MM from 00:00 to 23:59?"""
    return isinstance(text, str) and _TIME.fullmatch(text) is not None


def parse_repeat_days(text) -> frozenset[int] | None:
    """The weekdays in a repeat_days text (Monday = 0 ... Sunday = 6), or None if it is not valid.

    The database does not check this column, so this function does. It is strict on purpose:
    anything that the dashboard form could not have written (empty, letters, 7, spaces, the same
    day twice) is "not valid", and such a schedule item then gets no reminders and is reported.
    """
    if not isinstance(text, str) or not _REPEAT_DAYS.fullmatch(text):
        return None
    numbers = [int(part) for part in text.split(",")]
    if len(set(numbers)) != len(numbers):
        return None
    return frozenset(numbers)


def days_in_range(start_date: date, end_date: date) -> list[date]:
    """Every calendar date from start_date to end_date, both included. Refuses a bad range."""
    for value in (start_date, end_date):
        # datetime is a kind of date, so it must be refused by name: a time of day has no meaning here
        if not isinstance(value, date) or isinstance(value, datetime):
            raise ReminderError("bad_date_range", "The start and end must both be calendar dates.")
    if end_date < start_date:
        raise ReminderError("bad_date_range", "The end date cannot be before the start date.")
    count = (end_date - start_date).days + 1
    if count > MAX_RANGE_DAYS:
        raise ReminderError("range_too_long", f"Choose at most {MAX_RANGE_DAYS} days at a time.")
    return [start_date + timedelta(days=offset) for offset in range(count)]


# ---------------------------------------------------------------------------
# A. Generating reminders (occurrences)
# ---------------------------------------------------------------------------


@dataclass
class SkippedItem:
    """A schedule item that was NOT used because its data is not valid."""

    schedule_item_id: int
    reason: str


@dataclass
class GenerationResult:
    """What one run of generate_occurrences() did. Counts are in "reminders" (one item on one date)."""

    start_date: date
    end_date: date
    items_used: int = 0  # active + verified schedule items that were looked at
    ignored_items: int = 0  # schedule items that are NOT both active and verified: no reminders at all
    created: int = 0  # new reminders saved by this run
    already_existed: int = 0  # reminders that were already there (an earlier run made them)
    duplicate_entries: int = 0  # not created: an identical schedule entry already has this reminder
    skipped: list[SkippedItem] = field(default_factory=list)  # items with invalid data


def generate_occurrences(
    db: Session, start_date: date, end_date: date, *, now: datetime | None = None, caregiver_id: int | None = None
) -> GenerationResult:
    """Create the reminders that are due from start_date to end_date (Indian dates, both included).

    Safe to run again and again: a reminder that already exists is never created a second time and
    never changed (so a reminder that the elder already answered keeps its status).

    `now` is the UTC time written into created_at; tests pass a fixed value.
    Raises ReminderError for a bad date range. Any other error rolls everything back.

    WHOSE schedules (R1): with `caregiver_id` only that caregiver's elders. Without it (the automatic dialler,
    which works for everybody) every elder that HAS an owner. An elder with no owner is never touched.
    """
    days = days_in_range(start_date, end_date)
    moment = now if now is not None else utcnow()
    result = GenerationResult(start_date, end_date)

    try:
        # Rule 1: ONLY active AND verified items. (verified_by / verified_at are re-checked even
        # though the database already insists on them for a verified item.)
        owned = Elder.caregiver_id.is_not(None) if caregiver_id is None else ownership.owned_by(caregiver_id)
        items = db.scalars(
            select(ScheduleItem)
            .join(Medicine, Medicine.id == ScheduleItem.medicine_id)
            .join(Elder, Elder.id == Medicine.elder_id)
            .where(
                owned,
                ScheduleItem.active.is_(True),
                ScheduleItem.verified.is_(True),
                ScheduleItem.verified_by.is_not(None),
                ScheduleItem.verified_at.is_not(None),
            )
            .order_by(ScheduleItem.id)  # oldest entry first: it "owns" the reminder if two are identical
        ).all()
        all_items = db.scalar(
            select(func.count())
            .select_from(ScheduleItem)
            .join(Medicine, Medicine.id == ScheduleItem.medicine_id)
            .join(Elder, Elder.id == Medicine.elder_id)
            .where(owned)
        )
        result.items_used = len(items)
        result.ignored_items = all_items - len(items)

        for item in items:
            weekdays = parse_repeat_days(item.repeat_days)
            if weekdays is None:
                result.skipped.append(SkippedItem(item.id, "its repeat days are not valid"))
                continue
            if not is_valid_time(item.time_of_day):
                result.skipped.append(SkippedItem(item.id, "its time is not a valid HH:MM"))
                continue

            for day in days:
                if day.weekday() not in weekdays:  # date.weekday(): Monday = 0 ... Sunday = 6
                    continue
                outcome = _insert_if_missing(db, item, day, moment)
                if outcome == "created":
                    result.created += 1
                elif outcome == "already_existed":
                    result.already_existed += 1
                elif outcome == "duplicate_entry":
                    result.duplicate_entries += 1
                else:  # the item changed while we were working: leave it for the next run
                    result.skipped.append(SkippedItem(item.id, f"it changed while reminders were made ({day})"))

        db.commit()  # ONE commit: all the new reminders of this run, or none
    except Exception:
        db.rollback()
        raise
    return result


def _insert_if_missing(db: Session, item: ScheduleItem, day: date, moment: datetime) -> str:
    """Save the reminder of `item` on `day` unless it exists. Returns what happened, as a word.

    "created", "already_existed", "duplicate_entry" or "changed".

    Why ONE SQL statement ("INSERT ... SELECT ... WHERE NOT EXISTS ...") and not "look first, then
    insert" in Python? Between a look and an insert another request could slip in and both would
    insert. SQLite takes the write lock BEFORE it runs a statement that writes, and it runs the
    whole statement while holding that lock, so the check and the insert cannot be split by
    another connection or another program. The UNIQUE rule of the database stays as a last guard.

    The statement inserts nothing when:
      - this schedule item already has a reminder on this date, or
      - ANOTHER schedule item of the SAME medicine already has a reminder at the SAME time on this
        date (the caregiver typed the same entry twice), or
      - the item is no longer active and verified, or its time is no longer the one we read.
    """
    twin_item = aliased(ScheduleItem)  # an alias, so the inner query is not mixed up with the outer one
    same_item_same_date = select(ReminderOccurrence.id).where(
        ReminderOccurrence.schedule_item_id == item.id,
        ReminderOccurrence.due_date == day,
    )
    same_medicine_same_time = (
        select(ReminderOccurrence.id)
        .join(twin_item, twin_item.id == ReminderOccurrence.schedule_item_id)
        .where(
            twin_item.medicine_id == item.medicine_id,
            ReminderOccurrence.due_date == day,
            ReminderOccurrence.due_time == item.time_of_day,
        )
    )
    wanted = select(
        ScheduleItem.id,
        literal(day, Date),
        ScheduleItem.time_of_day,  # due_time is COPIED from the schedule item, as models.py asks
        literal("scheduled", String),
        literal(moment, DateTime),
        literal(moment, DateTime),
    ).where(
        ScheduleItem.id == item.id,
        ScheduleItem.active.is_(True),
        ScheduleItem.verified.is_(True),
        ScheduleItem.time_of_day == item.time_of_day,
        ~same_item_same_date.exists(),
        ~same_medicine_same_time.exists(),
    )
    statement = insert(ReminderOccurrence).from_select(
        ["schedule_item_id", "due_date", "due_time", "status", "status_updated_at", "created_at"],
        wanted,
    )
    if db.execute(statement).rowcount == 1:
        return "created"

    # Nothing was inserted. Find out why, only so that the result can say it truthfully.
    if db.scalar(same_item_same_date.limit(1)) is not None:
        return "already_existed"
    if db.scalar(same_medicine_same_time.limit(1)) is not None:
        return "duplicate_entry"
    return "changed"


# ---------------------------------------------------------------------------
# C. Call attempts
# ---------------------------------------------------------------------------


@dataclass
class AttemptResult:
    attempt: CallAttempt
    created: bool  # False: this exact attempt was already recorded, and nothing new was saved
    occurrence_status: str


def _max_attempts() -> int:
    """Read at the moment of use (not once at import) so a test can change the setting."""
    return settings.max_call_attempts


def record_attempt(
    db: Session,
    occurrence_id: int,
    attempt_no: int,
    outcome: str,
    *,
    channel: str = "simulator",
    now: datetime | None = None,
    caregiver_id: int | None = None,
) -> AttemptResult:
    """Record that attempt number `attempt_no` to reach the elder ended with `outcome`.

    Nothing is called here: M3 records attempts (the simulator or, later, the telephone does the
    calling). The caller says WHICH attempt it is, and that is what makes a repeated request safe:
    sending "attempt 1 = no_answer" twice records attempt 1 once and changes nothing the second
    time (created=False). Sending a different outcome for an attempt that exists is refused.

    Refused with a ReminderError (nothing saved) when:
      not_found                 the reminder does not exist
      attempt_limit             the attempt number is above the limit (the third attempt)
      attempt_already_recorded  that attempt exists with a different outcome or channel
      not_scheduled             the reminder is already resolved (reported, unclear, no_response...)
      not_eligible              its schedule item is not active and verified any more
      wrong_order               attempt 2 before attempt 1, or attempt 1 is still in progress
      no_retry_needed           attempt 1 was answered, and a retry is only for calls not answered
      bad_attempt_no / bad_outcome / bad_channel   the request itself is malformed

    With `caregiver_id` (the web pages always pass it) a reminder of another caregiver's elder is "not_found".

    The second attempt that is not answered turns the reminder into "no_response". Nothing else
    ever changes the status here: a missed call is not a report and not "not taken".
    """
    _check_request_shape(attempt_no, outcome, channel)
    moment = now if now is not None else utcnow()

    try:
        occurrence = (
            db.get(ReminderOccurrence, occurrence_id)
            if caregiver_id is None
            else ownership.get_owned_occurrence(db, occurrence_id, caregiver_id)
        )
        if occurrence is None:
            raise ReminderError("not_found", "That reminder does not exist.")
        if attempt_no > _max_attempts():
            raise ReminderError("attempt_limit", _limit_message())

        attempts = _attempts_of(db, occurrence.id)
        already = next((a for a in attempts if a.attempt_no == attempt_no), None)
        if already is not None:
            return _repeat_of(already, outcome, channel)

        _check_can_record(occurrence, occurrence.schedule_item, attempts, attempt_no)

        attempt = CallAttempt(
            occurrence_id=occurrence.id,
            attempt_no=attempt_no,
            channel=channel,
            started_at=moment,
            ended_at=moment,  # a simulated attempt has no real duration
            outcome=outcome,
        )
        db.add(attempt)
        if attempt_no >= _max_attempts() and outcome in UNANSWERED:
            occurrence.status = "no_response"
            occurrence.status_updated_at = moment
        db.commit()  # the attempt and the status change are saved together, or not at all
    except IntegrityError:
        # Another request saved the same attempt number a moment before us. The database refused
        # our copy (UNIQUE rule), which is exactly right. Treat it like any repeated request.
        db.rollback()
        existing = db.scalar(
            select(CallAttempt).where(
                CallAttempt.occurrence_id == occurrence_id, CallAttempt.attempt_no == attempt_no
            )
        )
        if existing is None:
            raise
        return _repeat_of(existing, outcome, channel)
    except Exception:
        db.rollback()
        raise
    return AttemptResult(attempt, created=True, occurrence_status=occurrence.status)


def _check_request_shape(attempt_no, outcome, channel) -> None:
    if isinstance(attempt_no, bool) or not isinstance(attempt_no, int):
        raise ReminderError("bad_attempt_no", "The attempt number must be a whole number.")
    if attempt_no < 1:
        raise ReminderError("bad_attempt_no", "The attempt number must be 1 or more.")
    if outcome not in CALL_OUTCOMES:
        raise ReminderError("bad_outcome", "The outcome must be: " + ", ".join(CALL_OUTCOMES) + ".")
    if channel not in CALL_CHANNELS:
        raise ReminderError("bad_channel", "The channel must be: " + ", ".join(CALL_CHANNELS) + ".")


def _limit_message() -> str:
    return (
        f"A reminder can have at most {_max_attempts()} call attempts "
        "(the first call and one retry). No more can be recorded."
    )


def _attempts_of(db: Session, occurrence_id: int) -> list[CallAttempt]:
    return list(
        db.scalars(
            select(CallAttempt)
            .where(CallAttempt.occurrence_id == occurrence_id)
            .order_by(CallAttempt.attempt_no)
        )
    )


def _repeat_of(existing: CallAttempt, outcome: str, channel: str) -> AttemptResult:
    """The same attempt number was sent again. Same details: nothing to do. Different: refuse."""
    if existing.outcome != outcome or existing.channel != channel:
        raise ReminderError(
            "attempt_already_recorded",
            f"Attempt {existing.attempt_no} was already recorded as "
            f'"{OUTCOME_LABELS.get(existing.outcome, "in progress")}". It was not changed.',
        )
    return AttemptResult(existing, created=False, occurrence_status=existing.occurrence.status)


def _check_can_record(
    occurrence: ReminderOccurrence, item: ScheduleItem, attempts: list[CallAttempt], attempt_no: int
) -> None:
    """Raise ReminderError unless attempt number `attempt_no` may be recorded now.

    The page uses the same function to decide whether to show the "record an attempt" form, so the
    page and the backend can never disagree.
    """
    if len(attempts) >= _max_attempts():
        raise ReminderError("attempt_limit", _limit_message())
    if occurrence.status != "scheduled":
        label = STATUS_LABELS.get(occurrence.status, occurrence.status)
        raise ReminderError(
            "not_scheduled", f'This reminder is already "{label}". No more call attempts are allowed.'
        )
    if not (item.active and item.verified and item.verified_by and item.verified_at):
        raise ReminderError(
            "not_eligible", "This schedule item is not active and verified, so no call may be recorded."
        )

    if attempt_no == 1:
        if attempts:
            raise ReminderError("wrong_order", "Attempt 1 must be the first attempt of a reminder.")
        return

    previous = next((a for a in attempts if a.attempt_no == attempt_no - 1), None)
    if previous is None:
        raise ReminderError("wrong_order", f"Attempt {attempt_no - 1} has not been recorded yet.")
    if any(a.attempt_no > attempt_no for a in attempts):
        raise ReminderError("wrong_order", "A later attempt already exists.")
    if previous.outcome is None:
        raise ReminderError("wrong_order", f"Attempt {previous.attempt_no} is still in progress.")
    if previous.outcome not in UNANSWERED:
        raise ReminderError(
            "no_retry_needed",
            f"Attempt {previous.attempt_no} was answered, and a retry is only for calls that were not answered.",
        )


# ---------------------------------------------------------------------------
# Reading reminders back, for the dashboard
# ---------------------------------------------------------------------------


@dataclass
class ReminderRow:
    """One line of the reminder list: a reminder with its elder, medicine and call attempts."""

    occurrence: ReminderOccurrence
    elder: Elder
    medicine: Medicine
    attempts: list[CallAttempt]
    next_attempt_no: int | None  # the attempt the page may offer next, or None
    next_attempt_note: str  # when None: a sentence that says why


def next_attempt_for(occurrence: ReminderOccurrence, attempts: list[CallAttempt]) -> tuple[int | None, str]:
    """Which attempt may be recorded next? (number, "") or (None, reason). Used by the page only:
    record_attempt() makes its own checks, with the same rules, on every request."""
    numbers = [a.attempt_no for a in attempts]
    candidate = max(numbers) + 1 if numbers else 1
    if candidate > _max_attempts():
        return None, "Both call attempts have been used."
    try:
        _check_can_record(occurrence, occurrence.schedule_item, attempts, candidate)
    except ReminderError as error:
        return None, error.message
    return candidate, ""


def get_occurrence(db: Session, occurrence_id: int, *, caregiver_id: int) -> ReminderOccurrence | None:
    """The reminder, or None if it does not exist OR its elder belongs to another caregiver."""
    return ownership.get_owned_occurrence(db, occurrence_id, caregiver_id)


def first_reminder_date(db: Session, start_date: date, end_date: date, *, caregiver_id: int) -> date | None:
    """The earliest date from start_date to end_date that has a reminder of this caregiver's elders, or None."""
    return db.scalar(
        select(ReminderOccurrence.due_date)
        .join(ScheduleItem, ScheduleItem.id == ReminderOccurrence.schedule_item_id)
        .join(Medicine, Medicine.id == ScheduleItem.medicine_id)
        .join(Elder, Elder.id == Medicine.elder_id)
        .where(
            ReminderOccurrence.due_date >= start_date,
            ReminderOccurrence.due_date <= end_date,
            ownership.owned_by(caregiver_id),
        )
        .order_by(ReminderOccurrence.due_date)
        .limit(1)
    )


def reminders_for_date(db: Session, day: date, *, caregiver_id: int) -> list[ReminderRow]:
    """All reminders due on one Indian date for this caregiver's elders, earliest time first, then by elder."""
    found = db.execute(
        select(ReminderOccurrence, Medicine, Elder)
        .join(ScheduleItem, ScheduleItem.id == ReminderOccurrence.schedule_item_id)
        .join(Medicine, Medicine.id == ScheduleItem.medicine_id)
        .join(Elder, Elder.id == Medicine.elder_id)
        .where(ReminderOccurrence.due_date == day, ownership.owned_by(caregiver_id))
        .order_by(ReminderOccurrence.due_time, Elder.id, ReminderOccurrence.id)
        .options(selectinload(ReminderOccurrence.attempts))
    ).all()

    rows = []
    for occurrence, medicine, elder in found:
        attempts = sorted(occurrence.attempts, key=lambda attempt: attempt.attempt_no)
        next_no, note = next_attempt_for(occurrence, attempts)
        rows.append(ReminderRow(occurrence, elder, medicine, attempts, next_no, note))
    return rows

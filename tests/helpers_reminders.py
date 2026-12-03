"""Small builders shared by the Milestone 3 test files (not a test file itself).

They write rows straight into the test database, so a test shows only what it is about.
All names and numbers are fictional.
"""

from datetime import date, datetime

from sqlalchemy import select

from app.models import Elder, Medicine, ReminderOccurrence, ScheduleItem
from helpers_auth import DEFAULT_CAREGIVER_ID, ensure_caregiver

# A fixed "now" (naive UTC, as the database stores it). 04:30 UTC is 10:00 in India.
FIXED_NOW = datetime(2026, 11, 12, 4, 30, 0)

# Handy dates. 2026-11-12 is a THURSDAY. Monday = 0 ... Sunday = 6.
MON, TUE, WED, THU, FRI, SAT, SUN = (date(2026, 11, day) for day in range(9, 16))

ALL_DAYS = "0,1,2,3,4,5,6"


def make_elder(db, **changes) -> Elder:
    values = dict(
        name="Demo Dadaji",
        address_as="Dadaji",
        phone="+910000000001",
        language="hi",
        caregiver_name="Demo Caregiver",
        consent_given=True,
    )
    values.update(changes)
    # Since R1 every elder belongs to a caregiver. By default: the demo caregiver (id 1), created if missing.
    owner = values.setdefault("caregiver_id", DEFAULT_CAREGIVER_ID)
    if owner is not None:
        ensure_caregiver(db, owner)
    elder = Elder(**values)
    db.add(elder)
    db.commit()
    return elder


def make_medicine(db, elder, name="Demo BP tablet", spoken_name="BP wali dawa") -> Medicine:
    medicine = Medicine(elder_id=elder.id, name=name, spoken_name=spoken_name)
    db.add(medicine)
    db.commit()
    return medicine


def make_item(
    db,
    medicine,
    time_of_day="08:30",
    repeat_days=ALL_DAYS,
    *,
    verified=True,
    active=True,
    **changes,
) -> ScheduleItem:
    """A schedule item. By default it is active AND verified, so it is allowed to make reminders."""
    values = dict(
        medicine_id=medicine.id,
        time_of_day=time_of_day,
        repeat_days=repeat_days,
        verified=verified,
        active=active,
        verified_by="Demo Caregiver" if verified else None,
        verified_at=FIXED_NOW if verified else None,
    )
    values.update(changes)
    item = ScheduleItem(**values)
    db.add(item)
    db.commit()
    return item


def make_world(db, **item_changes):
    """One elder, one medicine and one schedule item. Returns (elder, medicine, item)."""
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    item = make_item(db, medicine, **item_changes)
    return elder, medicine, item


def make_occurrence(db, item, day=THU, status="scheduled") -> ReminderOccurrence:
    """A reminder written directly (not through the generator), to test the attempt rules alone."""
    occurrence = ReminderOccurrence(
        schedule_item_id=item.id, due_date=day, due_time=item.time_of_day, status=status
    )
    db.add(occurrence)
    db.commit()
    return occurrence


def all_occurrences(db) -> list[ReminderOccurrence]:
    db.expire_all()
    return list(db.scalars(select(ReminderOccurrence).order_by(ReminderOccurrence.id)))


def due_pairs(db) -> list[tuple[date, str]]:
    """Every reminder as (date, time), sorted. Handy for comparing with an expected list."""
    return sorted((o.due_date, o.due_time) for o in all_occurrences(db))


def count_rows(db, model) -> int:
    db.expire_all()
    return len(db.scalars(select(model)).all())

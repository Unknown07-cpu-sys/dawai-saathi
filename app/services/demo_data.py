"""Fictional demo data for the hackathon build (no real person, phone number or medicine).

Why this file exists: when someone starts the app with `docker compose up` there is no database yet,
so the voice phone would have nothing to remind. `seed_demo_data` adds ONE made-up elder with three
caregiver-verified schedule items, and `ensure_today` makes sure today's reminders exist.

Both functions are safe to run again and again: they never add a second copy of anything.
"""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Elder, Medicine, ScheduleItem
from app.services import reminders
from app.timeutil import today_ist, utcnow

# (name shown on the dashboard, how the reminder says it, time in Indian time)
DEMO_MEDICINES = (
    ("BP medicine", "BP wali dawa", "08:00"),
    ("Sugar medicine", "sugar wali dawa", "14:00"),
    ("Calcium tablet", "calcium ki goli", "20:00"),
)


def seed_demo_data(db: Session) -> bool:
    """Add the fictional elder, medicines and verified schedule. Returns False if the app already has an elder."""
    if db.scalar(select(func.count()).select_from(Elder)):
        return False

    now = utcnow()
    elder = Elder(
        name="Kamla Devi (demo)",
        address_as="दादी जी",  # Devanagari, so the Hindi voice says it naturally
        phone="+91 90000 00001",  # fictional; no real call is ever made
        language="hi",
        caregiver_name="Rohan (demo caregiver)",
        consent_given=True,
        consent_recorded_at=now,
    )
    db.add(elder)
    db.flush()  # gives the elder an id

    for name, spoken_name, time_of_day in DEMO_MEDICINES:
        medicine = Medicine(elder_id=elder.id, name=name, spoken_name=spoken_name)
        db.add(medicine)
        db.flush()
        db.add(
            ScheduleItem(
                medicine_id=medicine.id,
                time_of_day=time_of_day,
                active=True,
                verified=True,
                verified_by="Rohan (demo caregiver)",
                verified_at=now,
            )
        )
    db.commit()
    return True


def ensure_day(db: Session, day: date) -> int:
    """Create the reminders of one Indian date for every verified, active schedule item. Returns how many are new.

    A "practice day" (tomorrow, the day after) gives a fresh set of reminders, so a demo can be repeated
    without deleting anything: reports are append-only records and are never erased."""
    return reminders.generate_occurrences(db, day, day).created


def ensure_today(db: Session) -> int:
    """Create today's reminders (Indian date). Returns how many are new."""
    return ensure_day(db, today_ist())

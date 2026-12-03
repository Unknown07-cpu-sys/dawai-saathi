"""Fictional demo data for the hackathon build (no real person, phone number or medicine).

Why this file exists: when someone starts the app with `docker compose up` there is no database yet,
so the voice phone would have nothing to remind. `seed_demo_data` adds ONE made-up elder with three
caregiver-verified schedule items, and `ensure_today` makes sure today's reminders exist.

Both functions are safe to run again and again: they never add a second copy of anything.

Since R1 there are two ways to seed:
  * at server start (no caregiver id): ONE demo elder with no owner, only while the app has no caregiver and no elder.
    The first caregiver who registers takes it over (app/services/auth.py).
  * with a caregiver id (the "Add the demo elder" button): ONE demo elder for that caregiver, if they do not
    already have it. Every caregiver's copy is separate; nobody sees anybody else's.
"""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Caregiver, Elder, Medicine, ScheduleItem
from app.services import reminders
from app.timeutil import today_ist, utcnow

# (name shown on the dashboard, how the reminder says it, time in Indian time)
DEMO_ELDER_NAME = "Kamla Devi (demo)"
DEMO_MEDICINES = (
    ("BP medicine", "BP wali dawa", "08:00"),
    ("Sugar medicine", "sugar wali dawa", "14:00"),
    ("Calcium tablet", "calcium ki goli", "20:00"),
)


def seed_demo_data(db: Session, caregiver_id: int | None = None) -> bool:
    """Add the fictional elder, medicines and verified schedule. Returns False if nothing was added.

    Without `caregiver_id`: only when the app has no elder and no caregiver at all (the very first start).
    With `caregiver_id`: only when that caregiver does not already have the demo elder."""
    if caregiver_id is None:
        if db.scalar(select(func.count()).select_from(Elder)) or db.scalar(select(func.count()).select_from(Caregiver)):
            return False
    elif db.scalar(
        select(func.count()).select_from(Elder).where(Elder.caregiver_id == caregiver_id, Elder.name == DEMO_ELDER_NAME)
    ):
        return False

    now = utcnow()
    elder = Elder(
        name=DEMO_ELDER_NAME,
        address_as="दादी जी",  # Devanagari, so the Hindi voice says it naturally
        phone="+91 90000 00001",  # fictional; no real call is ever made
        language="hi",
        caregiver_name="Rohan (demo caregiver)",
        consent_given=True,
        consent_recorded_at=now,
        caregiver_id=caregiver_id,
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


def ensure_day(db: Session, day: date, caregiver_id: int | None = None) -> int:
    """Create the reminders of one Indian date for every verified, active schedule item (of this caregiver's elders,
    or of every owned elder when no caregiver is given). Returns how many are new.

    A "practice day" (tomorrow, the day after) gives a fresh set of reminders, so a demo can be repeated
    without deleting anything: reports are append-only records and are never erased."""
    return reminders.generate_occurrences(db, day, day, caregiver_id=caregiver_id).created


def ensure_today(db: Session, caregiver_id: int | None = None) -> int:
    """Create today's reminders (Indian date). Returns how many are new."""
    return ensure_day(db, today_ist(), caregiver_id)

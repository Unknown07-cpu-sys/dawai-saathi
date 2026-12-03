"""What the caregiver dashboard reads and writes in the database.

Routes call these functions; the functions call nothing on the web. Each "create" function
saves with one commit, so a request either saves everything or nothing.

Nothing here makes a call, creates a reminder or changes a reported status. Those
arrive in later milestones.

Since R1 every function is scoped to ONE caregiver (`caregiver_id`): it only counts, lists or changes
that caregiver's elders. See app/services/ownership.py.
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Elder, Medicine, ScheduleItem
from app.services import ownership
from app.timeutil import utcnow


@dataclass
class ElderRow:
    """One line of the elder list on the dashboard."""

    elder: Elder
    medicine_count: int
    schedule_count: int


def dashboard_summary(db: Session, *, caregiver_id: int) -> dict:
    """The totals shown at the top of the dashboard (this caregiver's elders only)."""
    mine = ownership.owned_by(caregiver_id)
    elder_count = db.scalar(select(func.count()).select_from(Elder).where(mine))
    medicine_count = db.scalar(
        select(func.count()).select_from(Medicine).join(Elder, Elder.id == Medicine.elder_id).where(mine)
    )
    items = (
        select(func.count())
        .select_from(ScheduleItem)
        .join(Medicine, Medicine.id == ScheduleItem.medicine_id)
        .join(Elder, Elder.id == Medicine.elder_id)
        .where(mine)
    )
    schedule_count = db.scalar(items)
    verified_count = db.scalar(items.where(ScheduleItem.verified.is_(True)))
    return {
        "elder_count": elder_count,
        "medicine_count": medicine_count,
        "schedule_count": schedule_count,
        "verified_count": verified_count,
        "unverified_count": schedule_count - verified_count,
    }


def elder_rows(db: Session, *, caregiver_id: int) -> list[ElderRow]:
    """This caregiver's elders with how many medicines and schedule items they have, oldest profile first."""
    medicine_counts = dict(
        db.execute(
            select(Medicine.elder_id, func.count())
            .join(Elder, Elder.id == Medicine.elder_id)
            .where(ownership.owned_by(caregiver_id))
            .group_by(Medicine.elder_id)
        ).all()
    )
    schedule_counts = dict(
        db.execute(
            select(Medicine.elder_id, func.count(ScheduleItem.id))
            .join(ScheduleItem, ScheduleItem.medicine_id == Medicine.id)
            .join(Elder, Elder.id == Medicine.elder_id)
            .where(ownership.owned_by(caregiver_id))
            .group_by(Medicine.elder_id)
        ).all()
    )
    elders = db.scalars(select(Elder).where(ownership.owned_by(caregiver_id)).order_by(Elder.id)).all()
    return [
        ElderRow(elder, medicine_counts.get(elder.id, 0), schedule_counts.get(elder.id, 0))
        for elder in elders
    ]


def get_elder(db: Session, elder_id: int, *, caregiver_id: int) -> Elder | None:
    """The elder, or None if it does not exist OR belongs to another caregiver (the two look the same)."""
    return ownership.get_owned_elder(db, elder_id, caregiver_id)


def schedule_rows(db: Session, elder: Elder) -> list[ScheduleItem]:
    """All schedule items of one elder, earliest time first."""
    return list(
        db.scalars(
            select(ScheduleItem)
            .join(Medicine, ScheduleItem.medicine_id == Medicine.id)
            .where(Medicine.elder_id == elder.id)
            .order_by(ScheduleItem.time_of_day, ScheduleItem.id)
        )
    )


def create_elder(db: Session, cleaned: dict, *, caregiver_id: int) -> Elder:
    """Save a new elder that belongs to `caregiver_id`. The consent time is the moment of saving (server clock)."""
    consent_given = bool(cleaned["consent_given"])
    elder = Elder(
        name=cleaned["name"],
        address_as=cleaned["address_as"],
        phone=cleaned["phone"],
        language=cleaned["language"],
        caregiver_name=cleaned["caregiver_name"],
        consent_given=consent_given,
        consent_recorded_at=utcnow() if consent_given else None,
        caregiver_id=caregiver_id,
    )
    db.add(elder)
    db.commit()
    return elder


def add_medicine(db: Session, elder: Elder, cleaned: dict, *, caregiver_id: int) -> Medicine:
    """Save a medicine for this elder, with the words exactly as the caregiver typed them."""
    ownership.require_elder_owner(elder, caregiver_id)
    medicine = Medicine(
        elder_id=elder.id,
        name=cleaned["name"],
        spoken_name=cleaned["spoken_name"],
        instruction_text=cleaned["instruction_text"],
    )
    db.add(medicine)
    db.commit()
    return medicine


def add_schedule_item(db: Session, elder: Elder, cleaned: dict, *, caregiver_id: int) -> ScheduleItem:
    """Save a schedule item for one of this elder's medicines.

    Raises ValueError if the medicine does not exist or belongs to another elder, and ownership.NotOwned
    if the elder is not this caregiver's.
    Verification details are filled in ONLY if the caregiver ticked "verified"; the time of
    verification comes from the server clock. An unverified item gets no details at all.
    """
    ownership.require_elder_owner(elder, caregiver_id)
    medicine = db.get(Medicine, cleaned["medicine_id"])
    if medicine is None or medicine.elder_id != elder.id:
        raise ValueError("That medicine does not belong to this elder.")

    verified = bool(cleaned["verified"])
    item = ScheduleItem(
        medicine_id=medicine.id,
        time_of_day=cleaned["time_of_day"],
        repeat_days=cleaned["repeat_days"],
        verified=verified,
        verified_by=cleaned["verified_by"] if verified else None,
        verified_at=utcnow() if verified else None,
    )
    db.add(item)
    db.commit()
    return item

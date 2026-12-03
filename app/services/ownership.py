"""Who may see and change what (R1): every elder belongs to exactly one caregiver.

Everything a caregiver can reach (medicines, schedule items, reminders, call attempts, reports, notifications) hangs
below an elder, so ONE question decides it all: "does this elder belong to the signed-in caregiver?".
This file is the only place that answers it, so the rule cannot be written slightly differently in ten places.

How the rule is used:
  * routes call the get_owned_* helpers FIRST. A record that does not exist and a record that belongs to somebody
    else give the same answer (None, shown to the browser as 404), so nobody can find out which ids exist.
  * services that list or change data take `caregiver_id` and put it in the database query itself, so another
    caregiver's rows are never even read.
  * an elder with no owner (made before accounts existed, not yet claimed) belongs to nobody: nothing finds it.
"""

from sqlalchemy import ColumnElement, false, select
from sqlalchemy.orm import Session

from app.models import Elder, Medicine, ReminderOccurrence, ScheduleItem


class NotOwned(Exception):
    """A service was asked to touch a record that is not the caregiver's. Shown to the browser as 404."""


def owned_by(caregiver_id) -> ColumnElement[bool]:
    """The database condition "this elder belongs to caregiver `caregiver_id`".

    If `caregiver_id` is not a real number (None, text, True...) the condition is always FALSE. That matters: in SQL,
    "caregiver_id = NULL" written carelessly can match the elders that have no owner. Here it can never match."""
    if isinstance(caregiver_id, int) and not isinstance(caregiver_id, bool):
        return Elder.caregiver_id == caregiver_id
    return false()


def get_owned_elder(db: Session, elder_id: int, caregiver_id: int) -> Elder | None:
    """The elder, but only if it belongs to this caregiver. Otherwise None (the same answer as 'does not exist')."""
    return db.scalar(select(Elder).where(Elder.id == elder_id, owned_by(caregiver_id)))


def get_owned_occurrence(db: Session, occurrence_id: int, caregiver_id: int) -> ReminderOccurrence | None:
    """A reminder, but only if its elder belongs to this caregiver."""
    return db.scalar(
        select(ReminderOccurrence)
        .join(ScheduleItem, ScheduleItem.id == ReminderOccurrence.schedule_item_id)
        .join(Medicine, Medicine.id == ScheduleItem.medicine_id)
        .join(Elder, Elder.id == Medicine.elder_id)
        .where(ReminderOccurrence.id == occurrence_id, owned_by(caregiver_id))
    )


def require_elder_owner(elder: Elder, caregiver_id: int) -> None:
    """A second check inside services that receive an Elder object: refuse if it is not this caregiver's."""
    if elder is None or elder.caregiver_id is None or isinstance(caregiver_id, bool) or elder.caregiver_id != caregiver_id:
        raise NotOwned()

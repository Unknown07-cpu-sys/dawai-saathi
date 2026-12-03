"""Reminder pages: create reminders from schedules, see one day's reminders, record simulated attempts.

Three addresses:
    GET  /reminders                          the page (add ?date=2026-11-12 to see another day)
    POST /reminders/generate                 create the reminders of a date range (safe to repeat)
    POST /reminders/{occurrence_id}/attempts record one SIMULATED call attempt (no real call is made)

As in the caregiver pages, the route only reads the form, asks the service, and shows the answer.
The rules (who gets a reminder, the limit of two attempts) live in app/services/reminders.py.

Since R1 these pages show and change only the signed-in caregiver's own elders' reminders. A reminder that belongs
to somebody else gives the same 404 as one that does not exist.
"""

import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Caregiver
from app.security import require_caregiver
from app.services import reminder_forms, reminders
from app.services.forms import FormResult
from app.templating import templates
from app.timeutil import today_ist

router = APIRouter()
logger = logging.getLogger(__name__)

# The message after a save is chosen from this fixed list by a short code in the address,
# so nothing that a person typed can appear in an address (same idea as the caregiver pages).
NOTICES = {
    "attempt_recorded": "Simulated attempt recorded. No real call was made.",
    "attempt_repeated": "That attempt was already recorded. Nothing new was saved.",
}

# What each refusal code from the service means for the browser.
#   422 = the request itself is malformed   409 = the request is well-formed but not allowed now
_BAD_REQUEST_CODES = {"bad_date_range", "range_too_long", "bad_attempt_no", "bad_outcome", "bad_channel"}


def _text_fields(form) -> dict:
    """The plain-text fields of a submitted form (uploaded files are ignored)."""
    return {key: value for key, value in form.items() if isinstance(value, str)}


def _status_for(error: reminders.ReminderError) -> int:
    if error.code == "not_found":
        return 404
    return 422 if error.code in _BAD_REQUEST_CODES else 409


def _page(
    request: Request,
    db: Session,
    owner: Caregiver,
    day: date,
    *,
    notice: str | None = None,
    banner_error: str | None = None,
    generate_form: FormResult | None = None,
    result: reminders.GenerationResult | None = None,
    status_code: int = 200,
):
    today = today_ist()
    default_values = {"start_date": today.isoformat(), "end_date": today.isoformat()}
    return templates.TemplateResponse(
        request,
        "reminders.html",
        {
            "today": today,
            "day": day,
            "rows": reminders.reminders_for_date(db, day, caregiver_id=owner.id),
            "notice": notice,
            "banner_error": banner_error,
            "generate_values": generate_form.values if generate_form else default_values,
            "generate_errors": generate_form.errors if generate_form else {},
            "result": result,
            "status_labels": reminders.STATUS_LABELS,
            "outcome_labels": reminders.OUTCOME_LABELS,
            "max_range_days": reminders.MAX_RANGE_DAYS,
            "max_attempts": settings.max_call_attempts,
        },
        status_code=status_code,
    )


@router.get("/reminders", response_class=HTMLResponse)
def show_reminders(
    request: Request,
    day: str | None = Query(None, alias="date"),
    notice: str | None = None,
    db: Session = Depends(get_db),
    owner: Caregiver = Depends(require_caregiver),
):
    """The reminder page for one day. With no ?date= it shows today (Indian date)."""
    if day is None:
        chosen, banner, status = today_ist(), None, 200
    else:
        chosen = reminder_forms.parse_iso_date(day)
        if chosen is None:  # a wrong date in the address: show today and say so
            chosen, banner, status = today_ist(), "That date is not valid. Showing today instead.", 422
        else:
            banner, status = None, 200
    return _page(request, db, owner, chosen, notice=NOTICES.get(notice or ""), banner_error=banner, status_code=status)


@router.post("/reminders/generate", response_class=HTMLResponse)
async def generate_reminders(
    request: Request, db: Session = Depends(get_db), owner: Caregiver = Depends(require_caregiver)
):
    """Create the reminders of a date range. Running it twice is harmless, so after a successful
    run the page is simply shown (no redirect): a browser refresh cannot create anything twice."""
    form = await request.form()
    checked = reminder_forms.validate_generate_form(_text_fields(form), today_ist())
    if not checked.ok:
        banner = "Please fix the messages below. Nothing was created."
        return _page(request, db, owner, today_ist(), banner_error=banner, generate_form=checked, status_code=422)

    start, end = checked.cleaned["start_date"], checked.cleaned["end_date"]
    try:
        result = reminders.generate_occurrences(db, start, end, caregiver_id=owner.id)
    except reminders.ReminderError as error:
        banner = f"Nothing was created. {error.message}"
        return _page(
            request, db, owner, start, banner_error=banner, generate_form=checked, status_code=_status_for(error)
        )
    except SQLAlchemyError:
        logger.exception("Creating reminders failed")  # the details go to the server log, not the page
        banner = "Nothing was created: the database could not finish the job. Please try again."
        return _page(request, db, owner, start, banner_error=banner, generate_form=checked, status_code=503)

    # Show the first day of the range that has a reminder, so the new reminders are in view.
    first_day = reminders.first_reminder_date(db, start, end, caregiver_id=owner.id)
    return _page(request, db, owner, first_day or start, generate_form=checked, result=result)


@router.post("/reminders/{occurrence_id}/attempts", response_class=HTMLResponse)
async def add_attempt(
    occurrence_id: int, request: Request, db: Session = Depends(get_db), owner: Caregiver = Depends(require_caregiver)
):
    """Record one SIMULATED call attempt. The backend decides whether it is allowed."""
    occurrence = reminders.get_occurrence(db, occurrence_id, caregiver_id=owner.id)
    if occurrence is None:
        raise HTTPException(status_code=404, detail="Reminder not found")
    day = occurrence.due_date

    form = await request.form()
    checked = reminder_forms.validate_attempt_form(_text_fields(form))
    if not checked.ok:
        banner = "Nothing was saved. " + " ".join(checked.errors.values())
        return _page(request, db, owner, day, banner_error=banner, status_code=422)

    try:
        outcome = reminders.record_attempt(
            db, occurrence_id, checked.cleaned["attempt_no"], checked.cleaned["outcome"], caregiver_id=owner.id
        )
    except reminders.ReminderError as error:
        return _page(
            request, db, owner, day, banner_error=f"Nothing was saved. {error.message}", status_code=_status_for(error)
        )
    except SQLAlchemyError:
        logger.exception("Recording a call attempt failed")
        banner = "Nothing was saved: the database could not finish the job. Please try again."
        return _page(request, db, owner, day, banner_error=banner, status_code=503)

    notice = "attempt_recorded" if outcome.created else "attempt_repeated"
    return RedirectResponse(f"/reminders?date={day.isoformat()}&notice={notice}", status_code=303)

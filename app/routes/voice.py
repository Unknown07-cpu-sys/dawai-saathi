"""The voice phone (hackathon build): the page, the JSON the page talks to, and the activity log.

Pages
    GET  /voice                         the voice phone: pick up a reminder call and talk to it
    GET  /activity                      what the elder reported, call attempts and caregiver notes

JSON (used by app/static/voice.js; you can also try them with curl, see README)
    POST /api/voice/{id}/pickup         the elder picks up -> the spoken reminder
    POST /api/voice/{id}/reply          the elder said something (JSON {"text": "...", "source": "voice"|"text"})
    POST /api/voice/{id}/no-answer      the elder did not pick up (counts as an attempt)
    GET  /api/voice/{id}/state          status, attempts and reports of one reminder
    POST /api/demo/seed                 add the fictional demo elder if the app has no elder yet

As in the other route files, a route only reads the request, asks the service (app/services/voice.py) and
shows the answer. The rules live in the service.

Since R1 every address needs a signed-in caregiver and only reaches that caregiver's own elders: another caregiver's
reminder gives the same 404 as one that does not exist, the "ringing" list never contains another caregiver's elder,
and the activity page shows only your own reports, attempts and notes.
"""

import logging
from dataclasses import asdict
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Caregiver, Elder, Notification
from app.security import require_caregiver
from app.services import demo_data, dialler, ownership, reminders, summary, voice
from app.templating import templates
from app.timeutil import to_ist, today_ist

router = APIRouter()
logger = logging.getLogger(__name__)

_BAD_REQUEST_CODES = {"bad_text", "empty", "too_long"}

REPORT_LABELS = {
    "REPORTED_TAKEN": "Elder reported: taken",
    "REPORTED_NOT_TAKEN": "Elder reported: not taken yet",
    "HELP_REQUESTED": "Elder asked for help",
    "NEEDS_CLARIFICATION": "Answer not clear: asked again",
    "UNCLEAR": "Answer unclear (recorded as unclear)",
}


class ReplyIn(BaseModel):
    text: str = ""
    source: Literal["voice", "text"] = "text"


def _status_for(error: voice.VoiceError) -> int:
    if error.code == "not_found":
        return 404
    return 422 if error.code in _BAD_REQUEST_CODES else 409


def _fail(error: voice.VoiceError):
    raise HTTPException(status_code=_status_for(error), detail={"code": error.code, "message": error.message})


# ---------------------------------------------------------------------------
# JSON for the voice phone
# ---------------------------------------------------------------------------
@router.post("/api/voice/{occurrence_id}/pickup")
def pickup(occurrence_id: int, db: Session = Depends(get_db), owner: Caregiver = Depends(require_caregiver)):
    try:
        return voice.start_call(db, occurrence_id, caregiver_id=owner.id)
    except voice.VoiceError as error:
        _fail(error)


@router.post("/api/voice/{occurrence_id}/reply")
def reply(
    occurrence_id: int, body: ReplyIn, db: Session = Depends(get_db), owner: Caregiver = Depends(require_caregiver)
):
    try:
        turn = voice.handle_reply(db, occurrence_id, body.text, body.source, caregiver_id=owner.id)
    except voice.VoiceError as error:
        _fail(error)
    return asdict(turn)


@router.post("/api/voice/{occurrence_id}/no-answer")
def no_answer(occurrence_id: int, db: Session = Depends(get_db), owner: Caregiver = Depends(require_caregiver)):
    try:
        return voice.record_no_answer(db, occurrence_id, caregiver_id=owner.id)
    except voice.VoiceError as error:
        _fail(error)


@router.get("/api/voice/ringing")
def ringing(db: Session = Depends(get_db), owner: Caregiver = Depends(require_caregiver)):
    """Calls that are ringing right now for THIS caregiver's elders. The voice page asks every few seconds. Read only."""
    return {"enabled": settings.dialler_enabled, "ringing": dialler.ringing_calls(db, caregiver_id=owner.id)}


@router.get("/api/voice/{occurrence_id}/state")
def state(occurrence_id: int, db: Session = Depends(get_db), owner: Caregiver = Depends(require_caregiver)):
    try:
        return voice.occurrence_state(db, occurrence_id, caregiver_id=owner.id)
    except voice.VoiceError as error:
        _fail(error)


@router.post("/api/demo/seed")
def seed(db: Session = Depends(get_db), owner: Caregiver = Depends(require_caregiver)):
    """Add the fictional demo elder for THIS caregiver (once; a second click adds nothing), then today's reminders."""
    added = demo_data.seed_demo_data(db, owner.id)
    created = demo_data.ensure_today(db, owner.id)
    return {"seeded": added, "reminders_created": created}


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
PRACTICE_DAYS = 3  # today plus the next three days; a practice day is a fresh set of reminders for a repeat demo


def _practice_day(day: str | None, today: date) -> date:
    """The date asked for in ?day=YYYY-MM-DD, but only today or up to PRACTICE_DAYS days ahead; otherwise today."""
    try:
        chosen = date.fromisoformat(day) if day else today
    except ValueError:
        return today
    return chosen if today <= chosen <= today + timedelta(days=PRACTICE_DAYS) else today


@router.get("/voice", response_class=HTMLResponse)
def voice_page(
    request: Request,
    day: str | None = Query(None),
    db: Session = Depends(get_db),
    owner: Caregiver = Depends(require_caregiver),
):
    today = today_ist()
    chosen = _practice_day(day, today)
    try:
        demo_data.ensure_day(db, chosen, owner.id)  # the date may have changed since the server started
    except Exception:  # never let a reminder-creation problem hide the page
        db.rollback()
        logger.exception("Could not create the reminders for %s", chosen)
    days = [
        {
            "date": today + timedelta(days=i),
            "label": ("Today" if i == 0 else "Tomorrow" if i == 1 else (today + timedelta(days=i)).strftime("%d %b")),
            "practice": i > 0,
            "selected": today + timedelta(days=i) == chosen,
        }
        for i in range(PRACTICE_DAYS + 1)
    ]
    return templates.TemplateResponse(
        request,
        "voice.html",
        {
            "calls": voice.todays_calls(db, chosen, caregiver_id=owner.id),
            "day": chosen,
            "is_practice": chosen != today,
            "days": days,
            "sarvam_key_set": bool(settings.sarvam_api_key),
            "dialler_enabled": settings.dialler_enabled,
            "ring_seconds": settings.ring_seconds,
            "retry_delay_seconds": settings.retry_delay_seconds,
        },
    )


@router.get("/activity", response_class=HTMLResponse)
def activity_page(
    request: Request,
    day: str | None = Query(None, alias="date"),
    db: Session = Depends(get_db),
    owner: Caregiver = Depends(require_caregiver),
):
    try:
        chosen = date.fromisoformat(day) if day else today_ist()
    except ValueError:
        chosen = today_ist()
    rows = reminders.reminders_for_date(db, chosen, caregiver_id=owner.id)
    entries = []
    for row in rows:
        reports = sorted(row.occurrence.reports, key=lambda r: r.id, reverse=True)
        entries.append(
            {
                "row": row,
                "status_label": reminders.STATUS_LABELS[row.occurrence.status],
                "outcome_labels": reminders.OUTCOME_LABELS,
                "reports": [
                    {
                        "label": REPORT_LABELS.get(r.report_type, r.report_type),
                        "heard_text": r.heard_text,
                        "rule": r.matched_rule,
                        "source": "voice" if r.source == "simulator_voice" else "typed",
                        "time": to_ist(r.created_at).strftime("%H:%M:%S"),
                    }
                    for r in reports
                ],
            }
        )
    notes = db.scalars(
        select(Notification)
        .join(Elder, Elder.id == Notification.elder_id)
        .where(ownership.owned_by(owner.id))  # only notes about this caregiver's own elders
        .order_by(Notification.id.desc())
        .limit(20)
    ).all()
    counts = {}
    for entry in entries:
        key = entry["row"].occurrence.status
        counts[key] = counts.get(key, 0) + 1
    return templates.TemplateResponse(
        request,
        "activity.html",
        {
            "day": chosen,
            "entries": entries,
            "notes": notes,
            "counts": counts,
            "status_labels": reminders.STATUS_LABELS,
            "daily": summary.daily_summary(db, chosen, caregiver_id=owner.id),
        },
    )

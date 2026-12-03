"""The caregiver's daily summary (project brief, feature E).

It is built ONLY from what is already saved: reminder statuses, call attempts and the elder's reports.
It does not read anything new, it does not send anything to anyone, and it never says "verified":
every line says what the elder REPORTED, or that the calls were not answered.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Notification
from app.services import reminders
from app.timeutil import to_ist

# Which report type belongs to which reminder status (used to find "when did the elder say it")
_REPORT_FOR_STATUS = {
    "reported_taken": "REPORTED_TAKEN",
    "reported_not_taken": "REPORTED_NOT_TAKEN",
    "help_requested": "HELP_REQUESTED",
    "unclear": "UNCLEAR",
}

# Short words for the one-line headline, in the order they are shown
_HEADLINE_WORDS = (
    ("reported_taken", "reported taken"),
    ("reported_not_taken", "reported not taken"),
    ("help_requested", "asked for help"),
    ("unclear", "answer unclear"),
    ("no_response", "no response"),
    ("scheduled", "nothing reported yet"),
)


def _describe(row: reminders.ReminderRow) -> str:
    """One plain sentence about one reminder."""
    occurrence = row.occurrence
    status = occurrence.status
    attempts = len(row.attempts)
    if status == "scheduled":
        if attempts == 0:
            return "No call yet. Nothing reported."
        return f"{attempts} call attempt{'s' if attempts != 1 else ''}. Nothing reported yet."
    if status == "no_response":
        return f"Calls not answered ({attempts} attempts). Nothing was reported."
    wanted = _REPORT_FOR_STATUS[status]
    matching = [r for r in occurrence.reports if r.report_type == wanted]
    label = reminders.STATUS_LABELS[status]
    if not matching:
        return f"{label}."
    said = to_ist(max(matching, key=lambda r: r.id).created_at)
    return f"{label} (said at {said.strftime('%H:%M')} IST)."


def daily_summary(db: Session, day: date, *, caregiver_id: int) -> dict:
    """The summary of one Indian date for ONE caregiver's elders: counts, a headline, one line per reminder and
    the caregiver-note count. (The notes are looked up only for those reminders, so they are the caregiver's too.)"""
    rows = reminders.reminders_for_date(db, day, caregiver_id=caregiver_id)
    counts = {key: 0 for key in reminders.STATUS_LABELS}
    items = []
    for row in rows:
        counts[row.occurrence.status] += 1
        items.append(
            {
                "elder": row.elder.name,
                "medicine": row.medicine.name,
                "time": row.occurrence.due_time,
                "status": row.occurrence.status,
                "text": _describe(row),
            }
        )

    ids = [row.occurrence.id for row in rows]
    notes = (
        db.scalars(select(Notification).where(Notification.occurrence_id.in_(ids))).all() if ids else []
    )
    pending = sum(1 for n in notes if n.delivery_status == "pending")

    if rows:
        parts = [f"{counts[key]} {words}" for key, words in _HEADLINE_WORDS if counts[key]]
        headline = f"{len(rows)} reminder{'s' if len(rows) != 1 else ''}: " + ", ".join(parts) + "."
    else:
        headline = "No reminders for this day."

    lines = [f"Dawai Saathi daily summary for {day.strftime('%d %b %Y')} (India time)", headline]
    lines += [f"{i['time']}  {i['elder']} - {i['medicine']}: {i['text']}" for i in items]
    lines.append(f"Caregiver notes: {len(notes)} ({pending} pending).")
    lines.append("Shown on this dashboard only. Nothing has been sent to anyone. Everything above is what the elder reported.")

    return {
        "day": day,
        "total": len(rows),
        "counts": counts,
        "headline": headline,
        "rows": items,
        "notes_count": len(notes),
        "notes_pending": pending,
        "text": "\n".join(lines),
    }

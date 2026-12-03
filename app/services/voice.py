"""The voice conversation with the elder (hackathon build).

One call = one reminder (an "occurrence"). The browser phone does the listening and speaking; this
file does the thinking and the record-keeping:

    start_call()        the elder picks up: record an ANSWERED call attempt, return the spoken reminder
    handle_reply()      the elder said something: classify it, save what they REPORTED, return the reply
    record_no_answer()  the elder did not pick up: record the attempt, alert the caregiver after the 2nd

Rules this file keeps (they come from the project's safety brief):

    * It records what the elder REPORTED. It never says "verified" and never gives medical advice.
    * Only an explicit report is saved as taken / not taken. A bare "haan", a question, a doubt, a
      different medicine or a different day is NEVER saved as taken (the classifier decides, rule by rule).
    * A question such as "Maine BP wali goli li kya?" is answered from the saved records and writes nothing.
    * A repeat request ("Dobara batao") is answered by saying the reminder again and is not saved.
    * Help is saved, shown to the caregiver on the dashboard as PENDING, and never described as "contacted".
    * Audio is never stored; only the words that were recognised (heard_text).
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CallAttempt, ElderReport, Notification, ReminderOccurrence
from app.services import ownership, reminders
from app.services.intent import classify, get_lexicon, phrase_tokens, prepare
from app.services.reply_text import get_reply_text
from app.timeutil import to_ist, utcnow

MAX_TEXT_LENGTH = 500

# What the classifier decided -> what is written in the database
REPORT_TYPE_FOR_LABEL = {
    "reported_taken": "REPORTED_TAKEN",
    "reported_not_taken": "REPORTED_NOT_TAKEN",
    "help_requested": "HELP_REQUESTED",
}
STATUS_FOR_REPORT_TYPE = {
    "REPORTED_TAKEN": "reported_taken",
    "REPORTED_NOT_TAKEN": "reported_not_taken",
    "HELP_REQUESTED": "help_requested",
    "UNCLEAR": "unclear",
    "NEEDS_CLARIFICATION": None,  # asking again does not change where the reminder stands
}
SOURCE_FOR_INPUT = {"voice": "simulator_voice", "text": "simulator_text"}


class VoiceError(Exception):
    """A request the voice flow refuses (nothing was saved). `code` is for programs, `message` for people."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class VoiceTurn:
    """The answer to one thing the elder said."""

    label: str  # what the classifier decided: reported_taken, unclear, ...
    rule_id: str  # which of the ten rules decided it, e.g. "R8_taken"
    situation: str  # which reply was chosen: reported_taken, needs_clarification, history, ...
    reply: str  # the Hindi sentence to speak and show
    saved: bool  # True when a row was written to elder_reports
    report_type: str | None
    occurrence_status: str
    keep_listening: bool  # True when the phone should listen for another answer
    notification_created: bool = False


# ---------------------------------------------------------------------------
# Spoken text (Hindi, Devanagari; the medicine name is spoken exactly as the caregiver typed it)
# ---------------------------------------------------------------------------
def clock_phrase(hour: int, minute: int) -> str:
    """08:00 -> 'सुबह 8:00 बजे', 14:00 -> 'दोपहर 2:00 बजे'."""
    if 5 <= hour < 12:
        period = "सुबह"
    elif 12 <= hour < 16:
        period = "दोपहर"
    elif 16 <= hour < 19:
        period = "शाम"
    else:
        period = "रात"
    return f"{period} {hour % 12 or 12}:{minute:02d} बजे"


def _due_phrase(due_time: str) -> str:
    hour, minute = due_time.split(":")
    return clock_phrase(int(hour), int(minute))


def reminder_greeting(occurrence: ReminderOccurrence) -> str:
    """The reminder the phone speaks. A caregiver-approved instruction (if any) is added word for word."""
    medicine = occurrence.schedule_item.medicine
    elder = medicine.elder
    text = (
        f"नमस्ते {elder.address_as}। {_due_phrase(occurrence.due_time)} की {medicine.spoken_name} "
        f"लेने का समय हो गया है। {get_reply_text('hi', 'needs_clarification')}"
    )
    if medicine.instruction_text:
        text += f" {medicine.instruction_text}"
    return text


# ---------------------------------------------------------------------------
# Loading and checking
# ---------------------------------------------------------------------------
def _load(db: Session, occurrence_id: int, caregiver_id: int | None = None) -> ReminderOccurrence:
    """The reminder. With `caregiver_id` (the web pages always pass it) only if its elder belongs to that caregiver.
    Without it (the automatic dialler) any reminder whose elder HAS an owner. A foreign reminder, a missing one and
    one of an unowned elder all give the same "not_found"."""
    if caregiver_id is None:
        occurrence = db.get(ReminderOccurrence, occurrence_id)
        if occurrence is not None and occurrence.schedule_item.medicine.elder.caregiver_id is None:
            occurrence = None
    else:
        occurrence = ownership.get_owned_occurrence(db, occurrence_id, caregiver_id)
    if occurrence is None:
        raise VoiceError("not_found", "That reminder does not exist.")
    item = occurrence.schedule_item
    if not (item.active and item.verified):
        raise VoiceError("not_eligible", "This schedule is not active and verified, so it is not used.")
    if not item.medicine.elder.consent_given:
        raise VoiceError("no_consent", "This elder has not given consent for the demonstration.")
    return occurrence


def _answered_attempt(occurrence: ReminderOccurrence) -> CallAttempt | None:
    answered = [a for a in occurrence.attempts if a.outcome == "answered"]
    return max(answered, key=lambda a: a.attempt_no) if answered else None


def _clean_text(text) -> str:
    if not isinstance(text, str):
        raise VoiceError("bad_text", "Nothing was heard.")
    text = " ".join(text.split())
    if not text:
        raise VoiceError("empty", "Nothing was heard. Please say it again.")
    if len(text) > MAX_TEXT_LENGTH:
        raise VoiceError("too_long", f"That was too long. Please keep it under {MAX_TEXT_LENGTH} characters.")
    return text


# ---------------------------------------------------------------------------
# 1. The elder picks up
# ---------------------------------------------------------------------------
def start_call(db: Session, occurrence_id: int, now=None, *, caregiver_id: int | None = None) -> dict:
    """Record an ANSWERED call attempt (once) and return the spoken reminder."""
    occurrence = _load(db, occurrence_id, caregiver_id)
    if _answered_attempt(occurrence) is None:
        attempts = sorted(occurrence.attempts, key=lambda a: a.attempt_no)
        next_no, note = reminders.next_attempt_for(occurrence, attempts)
        if next_no is None:
            raise VoiceError("no_attempt_left", note)
        try:
            reminders.record_attempt(db, occurrence.id, next_no, "answered", now=now, caregiver_id=caregiver_id)
        except reminders.ReminderError as error:
            raise VoiceError(error.code, error.message) from error
        db.refresh(occurrence)
    return {
        "greeting": reminder_greeting(occurrence),
        "status": occurrence.status,
        "attempts": len(occurrence.attempts),
    }


# ---------------------------------------------------------------------------
# 2. The elder did not pick up
# ---------------------------------------------------------------------------
def record_no_answer(db: Session, occurrence_id: int, now=None, *, caregiver_id: int | None = None) -> dict:
    """Record an unanswered attempt. After the second one the reminder becomes 'no_response' and the caregiver
    gets ONE dashboard note (pending). A missed call is never a report and never 'not taken'."""
    occurrence = _load(db, occurrence_id, caregiver_id)
    attempts = sorted(occurrence.attempts, key=lambda a: a.attempt_no)
    next_no, note = reminders.next_attempt_for(occurrence, attempts)
    if next_no is None:
        raise VoiceError("no_attempt_left", note)
    try:
        result = reminders.record_attempt(db, occurrence.id, next_no, "no_answer", now=now, caregiver_id=caregiver_id)
    except reminders.ReminderError as error:
        raise VoiceError(error.code, error.message) from error

    notified = False
    if result.occurrence_status == "no_response":
        medicine = occurrence.schedule_item.medicine
        notified = _add_notification(
            db,
            Notification(
                elder_id=medicine.elder.id,
                occurrence_id=occurrence.id,
                kind="NO_RESPONSE",
                message=(
                    f"{medicine.elder.name} did not answer both call attempts for {medicine.name} "
                    f"({occurrence.due_time} IST). Nothing was reported. This is a dashboard note only."
                ),
                dedupe_key=f"no_response:occurrence:{occurrence.id}",
            ),
        )
        db.commit()
    return {"attempt_no": next_no, "status": occurrence.status, "caregiver_note_created": notified}


# ---------------------------------------------------------------------------
# 3. The elder said something
# ---------------------------------------------------------------------------
def handle_reply(
    db: Session, occurrence_id: int, text, source: str = "text", *, caregiver_id: int | None = None
) -> VoiceTurn:
    occurrence = _load(db, occurrence_id, caregiver_id)
    attempt = _answered_attempt(occurrence)
    if attempt is None:
        raise VoiceError("no_answered_call", "Please pick up the call first.")
    heard = _clean_text(text)
    medicine = occurrence.schedule_item.medicine

    decision = classify(heard, medicine.spoken_name)
    label, rule = decision.label, decision.rule_id

    # A repeat request: say the reminder again, save nothing.
    if label == "repeat_request":
        return _turn(decision, "repeat_request", reminder_greeting(occurrence), occurrence, keep=True)

    # A question ("Maine BP wali goli li kya?"): answer from the saved records, save nothing.
    if label == "unknown" and rule == "R2_question":
        reply, keep = history_answer(db, occurrence, heard)
        return _turn(decision, "history", reply, occurrence, keep=keep)

    if label in REPORT_TYPE_FOR_LABEL:
        report_type = REPORT_TYPE_FOR_LABEL[label]
        situation = label
    else:
        # unclear, or nothing recognised: ask once more; if the answer is still unclear, record "unclear".
        reports = sorted(occurrence.reports, key=lambda r: r.id)
        asked_before = bool(reports) and reports[-1].report_type == "NEEDS_CLARIFICATION"
        report_type = "UNCLEAR" if asked_before else "NEEDS_CLARIFICATION"
        situation = "unclear" if asked_before else "needs_clarification"

    notification = None
    if report_type == "HELP_REQUESTED":
        elder = medicine.elder
        notification = Notification(
            elder_id=elder.id,
            occurrence_id=occurrence.id,
            kind="HELP_REQUESTED",
            message=(
                f"{elder.name} asked for help during the {medicine.name} reminder ({occurrence.due_time} IST). "
                f'Heard: "{heard[:150]}". This is a dashboard note only; nobody has been contacted. '
                "If it is an emergency, call 112."
            ),
            dedupe_key=f"help_requested:occurrence:{occurrence.id}",
        )

    moment = utcnow()
    try:
        db.add(
            ElderReport(
                occurrence_id=occurrence.id,
                call_attempt_id=attempt.id,
                report_type=report_type,
                heard_text=heard,
                matched_rule=rule,
                source=SOURCE_FOR_INPUT.get(source, "simulator_text"),
                created_at=moment,
            )
        )
        new_status = STATUS_FOR_REPORT_TYPE[report_type]
        if new_status is not None:
            occurrence.status = new_status
            occurrence.status_updated_at = moment
        created = _add_notification(db, notification) if notification is not None else False
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _turn(
        decision,
        situation,
        get_reply_text("hi", situation),
        occurrence,
        keep=situation == "needs_clarification",
        saved=True,
        report_type=report_type,
        notification_created=created,
    )


def _turn(decision, situation, reply, occurrence, *, keep, saved=False, report_type=None, notification_created=False):
    return VoiceTurn(
        label=decision.label,
        rule_id=decision.rule_id,
        situation=situation,
        reply=reply,
        saved=saved,
        report_type=report_type,
        occurrence_status=occurrence.status,
        keep_listening=keep,
        notification_created=notification_created,
    )


def _add_notification(db: Session, notification: Notification) -> bool:
    """Add a caregiver note unless one with the same dedupe_key already exists. Returns True if it was added."""
    exists = db.scalar(select(Notification.id).where(Notification.dedupe_key == notification.dedupe_key))
    if exists is not None:
        return False
    db.add(notification)
    return True


# ---------------------------------------------------------------------------
# 4. "Did I take it?" - answered from the records, writes nothing
# ---------------------------------------------------------------------------
def history_answer(db: Session, occurrence: ReminderOccurrence, text: str) -> tuple[str, bool]:
    """Say what the elder REPORTED today. Returns (sentence, keep_listening). Never saves, never marks anything taken."""
    elder = occurrence.schedule_item.medicine.elder
    # Only the reminders of this elder's own caregiver are looked at (the occurrence was already checked as owned).
    rows = [
        r
        for r in reminders.reminders_for_date(db, occurrence.due_date, caregiver_id=elder.caregiver_id)
        if r.elder.id == elder.id
    ]

    # Which medicine did they ask about? Match the caregiver's name for it ("BP wali dawa" -> "bp").
    lexicon_ = get_lexicon()
    generic = lexicon_.qualifiers.words | lexicon_.medicine_words.words
    asked = set(prepare(text).whole_tokens)
    chosen = [
        row for row in rows if {w for w in phrase_tokens(row.medicine.spoken_name) if w not in generic} & asked
    ]
    if not chosen:  # no medicine named: talk about the one on this call
        chosen = [row for row in rows if row.occurrence.id == occurrence.id]

    sentences, any_report = [], False
    for row in chosen:
        latest = _latest_answer(row.occurrence)
        when = _due_phrase(row.occurrence.due_time)
        name = row.medicine.spoken_name
        if latest is None:
            sentences.append(f"आज {when} की {name} के बारे में मेरे पास आपका कोई जवाब दर्ज नहीं है।")
            continue
        any_report = True
        said = to_ist(latest.created_at)
        told = clock_phrase(said.hour, said.minute)
        outcome = "आपने ले ली है" if latest.report_type == "REPORTED_TAKEN" else "अभी नहीं ली है"
        sentences.append(f"आज {when} की {name} के बारे में आपने {told} बताया था कि {outcome}।")

    reply = " ".join(sentences)
    if any_report:
        reply += " यह सिर्फ़ आपकी बताई हुई बात का रिकॉर्ड है।"
    # Ask "did you take it?" only when the question was about THIS call's medicine and nothing is saved yet.
    # (If they asked about another medicine, asking again could be answered for the wrong one.)
    if len(chosen) == 1 and chosen[0].occurrence.id == occurrence.id and _latest_answer(occurrence) is None:
        reply += f" {get_reply_text('hi', 'needs_clarification')}"
        return reply, True
    return reply, False


def _latest_answer(occurrence: ReminderOccurrence) -> ElderReport | None:
    answers = [r for r in occurrence.reports if r.report_type in ("REPORTED_TAKEN", "REPORTED_NOT_TAKEN")]
    return max(answers, key=lambda r: r.id) if answers else None


# ---------------------------------------------------------------------------
# 5. What the pages show
# ---------------------------------------------------------------------------
def occurrence_state(db: Session, occurrence_id: int, *, caregiver_id: int) -> dict:
    occurrence = ownership.get_owned_occurrence(db, occurrence_id, caregiver_id)
    if occurrence is None:
        raise VoiceError("not_found", "That reminder does not exist.")
    reports = sorted(occurrence.reports, key=lambda r: r.id, reverse=True)
    return {
        "status": occurrence.status,
        "status_label": reminders.STATUS_LABELS[occurrence.status],
        "attempts": [
            {"attempt_no": a.attempt_no, "outcome": reminders.OUTCOME_LABELS.get(a.outcome or "", "In progress")}
            for a in sorted(occurrence.attempts, key=lambda a: a.attempt_no)
        ],
        "reports": [
            {
                "report_type": r.report_type,
                "heard_text": r.heard_text,
                "rule": r.matched_rule,
                "source": r.source,
                "time": to_ist(r.created_at).strftime("%H:%M:%S"),
            }
            for r in reports
        ],
    }


def todays_calls(db: Session, day=None, *, caregiver_id: int) -> list[dict]:
    """The reminders the voice phone may ring for on one Indian date (default: today), for ONE caregiver's elders.

    Only active + verified schedule items of elders who gave consent are listed. Each entry is plain data
    (no database objects) so a page can show it directly."""
    from app.timeutil import today_ist

    rows = reminders.reminders_for_date(db, day or today_ist(), caregiver_id=caregiver_id)
    calls = []
    for row in rows:
        item = row.occurrence.schedule_item
        if not (item.active and item.verified and row.elder.consent_given):
            continue
        calls.append(
            {
                "id": row.occurrence.id,
                "elder": row.elder.name,
                "address_as": row.elder.address_as,
                "medicine": row.medicine.name,
                "spoken_name": row.medicine.spoken_name,
                "due_time": row.occurrence.due_time,
                "when": _due_phrase(row.occurrence.due_time),
                "status": row.occurrence.status,
                "status_label": reminders.STATUS_LABELS[row.occurrence.status],
                "attempts": len(row.attempts),
                "can_ring": row.occurrence.status == "scheduled",
            }
        )
    return calls

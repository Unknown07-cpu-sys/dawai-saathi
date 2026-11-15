"""Validation for the two reminder forms: "create reminders" and "record a simulated attempt".

Like app/services/forms.py these are plain functions: text in, a FormResult out. They know nothing
about the web or the database. The browser's own date picker is only a convenience; THIS code is
the real check and runs on the server for every submission.

One thing is left out ON PURPOSE: the attempt form does not refuse "attempt 3". It only checks that
the number is a whole number. The limit of two attempts is enforced by the backend service
(app/services/reminders.py), so it holds even if someone sends a request that no form would send.
"""

import re
from collections.abc import Mapping
from datetime import date

from app.models import CALL_OUTCOMES
from app.services.forms import FormResult
from app.services.reminders import MAX_RANGE_DAYS

# The page only accepts dates close to today. This is a typo guard (typing 2062 for 2026 would
# create reminders that cannot be deleted in this milestone). The service itself has no such limit.
PAST_DAYS_ALLOWED = 30
FUTURE_DAYS_ALLOWED = 60

# Exactly YYYY-MM-DD. date.fromisoformat alone would also accept other spellings such as 20261112.
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_WHOLE_NUMBER = re.compile(r"[0-9]{1,3}")


def _typed(data: Mapping, name: str) -> str:
    """The text of one field without spaces at either end ("" if it is missing)."""
    value = data.get(name, "")
    return value.strip() if isinstance(value, str) else ""


def parse_iso_date(text) -> date | None:
    """"2026-11-12" as a date, or None if it is not exactly that shape or not a real date."""
    if not isinstance(text, str) or not _ISO_DATE.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:  # for example 2026-02-30
        return None


def allowed_window(today: date) -> tuple[date, date]:
    """The first and last date the page accepts."""
    return (
        date.fromordinal(today.toordinal() - PAST_DAYS_ALLOWED),
        date.fromordinal(today.toordinal() + FUTURE_DAYS_ALLOWED),
    )


def validate_generate_form(data: Mapping, today: date) -> FormResult:
    """Check the "create reminders" form. `today` is today's date in India."""
    errors: dict = {}
    start_typed = _typed(data, "start_date")
    end_typed = _typed(data, "end_date")
    first_ok, last_ok = allowed_window(today)

    start = end = None
    for name, label, typed in (("start_date", "Start date", start_typed), ("end_date", "End date", end_typed)):
        if not typed:
            errors[name] = f"{label} is required."
            continue
        parsed = parse_iso_date(typed)
        if parsed is None:
            errors[name] = f"{label} must be a real date written like 2026-11-12."
        elif not first_ok <= parsed <= last_ok:
            errors[name] = f"{label} must be between {first_ok.isoformat()} and {last_ok.isoformat()}."
        elif name == "start_date":
            start = parsed
        else:
            end = parsed

    if start and end:
        if end < start:
            errors["end_date"] = "The end date cannot be before the start date."
        elif (end - start).days + 1 > MAX_RANGE_DAYS:
            errors["end_date"] = f"Choose at most {MAX_RANGE_DAYS} days at a time."

    values = {"start_date": start_typed, "end_date": end_typed}
    cleaned = {} if errors else {"start_date": start, "end_date": end}
    return FormResult(values=values, cleaned=cleaned, errors=errors)


def validate_attempt_form(data: Mapping) -> FormResult:
    """Check the "record a simulated attempt" form: a whole number and one of the three outcomes."""
    errors: dict = {}

    number_typed = _typed(data, "attempt_no")
    attempt_no = None
    if not _WHOLE_NUMBER.fullmatch(number_typed):
        errors["attempt_no"] = "The attempt number must be a whole number."
    else:
        attempt_no = int(number_typed)  # 0 or 3 are NOT refused here: the service decides

    outcome = _typed(data, "outcome")
    if outcome not in CALL_OUTCOMES:
        errors["outcome"] = "Choose what happened to the call."

    values = {"attempt_no": number_typed, "outcome": outcome}
    cleaned = {} if errors else {"attempt_no": attempt_no, "outcome": outcome}
    return FormResult(values=values, cleaned=cleaned, errors=errors)

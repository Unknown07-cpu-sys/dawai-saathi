"""Milestone 3 tests, part 3: the Reminders page and its three web addresses.

The page is the manual way to create reminders and to record simulated attempts. These tests use
the dashboard forms from Milestone 2 to build the data (like a person would), then use the new page.
The most important checks here are that the backend itself refuses a third attempt (a request that
no button sends), that repeated requests change nothing, and that nothing typed can break the page.
"""

import html
import re
from datetime import date, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

import app.timeutil as timeutil
from app.db import get_db, init_db, make_engine
from app.main import app
from app.models import CallAttempt, ReminderOccurrence
from app.services import reminder_forms, reminders
from helpers_auth import DEFAULT_CAREGIVER_ID, ensure_caregiver, signed_in_client
from helpers_reminders import FIXED_NOW, THU, count_rows, make_elder, make_item, make_medicine, make_occurrence, make_world

ALL_DAYS = ["0", "1", "2", "3", "4", "5", "6"]


@pytest.fixture
def today_is_thursday_12_november(monkeypatch):
    """Freeze the clock at 10:00 in India (04:30 UTC) on Thursday 12 November 2026."""
    monkeypatch.setattr(timeutil, "utcnow", lambda: datetime(2026, 11, 12, 4, 30, 0))


def seen(response) -> str:
    return html.unescape(response.text)


def alerts(response) -> list[str]:
    return re.findall(r'role="alert">([^<]*)<', seen(response))


def numbers(response) -> dict:
    page = seen(response)
    return {
        key: int(re.search(rf'id="result-{key}">(\d+)<', page).group(1))
        for key in ("created", "existed", "duplicates", "ignored")
    }


# ---- building data through the Milestone 2 forms, like a person would ----


def add_elder_by_form(client, name="Demo Dadaji", phone="+910000000001") -> int:
    response = client.post(
        "/elders",
        data={"name": name, "address_as": "Dadaji", "phone": phone, "language": "hi",
              "caregiver_name": "Demo Caregiver", "consent": "on"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    return int(response.headers["location"].split("/elders/")[1].split("?")[0])


def add_medicine_by_form(client, elder_id, name="Demo BP tablet", spoken="BP wali dawa") -> None:
    response = client.post(
        f"/elders/{elder_id}/medicines", data={"name": name, "spoken_name": spoken}, follow_redirects=False
    )
    assert response.status_code == 303, response.text


def add_schedule_by_form(client, elder_id, medicine_id=1, time_of_day="08:30", days=ALL_DAYS, verified=True) -> None:
    data = {"medicine_id": str(medicine_id), "time_of_day": time_of_day, "repeat_days": days}
    if verified:
        data.update(verified="on", verified_by="Demo Caregiver")
    response = client.post(f"/elders/{elder_id}/schedule-items", data=data, follow_redirects=False)
    assert response.status_code == 303, response.text


def one_elder_with_schedule(client, **schedule) -> int:
    elder_id = add_elder_by_form(client)
    add_medicine_by_form(client, elder_id)
    add_schedule_by_form(client, elder_id, **schedule)
    return elder_id


def generate_by_page(client, start="2026-11-12", end=None):
    return client.post("/reminders/generate", data={"start_date": start, "end_date": end or start})


# ---------------------------------------------------------------------------
# The page itself
# ---------------------------------------------------------------------------


def test_the_reminders_page_opens_and_is_in_the_menu(client, today_is_thursday_12_november):
    page = client.get("/reminders")
    assert page.status_code == 200
    assert 'href="/reminders"' in page.text  # the menu link, on every page
    assert 'href="/reminders"' in client.get("/").text
    assert "Thursday 12 Nov 2026" in page.text
    assert "No reminders for this day" in page.text
    assert "does not verify that any medicine was taken" in page.text  # the safety notice is on this page too


def test_the_date_boxes_start_on_todays_indian_date(client, today_is_thursday_12_november):
    page = client.get("/reminders").text
    assert page.count('value="2026-11-12"') >= 2  # start, end (and the day picker)


@pytest.mark.parametrize(
    "utc_clock, expected",
    [
        (datetime(2026, 11, 11, 18, 29, 0), "Wednesday 11 Nov 2026"),  # not yet midnight in India
        (datetime(2026, 11, 11, 18, 31, 0), "Thursday 12 Nov 2026"),  # already past midnight in India
    ],
)
def test_the_page_uses_the_indian_date_not_the_utc_date(client, monkeypatch, utc_clock, expected):
    monkeypatch.setattr(timeutil, "utcnow", lambda: utc_clock)
    assert expected in client.get("/reminders").text


def test_opening_the_page_creates_nothing(client, db, today_is_thursday_12_november):
    make_world(db, repeat_days="3")
    for _ in range(3):
        client.get("/reminders")
        client.get("/reminders?date=2026-11-12")
    assert count_rows(db, ReminderOccurrence) == 0


@pytest.mark.parametrize("wrong", ["2026-02-30", "12/11/2026", "20261112", "abc", "2026-13-01", "2026-1-5", ""])
def test_a_wrong_date_in_the_address_shows_today_with_a_message(client, today_is_thursday_12_november, wrong):
    response = client.get("/reminders", params={"date": wrong})
    assert response.status_code == 422
    assert "That date is not valid" in response.text
    assert "Thursday 12 Nov 2026" in response.text


def test_an_unknown_notice_code_shows_nothing(client, today_is_thursday_12_november):
    page = client.get("/reminders?notice=<script>alert(1)</script>")
    assert "<script>alert(1)</script>" not in page.text
    assert 'class="notice"' not in page.text


# ---------------------------------------------------------------------------
# Creating reminders from the page
# ---------------------------------------------------------------------------


def test_creating_reminders_shows_what_was_made(client, db, today_is_thursday_12_november):
    one_elder_with_schedule(client)
    response = generate_by_page(client, "2026-11-12", "2026-11-14")

    assert response.status_code == 200
    assert numbers(response) == {"created": 3, "existed": 0, "duplicates": 0, "ignored": 0}
    assert count_rows(db, ReminderOccurrence) == 3
    page = seen(response)
    assert "Thursday 12 Nov 2026" in page and "08:30" in page
    assert "Demo Dadaji" in page and "BP wali dawa" in page
    assert "Scheduled, nothing reported yet" in page


def test_creating_the_same_reminders_again_changes_nothing(client, db, today_is_thursday_12_november):
    one_elder_with_schedule(client)
    generate_by_page(client, "2026-11-12", "2026-11-14")
    again = generate_by_page(client, "2026-11-12", "2026-11-14")
    assert numbers(again) == {"created": 0, "existed": 3, "duplicates": 0, "ignored": 0}
    assert count_rows(db, ReminderOccurrence) == 3


def test_an_unverified_schedule_is_ignored_by_the_page(client, db, today_is_thursday_12_november):
    one_elder_with_schedule(client, verified=False)
    response = generate_by_page(client)
    assert numbers(response) == {"created": 0, "existed": 0, "duplicates": 0, "ignored": 1}
    assert count_rows(db, ReminderOccurrence) == 0
    assert "No reminders for this day" in response.text


def test_a_schedule_typed_twice_through_the_forms_gives_one_reminder(client, db, today_is_thursday_12_november):
    elder_id = one_elder_with_schedule(client)
    add_schedule_by_form(client, elder_id)  # exactly the same entry again
    response = generate_by_page(client, "2026-11-12", "2026-11-14")
    assert numbers(response)["created"] == 3
    assert numbers(response)["duplicates"] == 3
    assert count_rows(db, ReminderOccurrence) == 3


def test_after_creating_the_page_shows_the_first_day_that_has_a_reminder(client, today_is_thursday_12_november):
    one_elder_with_schedule(client, days=["3"])  # Thursdays only
    response = generate_by_page(client, "2026-11-09", "2026-11-15")  # Monday to Sunday
    assert "Reminders for Thursday 12 Nov 2026" in response.text


def test_the_reminders_of_another_day_are_not_listed(client, today_is_thursday_12_november):
    one_elder_with_schedule(client, days=["3"])
    generate_by_page(client)
    assert "No reminders for this day" in client.get("/reminders?date=2026-11-13").text
    assert "08:30" in client.get("/reminders?date=2026-11-12").text


def test_the_reminders_of_a_day_are_listed_earliest_first(client, db, today_is_thursday_12_november):
    elder = make_elder(db)
    for clock in ("20:00", "07:15", "13:45"):
        make_item(db, make_medicine(db, elder, name=f"Demo tablet {clock}"), clock, "3")
    page = generate_by_page(client).text
    assert page.index("07:15") < page.index("13:45") < page.index("20:00")


@pytest.mark.parametrize(
    "start, end",
    [
        ("", ""),
        ("2026-11-12", ""),
        ("", "2026-11-12"),
        ("12/11/2026", "2026-11-12"),
        ("2026-11-12", "13-11-2026"),
        ("2026-13-01", "2026-13-02"),
        ("2026-02-30", "2026-03-01"),
        ("20261112", "20261113"),
        ("2026-11-12", "2026-11-11"),  # end before start
        ("2026-11-12", "2026-12-13"),  # 32 days
        ("2026-10-12", "2026-10-12"),  # 31 days in the past: outside the window
        ("2027-01-12", "2027-01-12"),  # 61 days ahead: outside the window
        ("2062-11-12", "2062-11-12"),  # a typo for 2026
    ],
)
def test_wrong_dates_are_refused_and_nothing_is_created(client, db, today_is_thursday_12_november, start, end):
    make_world(db, repeat_days="0,1,2,3,4,5,6")
    response = client.post("/reminders/generate", data={"start_date": start, "end_date": end})
    assert response.status_code == 422
    assert "Nothing was created" in response.text
    assert count_rows(db, ReminderOccurrence) == 0


@pytest.mark.parametrize(
    "start, end",
    [
        ("2026-10-13", "2026-10-13"),  # exactly 30 days ago: the first allowed day
        ("2027-01-11", "2027-01-11"),  # exactly 60 days ahead: the last allowed day
        ("2026-11-12", "2026-12-12"),  # exactly 31 days
        (" 2026-11-12 ", " 2026-11-12 "),  # spaces around the dates are removed
    ],
)
def test_dates_at_the_edge_of_the_allowed_window_are_accepted(client, db, today_is_thursday_12_november, start, end):
    make_world(db, repeat_days="0,1,2,3,4,5,6")
    assert client.post("/reminders/generate", data={"start_date": start, "end_date": end}).status_code == 200
    assert count_rows(db, ReminderOccurrence) >= 1


def test_a_refused_form_keeps_what_was_typed(client, today_is_thursday_12_november):
    response = client.post("/reminders/generate", data={"start_date": "2026-11-12", "end_date": "nonsense"})
    assert response.status_code == 422
    assert 'value="nonsense"' in response.text
    assert "must be a real date" in response.text


def test_a_database_problem_while_creating_shows_a_friendly_page_and_saves_nothing(
    client, db, today_is_thursday_12_november, monkeypatch
):
    make_world(db, repeat_days="3")

    def broken(*args, **kwargs):
        raise OperationalError("INSERT ...", {}, Exception("database is locked"))

    monkeypatch.setattr(reminders, "generate_occurrences", broken)
    response = generate_by_page(client)

    assert response.status_code == 503
    assert "Nothing was created" in response.text
    assert "locked" not in response.text and "Traceback" not in response.text  # no technical details
    assert count_rows(db, ReminderOccurrence) == 0


# ---------------------------------------------------------------------------
# Recording attempts from the page
# ---------------------------------------------------------------------------


def first_reminder_id(db) -> int:
    db.expire_all()
    return db.scalars(select(ReminderOccurrence.id).order_by(ReminderOccurrence.id)).first()


def record_by_page(client, occurrence_id, attempt_no, outcome="no_answer"):
    return client.post(
        f"/reminders/{occurrence_id}/attempts",
        data={"attempt_no": str(attempt_no), "outcome": outcome},
        follow_redirects=False,
    )


def test_the_whole_flow_first_attempt_retry_no_response_and_a_refused_third(
    client, db, today_is_thursday_12_november
):
    one_elder_with_schedule(client)
    generate_by_page(client)
    reminder_id = first_reminder_id(db)

    # Attempt 1
    first = record_by_page(client, reminder_id, 1)
    assert first.status_code == 303
    assert first.headers["location"] == "/reminders?date=2026-11-12&notice=attempt_recorded"
    page = seen(client.get(first.headers["location"]))
    assert "Simulated attempt recorded. No real call was made." in page
    assert "Attempt 1:" in page and "No answer" in page
    assert "Attempt 2 of 2" in page  # the form for the retry is offered

    # Attempt 2 (the retry): two calls that did not get through
    second = record_by_page(client, reminder_id, 2)
    assert second.status_code == 303
    page = seen(client.get(second.headers["location"]))
    assert "No response (calls not answered)" in page
    assert "Both call attempts have been used." in page
    assert "Attempt 3" not in page  # no form for a third attempt

    # Attempt 3 sent straight to the backend, as no button would: refused
    third = record_by_page(client, reminder_id, 3)
    assert third.status_code == 409
    assert "Nothing was saved" in third.text and "at most 2 call attempts" in third.text
    assert count_rows(db, CallAttempt) == 2


@pytest.mark.parametrize("number, code", [("3", 409), ("4", 409), ("999", 409), ("0", 422), ("-1", 422), ("abc", 422), ("", 422), ("1.5", 422)])
def test_the_backend_refuses_attempt_numbers_that_no_button_sends(client, db, today_is_thursday_12_november, number, code):
    one_elder_with_schedule(client)
    generate_by_page(client)
    response = record_by_page(client, first_reminder_id(db), number)
    assert response.status_code == code
    assert "Nothing was saved" in response.text
    assert count_rows(db, CallAttempt) == 0


def test_the_third_attempt_is_refused_even_when_the_page_never_offered_it(client, db, today_is_thursday_12_november):
    """Records made without the page (for example by code) still meet the same backend rule."""
    _, _, item = make_world(db, repeat_days="3")
    reminder = make_occurrence(db, item, THU)
    reminders.record_attempt(db, reminder.id, 1, "no_answer")
    reminders.record_attempt(db, reminder.id, 2, "answered")
    response = record_by_page(client, reminder.id, 3, "no_answer")
    assert response.status_code == 409
    assert count_rows(db, CallAttempt) == 2


def test_pressing_record_twice_saves_one_attempt(client, db, today_is_thursday_12_november):
    one_elder_with_schedule(client)
    generate_by_page(client)
    reminder_id = first_reminder_id(db)

    first = record_by_page(client, reminder_id, 1)
    second = record_by_page(client, reminder_id, 1)  # a double click, or the browser re-sent the form

    assert first.headers["location"].endswith("notice=attempt_recorded")
    assert second.status_code == 303 and second.headers["location"].endswith("notice=attempt_repeated")
    assert "already recorded" in client.get(second.headers["location"]).text
    assert count_rows(db, CallAttempt) == 1


def test_the_same_attempt_with_another_outcome_is_refused_by_the_page(client, db, today_is_thursday_12_november):
    one_elder_with_schedule(client)
    generate_by_page(client)
    reminder_id = first_reminder_id(db)
    record_by_page(client, reminder_id, 1, "no_answer")
    response = record_by_page(client, reminder_id, 1, "answered")
    assert response.status_code == 409
    assert "was not changed" in seen(response) or "It was not changed" in seen(response)
    assert db.scalars(select(CallAttempt.outcome)).all() == ["no_answer"]


def test_a_retry_is_not_offered_after_an_answered_call(client, db, today_is_thursday_12_november):
    one_elder_with_schedule(client)
    generate_by_page(client)
    reminder_id = first_reminder_id(db)
    record_by_page(client, reminder_id, 1, "answered")
    page = seen(client.get("/reminders?date=2026-11-12"))
    assert "a retry is only for calls that were not answered" in page
    assert "Attempt 2 of 2" not in page
    assert record_by_page(client, reminder_id, 2, "no_answer").status_code == 409


@pytest.mark.parametrize("outcome", ["", "taken", "reported_taken", "ANSWERED"])
def test_a_bad_outcome_is_refused_and_nothing_is_saved(client, db, today_is_thursday_12_november, outcome):
    one_elder_with_schedule(client)
    generate_by_page(client)
    response = record_by_page(client, first_reminder_id(db), 1, outcome)
    assert response.status_code == 422
    assert count_rows(db, CallAttempt) == 0


def test_the_attempt_form_never_preselects_an_outcome(client, db, today_is_thursday_12_november):
    """A careless click must not record that an elder answered. The person has to choose."""
    one_elder_with_schedule(client)
    generate_by_page(client)
    form = seen(client.get("/reminders?date=2026-11-12")).split('class="attempt-form"')[1].split("</form>")[0]
    assert '<option value="">Choose...</option>' in form
    assert "selected" not in form
    assert form.index('value="">Choose...') < form.index('value="answered"')  # the empty choice comes first


def test_a_missing_outcome_field_is_refused(client, db, today_is_thursday_12_november):
    one_elder_with_schedule(client)
    generate_by_page(client)
    response = client.post(f"/reminders/{first_reminder_id(db)}/attempts", data={"attempt_no": "1"})
    assert response.status_code == 422
    assert count_rows(db, CallAttempt) == 0


def test_an_unknown_reminder_gives_a_plain_not_found(client, db):
    response = client.post("/reminders/9999/attempts", data={"attempt_no": "1", "outcome": "no_answer"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Reminder not found"}
    assert count_rows(db, CallAttempt) == 0


def test_a_reminder_that_is_already_resolved_cannot_be_called_again(client, db, today_is_thursday_12_november):
    _, _, item = make_world(db, repeat_days="3")
    reminder = make_occurrence(db, item, THU, status="reported_taken")
    response = record_by_page(client, reminder.id, 1)
    assert response.status_code == 409
    assert "Elder reported taken" in seen(response)
    assert count_rows(db, CallAttempt) == 0


def test_a_database_problem_while_recording_shows_a_friendly_page_and_saves_nothing(
    client, db, today_is_thursday_12_november, monkeypatch
):
    _, _, item = make_world(db, repeat_days="3")
    reminder = make_occurrence(db, item, THU)

    def broken(*args, **kwargs):
        raise OperationalError("INSERT ...", {}, Exception("database is locked"))

    monkeypatch.setattr(reminders, "record_attempt", broken)
    response = record_by_page(client, reminder.id, 1)

    assert response.status_code == 503
    assert "Nothing was saved" in response.text
    assert "locked" not in response.text
    assert count_rows(db, CallAttempt) == 0


# ---------------------------------------------------------------------------
# What the page says
# ---------------------------------------------------------------------------


def test_the_page_never_calls_anything_verified_and_names_each_status_plainly(client, db, today_is_thursday_12_november):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    statuses = ["scheduled", "reported_taken", "reported_not_taken", "unclear", "no_response", "help_requested"]
    for number, status in enumerate(statuses):
        make_occurrence(db, make_item(db, medicine, f"0{number}:00", "3"), THU, status=status)

    page = seen(client.get("/reminders?date=2026-11-12"))
    table = page.split('id="reminder-table"')[1].split("</table>")[0]

    for label in reminders.STATUS_LABELS.values():
        assert label in table
    assert "verified" not in table.lower()  # a status is what the elder reported, never "verified"
    assert "Elder reported taken" in table and "Elder reported not taken" in table


def test_typed_names_cannot_inject_html_into_the_page(client, db, today_is_thursday_12_november):
    elder = make_elder(db, name="<b>Demo</b> Dadaji")
    medicine = make_medicine(db, elder, name="<script>alert(1)</script>", spoken_name="<img src=x onerror=alert(2)>")
    make_item(db, medicine, "08:30", "3")
    page = generate_by_page(client).text
    assert "<script>alert(1)</script>" not in page
    assert "<img src=x" not in page
    assert "<b>Demo</b>" not in page
    assert "&lt;script&gt;" in page


def test_the_page_says_no_real_call_is_made(client, today_is_thursday_12_november):
    page = seen(client.get("/reminders"))
    assert "No real call is made in this milestone" in page


# ---------------------------------------------------------------------------
# The small form checks on their own
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [("2026-11-12", date(2026, 11, 12)), ("2028-02-29", date(2028, 2, 29)), ("0001-01-01", date(1, 1, 1))],
)
def test_parse_iso_date_accepts_real_dates(text, expected):
    assert reminder_forms.parse_iso_date(text) == expected


@pytest.mark.parametrize(
    "text",
    ["2027-02-29", "2026-02-30", "2026-13-01", "2026-00-10", "2026-11-00", "26-11-12", "2026/11/12", "20261112",
     "2026-W46-4", " 2026-11-12", "2026-11-12 ", "2026-11-12\n", "٢٠٢٦-١١-١٢", "", None, 20261112],
)
def test_parse_iso_date_refuses_everything_else(text):
    assert reminder_forms.parse_iso_date(text) is None


def test_the_allowed_window_is_30_days_back_and_60_days_ahead():
    first, last = reminder_forms.allowed_window(date(2026, 11, 12))
    assert (first, last) == (date(2026, 10, 13), date(2027, 1, 11))


@pytest.mark.parametrize("number", ["1", "2", "3", "0", "999"])
def test_the_attempt_form_lets_the_backend_decide_about_the_limit(number):
    checked = reminder_forms.validate_attempt_form({"attempt_no": number, "outcome": "no_answer"})
    assert checked.ok and checked.cleaned["attempt_no"] == int(number)  # 3 is NOT refused by the form


@pytest.mark.parametrize("number", ["", "a", "-1", "1.5", "1000", " ", "١"])
def test_the_attempt_form_refuses_what_is_not_a_small_whole_number(number):
    assert not reminder_forms.validate_attempt_form({"attempt_no": number, "outcome": "no_answer"}).ok


# ---------------------------------------------------------------------------
# A real file: everything is still there after the "server" restarts
# ---------------------------------------------------------------------------


def _pretend_browser_for(database_file):
    """Open the database FILE like a freshly started server would, and return (browser, engine)."""
    engine = make_engine(f"sqlite:///{database_file.as_posix()}")
    init_db(engine)
    factory = sessionmaker(bind=engine)

    def use_this_file():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = use_this_file
    with factory() as setup:
        ensure_caregiver(setup)  # the account the signed-in test browser belongs to
    return signed_in_client(DEFAULT_CAREGIVER_ID), engine


def test_reminders_attempts_and_the_refusal_survive_a_restart(tmp_path, today_is_thursday_12_november):
    database_file = tmp_path / "restart_reminders.db"

    browser, first_engine = _pretend_browser_for(database_file)
    try:
        one_elder_with_schedule(browser)
        generate_by_page(browser)
        record_by_page(browser, 1, 1)
        record_by_page(browser, 1, 2)
        page_before = browser.get("/reminders?date=2026-11-12").text
    finally:
        app.dependency_overrides.clear()
        first_engine.dispose()

    browser, second_engine = _pretend_browser_for(database_file)
    try:
        page_after = browser.get("/reminders?date=2026-11-12")
        assert page_after.text == page_before  # exactly the same page after the restart
        assert "No response (calls not answered)" in page_after.text
        assert record_by_page(browser, 1, 3).status_code == 409  # the limit still holds
        assert numbers(generate_by_page(browser))["created"] == 0  # and nothing is created twice
    finally:
        app.dependency_overrides.clear()
        second_engine.dispose()

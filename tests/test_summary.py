"""Tests for the caregiver daily summary, the practice days and the live activity page (hackathon build)."""

import pathlib
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import Elder, ElderReport, ReminderOccurrence
from app.services import demo_data, summary
from app.timeutil import today_ist
from helpers_auth import DEFAULT_CAREGIVER_ID, ensure_caregiver, seed_owned_demo

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def seeded(db):
    seed_owned_demo(db)  # the demo elder, owned by the default demo caregiver (R1)
    return db


def ids_for(db, day):
    rows = db.execute(
        select(ReminderOccurrence.due_time, ReminderOccurrence.id).where(ReminderOccurrence.due_date == day)
    ).all()
    return {time: ident for time, ident in rows}


def pick_up(client, occurrence_id):
    assert client.post(f"/api/voice/{occurrence_id}/pickup").status_code == 200


def say(client, occurrence_id, text):
    return client.post(f"/api/voice/{occurrence_id}/reply", json={"text": text, "source": "text"}).json()


# ---------------------------------------------------------------------------
# Daily summary
# ---------------------------------------------------------------------------
def test_summary_of_an_empty_day(db):
    result = summary.daily_summary(db, today_ist(), caregiver_id=DEFAULT_CAREGIVER_ID)
    assert result["total"] == 0
    assert result["headline"] == "No reminders for this day."
    assert result["rows"] == []
    assert "Nothing has been sent to anyone" in result["text"]


def test_summary_before_anything_happens(seeded):
    result = summary.daily_summary(seeded, today_ist(), caregiver_id=DEFAULT_CAREGIVER_ID)
    assert result["total"] == 3
    assert result["counts"]["scheduled"] == 3
    assert result["headline"] == "3 reminders: 3 nothing reported yet."
    assert all(item["text"] == "No call yet. Nothing reported." for item in result["rows"])


def test_summary_counts_each_kind_of_outcome(client, seeded):
    ids = ids_for(seeded, today_ist())
    pick_up(client, ids["08:00"])
    say(client, ids["08:00"], "Haan, le li")
    pick_up(client, ids["14:00"])
    say(client, ids["14:00"], "Mujhe madad chahiye")
    client.post(f"/api/voice/{ids['20:00']}/no-answer")
    client.post(f"/api/voice/{ids['20:00']}/no-answer")
    seeded.expire_all()
    result = summary.daily_summary(seeded, today_ist(), caregiver_id=DEFAULT_CAREGIVER_ID)
    assert result["counts"]["reported_taken"] == 1
    assert result["counts"]["help_requested"] == 1
    assert result["counts"]["no_response"] == 1
    assert result["headline"] == "3 reminders: 1 reported taken, 1 asked for help, 1 no response."
    by_time = {item["time"]: item["text"] for item in result["rows"]}
    assert by_time["08:00"].startswith("Elder reported taken (said at ")
    assert by_time["08:00"].endswith(" IST).")
    assert by_time["14:00"].startswith("Help requested")
    assert by_time["20:00"] == "Calls not answered (2 attempts). Nothing was reported."
    # two caregiver notes (help + no response), both pending
    assert (result["notes_count"], result["notes_pending"]) == (2, 2)


def test_summary_text_never_claims_verification_or_contact(client, seeded):
    ids = ids_for(seeded, today_ist())
    pick_up(client, ids["08:00"])
    say(client, ids["08:00"], "Haan, le li")
    pick_up(client, ids["14:00"])
    say(client, ids["14:00"], "Mujhe madad chahiye")
    seeded.expire_all()
    text = summary.daily_summary(seeded, today_ist(), caregiver_id=DEFAULT_CAREGIVER_ID)["text"].lower()
    for banned in ("verified by", "confirmed", "has been notified", "was contacted", "caregiver was called"):
        assert banned not in text
    assert "what the elder reported" in text


def test_a_question_or_repeat_changes_nothing_in_the_summary(client, seeded):
    ids = ids_for(seeded, today_ist())
    pick_up(client, ids["08:00"])
    seeded.expire_all()
    before = summary.daily_summary(seeded, today_ist(), caregiver_id=DEFAULT_CAREGIVER_ID)["text"]
    say(client, ids["08:00"], "Maine BP wali goli li kya?")
    say(client, ids["08:00"], "Dobara batao")
    seeded.expire_all()
    assert summary.daily_summary(seeded, today_ist(), caregiver_id=DEFAULT_CAREGIVER_ID)["text"] == before
    assert "1 call attempt. Nothing reported yet." in before


def test_home_and_activity_pages_show_the_summary(client, seeded):
    for url in ("/", "/activity"):
        html = client.get(url).text
        assert 'id="daily-summary"' in html
        assert "3 reminders: 3 nothing reported yet." in html
        assert "nothing has been sent to anyone" in html


def test_home_page_still_works_with_no_data(client):
    html = client.get("/").text
    assert "No reminders for this day." in html


# ---------------------------------------------------------------------------
# Practice days
# ---------------------------------------------------------------------------
def test_ensure_day_is_repeatable_and_does_not_touch_today(seeded):
    tomorrow = today_ist() + timedelta(days=1)
    assert demo_data.ensure_day(seeded, tomorrow) == 3
    assert demo_data.ensure_day(seeded, tomorrow) == 0
    assert len(ids_for(seeded, today_ist())) == 3 and len(ids_for(seeded, tomorrow)) == 3


def test_voice_page_offers_practice_days_and_lists_their_calls(client, seeded):
    tomorrow = today_ist() + timedelta(days=1)
    html = client.get(f"/voice?day={tomorrow.isoformat()}").text
    assert html.count('class="call"') == 3
    assert "Practice reminder calls" in html
    assert tomorrow.strftime("%d %b %Y") in html
    assert "(practice)" in html
    assert len(ids_for(seeded, tomorrow)) == 3


@pytest.mark.parametrize("offset", [-1, 4, 30, -365])
def test_days_outside_the_practice_window_fall_back_to_today(client, seeded, offset):
    other = today_ist() + timedelta(days=offset)
    html = client.get(f"/voice?day={other.isoformat()}").text
    assert "Today's reminder calls" in html
    assert ids_for(seeded, other) == {}  # nothing was created for that day


def test_a_garbage_day_falls_back_to_today(client, seeded):
    assert "Today's reminder calls" in client.get("/voice?day=banana").text


def test_a_practice_day_report_is_kept_apart_from_today(client, seeded):
    tomorrow = today_ist() + timedelta(days=1)
    client.get(f"/voice?day={tomorrow.isoformat()}")
    practice = ids_for(seeded, tomorrow)["08:00"]
    pick_up(client, practice)
    say(client, practice, "Haan, le li")
    seeded.expire_all()
    assert summary.daily_summary(seeded, today_ist(), caregiver_id=DEFAULT_CAREGIVER_ID)["counts"]["reported_taken"] == 0
    assert summary.daily_summary(seeded, tomorrow, caregiver_id=DEFAULT_CAREGIVER_ID)["counts"]["reported_taken"] == 1
    assert len(seeded.scalars(select(ElderReport)).all()) == 1


# ---------------------------------------------------------------------------
# Live activity page and voice-phone extras
# ---------------------------------------------------------------------------
def test_activity_page_has_the_live_refresh_block(client, seeded):
    html = client.get("/activity").text
    assert 'id="live"' in html and 'data-refresh-seconds="5"' in html
    assert "/static/activity.js" in html
    assert client.get("/static/activity.js").status_code == 200


def test_the_live_script_only_swaps_in_server_rendered_html():
    js = (ROOT / "app" / "static" / "activity.js").read_text(encoding="utf-8")
    assert "getElementById(\"live\")" in js and "eval(" not in js
    assert js.count("innerHTML") == 2  # read from the fetched page, written into #live; nowhere else


def test_voice_page_has_the_hear_again_button(client, seeded):
    assert 'id="again-btn"' in client.get("/voice").text

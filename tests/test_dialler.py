"""Tests for the automatic dialler (R2): ring windows, no-answer, retry, no_response, honesty rules.

Every test passes its own clock (`now`), so nothing here waits and nothing depends on the real time of day.
"""

import asyncio
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app import config, main
from app.models import CallAttempt, Elder, ElderReport, Notification, ReminderOccurrence, ScheduleItem
from app.services import demo_data, dialler, voice
from app.timeutil import IST_OFFSET, to_ist, today_ist, utcnow
from helpers_auth import DEFAULT_CAREGIVER_ID, ensure_caregiver, seed_owned_demo

POLICY = dialler.Policy(ring_seconds=60, retry_delay_seconds=300, late_grace_seconds=1800)


@pytest.fixture
def seeded(db):
    seed_owned_demo(db)  # the demo elder, owned by the default demo caregiver (R1)
    return db


def reminder(db, due_time="08:00"):
    return db.scalar(select(ReminderOccurrence).where(ReminderOccurrence.due_time == due_time))


def at(occurrence, seconds):
    """A moment `seconds` after the reminder's due time."""
    return dialler.due_moment(occurrence) + timedelta(seconds=seconds)


def attempts(db, occurrence_id):
    db.expire_all()
    return sorted(db.scalars(select(CallAttempt).where(CallAttempt.occurrence_id == occurrence_id)), key=lambda a: a.attempt_no)


# ---------------------------------------------------------------------------
# Time conversion
# ---------------------------------------------------------------------------
def test_due_moment_converts_indian_time_to_utc():
    morning = SimpleNamespace(due_date=date(2026, 12, 1), due_time="08:00")
    assert dialler.due_moment(morning) == datetime(2026, 12, 1, 2, 30)
    just_after_midnight = SimpleNamespace(due_date=date(2026, 12, 1), due_time="00:30")
    assert dialler.due_moment(just_after_midnight) == datetime(2026, 11, 30, 19, 0)  # the day before, in UTC


# ---------------------------------------------------------------------------
# Ringing
# ---------------------------------------------------------------------------
def test_nothing_rings_before_the_due_time(seeded):
    bp = reminder(seeded)
    assert dialler.ringing_calls(seeded, at(bp, -1), POLICY) == []
    assert dialler.ringing_calls(seeded, at(bp, -3600), POLICY) == []


def test_the_call_rings_for_exactly_the_ring_window(seeded):
    bp = reminder(seeded)
    first = dialler.ringing_calls(seeded, at(bp, 0), POLICY)
    assert [c["id"] for c in first] == [bp.id]
    assert first[0]["attempt_no"] == 1 and first[0]["seconds_left"] == 60
    assert first[0]["medicine"] == "BP medicine" and first[0]["spoken_name"] == "BP wali dawa"
    assert dialler.ringing_calls(seeded, at(bp, 59), POLICY)[0]["seconds_left"] == 1
    assert dialler.ringing_calls(seeded, at(bp, 60), POLICY) == []


def test_ringing_is_read_only(seeded):
    bp = reminder(seeded)
    for _ in range(3):
        dialler.ringing_calls(seeded, at(bp, 10), POLICY)
    assert attempts(seeded, bp.id) == []


# ---------------------------------------------------------------------------
# No answer, retry, no_response
# ---------------------------------------------------------------------------
def test_tick_does_nothing_while_the_phone_is_still_ringing(seeded):
    bp = reminder(seeded)
    result = dialler.tick(seeded, at(bp, 30), POLICY)
    assert result.expired == [] and attempts(seeded, bp.id) == []


def test_an_unanswered_call_is_recorded_once_as_no_answer(seeded):
    bp = reminder(seeded)
    first = dialler.tick(seeded, at(bp, 61), POLICY)
    assert first.expired == [(bp.id, 1)]
    again = dialler.tick(seeded, at(bp, 61), POLICY)  # the same moment, run twice
    assert again.expired == []
    rows = attempts(seeded, bp.id)
    assert [(a.attempt_no, a.outcome, a.channel) for a in rows] == [(1, "no_answer", "simulator")]
    seeded.refresh(bp)
    assert bp.status == "scheduled"  # a missed call is not "no response" yet, and never "not taken"
    assert seeded.scalar(select(ElderReport.id)) is None


def test_the_retry_rings_after_the_retry_delay(seeded):
    bp = reminder(seeded)
    first_miss = at(bp, 61)
    dialler.tick(seeded, first_miss, POLICY)
    assert dialler.ringing_calls(seeded, first_miss + timedelta(seconds=299), POLICY) == []
    retry = dialler.ringing_calls(seeded, first_miss + timedelta(seconds=300), POLICY)
    assert [(c["id"], c["attempt_no"]) for c in retry] == [(bp.id, 2)]
    assert dialler.ringing_calls(seeded, first_miss + timedelta(seconds=361), POLICY) == []


def test_two_unanswered_calls_make_no_response_and_one_note(seeded):
    bp = reminder(seeded)
    first_miss = at(bp, 61)
    dialler.tick(seeded, first_miss, POLICY)
    second_miss = first_miss + timedelta(seconds=361)
    result = dialler.tick(seeded, second_miss, POLICY)
    assert result.expired == [(bp.id, 2)] and result.no_response == [bp.id]
    seeded.refresh(bp)
    assert bp.status == "no_response"
    notes = seeded.scalars(select(Notification)).all()
    assert len(notes) == 1 and notes[0].kind == "NO_RESPONSE" and notes[0].delivery_status == "pending"
    # nothing more happens, however often the loop runs
    for extra in (60, 600, 6000):
        assert dialler.tick(seeded, second_miss + timedelta(seconds=extra), POLICY).expired == []
        assert dialler.ringing_calls(seeded, second_miss + timedelta(seconds=extra), POLICY) == []
    assert len(attempts(seeded, bp.id)) == 2
    assert seeded.scalar(select(ElderReport.id)) is None  # a missed call is never a report


def test_each_reminder_is_handled_on_its_own(seeded):
    bp, sugar = reminder(seeded, "08:00"), reminder(seeded, "14:00")
    dialler.tick(seeded, at(bp, 61), POLICY)
    assert attempts(seeded, sugar.id) == []
    assert dialler.ringing_calls(seeded, at(sugar, 5), POLICY)[0]["id"] == sugar.id


# ---------------------------------------------------------------------------
# Picking up
# ---------------------------------------------------------------------------
def test_picking_up_while_ringing_stops_the_ring_and_the_no_answer(seeded):
    bp = reminder(seeded)
    voice.start_call(seeded, bp.id, now=at(bp, 10))
    assert dialler.ringing_calls(seeded, at(bp, 20), POLICY) == []
    assert dialler.tick(seeded, at(bp, 100), POLICY).expired == []
    assert [(a.attempt_no, a.outcome) for a in attempts(seeded, bp.id)] == [(1, "answered")]


def test_an_answered_call_never_rings_again_even_if_nothing_was_reported(seeded):
    bp = reminder(seeded)
    voice.start_call(seeded, bp.id, now=at(bp, 10))  # picked up, but the elder has said nothing yet
    for seconds in (310, 330, 400, 1000):
        assert dialler.ringing_calls(seeded, at(bp, seconds), POLICY) == []
        assert dialler.tick(seeded, at(bp, seconds), POLICY).expired == []
    assert [(a.attempt_no, a.outcome) for a in attempts(seeded, bp.id)] == [(1, "answered")]


def test_ring_window_is_none_for_a_resolved_reminder(seeded):
    bp = reminder(seeded)
    assert dialler.ring_window(bp, POLICY) is not None
    voice.start_call(seeded, bp.id, now=at(bp, 5))
    voice.handle_reply(seeded, bp.id, "Haan, le li")
    seeded.refresh(bp)
    assert dialler.ring_window(bp, POLICY) is None


def test_picking_up_the_retry(seeded):
    bp = reminder(seeded)
    first_miss = at(bp, 61)
    dialler.tick(seeded, first_miss, POLICY)
    retry_time = first_miss + timedelta(seconds=310)
    voice.start_call(seeded, bp.id, now=retry_time)
    assert dialler.tick(seeded, retry_time + timedelta(seconds=500), POLICY).expired == []
    assert [(a.attempt_no, a.outcome) for a in attempts(seeded, bp.id)] == [(1, "no_answer"), (2, "answered")]
    seeded.refresh(bp)
    assert bp.status == "scheduled"  # picked up, but nothing reported yet: still not "taken"


def test_a_resolved_reminder_never_rings_again(seeded):
    bp = reminder(seeded)
    voice.start_call(seeded, bp.id, now=at(bp, 5))
    voice.handle_reply(seeded, bp.id, "Haan, le li")
    assert dialler.ringing_calls(seeded, at(bp, 10), POLICY) == []
    assert dialler.tick(seeded, at(bp, 5000), POLICY).expired == []


# ---------------------------------------------------------------------------
# Honesty and safety
# ---------------------------------------------------------------------------
def test_a_call_that_never_rang_because_the_system_was_off_is_not_recorded(seeded):
    bp = reminder(seeded)
    result = dialler.tick(seeded, at(bp, 3 * 3600), POLICY)
    assert bp.id in result.skipped_late and result.expired == []
    assert attempts(seeded, bp.id) == []
    seeded.refresh(bp)
    assert bp.status == "scheduled"


def test_a_retry_that_was_missed_while_the_system_was_off_is_not_faked(seeded):
    bp = reminder(seeded)
    first_miss = at(bp, 61)
    dialler.tick(seeded, first_miss, POLICY)
    result = dialler.tick(seeded, first_miss + timedelta(hours=5), POLICY)
    assert bp.id in result.skipped_late
    assert len(attempts(seeded, bp.id)) == 1
    seeded.refresh(bp)
    assert bp.status == "scheduled"


def test_an_unverified_schedule_never_rings(seeded):
    bp = reminder(seeded)
    item = seeded.get(ScheduleItem, bp.schedule_item_id)
    item.verified = False
    item.verified_by = None
    item.verified_at = None
    seeded.commit()
    assert dialler.ringing_calls(seeded, at(bp, 5), POLICY) == []
    assert dialler.tick(seeded, at(bp, 100), POLICY).expired == []


def test_an_elder_without_consent_never_rings(seeded):
    bp = reminder(seeded)
    seeded.scalar(select(Elder)).consent_given = False
    seeded.commit()
    assert dialler.ringing_calls(seeded, at(bp, 5), POLICY) == []


def test_an_inactive_schedule_never_rings(seeded):
    bp = reminder(seeded)
    seeded.get(ScheduleItem, bp.schedule_item_id).active = False
    seeded.commit()
    assert dialler.ringing_calls(seeded, at(bp, 5), POLICY) == []


def test_the_dialler_never_goes_beyond_two_attempts(seeded):
    bp = reminder(seeded)
    moment = at(bp, 61)
    for _ in range(20):
        dialler.tick(seeded, moment, POLICY)
        moment += timedelta(seconds=400)
    assert len(attempts(seeded, bp.id)) == 2


# ---------------------------------------------------------------------------
# run_once, the background loop, settings, the API and the page
# ---------------------------------------------------------------------------
def test_run_once_creates_todays_reminders_and_expires_calls(engine):
    factory = sessionmaker(bind=engine)
    with factory() as db:
        seed_owned_demo(db)
    moment = datetime.combine(today_ist(), time(8, 1)) - IST_OFFSET  # 08:01 Indian time today
    result = dialler.run_once(factory, moment)
    assert len(result.expired) == 1
    with factory() as db:
        assert len(db.scalars(select(ReminderOccurrence)).all()) == 3
        assert dialler.run_once(factory, moment).expired == []


def test_the_background_loop_keeps_going_after_an_error(monkeypatch):
    calls = []

    def flaky(factory):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("one bad round")
        return dialler.TickResult([], [], [])

    monkeypatch.setattr(main, "settings", SimpleNamespace(dialler_tick_seconds=0.01))
    monkeypatch.setattr(main.dialler, "run_once", flaky)

    async def scenario():
        task = asyncio.create_task(main.dialler_loop())
        await asyncio.sleep(0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    assert len(calls) >= 3


def test_settings_read_the_environment_and_ignore_nonsense(monkeypatch):
    monkeypatch.setenv("DIALLER_ENABLED", "1")
    monkeypatch.setenv("RING_SECONDS", "45")
    monkeypatch.setenv("RETRY_DELAY_SECONDS", "banana")
    monkeypatch.setenv("LATE_GRACE_SECONDS", "0")
    loaded = config.load_settings()
    assert loaded.dialler_enabled is True
    assert (loaded.ring_seconds, loaded.retry_delay_seconds, loaded.late_grace_seconds) == (45, 300, 1800)
    monkeypatch.delenv("DIALLER_ENABLED")
    assert config.load_settings().dialler_enabled is False  # off unless switched on


def test_the_ringing_endpoint_lists_a_call_that_is_ringing_now(client, seeded, monkeypatch):
    monkeypatch.setattr(dialler.Policy, "from_settings", classmethod(lambda cls: cls(600, 300, 1800)))
    bp = reminder(seeded)
    bp.due_date = today_ist()
    bp.due_time = to_ist(utcnow()).strftime("%H:%M")  # due this very minute
    seeded.commit()
    data = client.get("/api/voice/ringing").json()
    assert data["enabled"] == config.settings.dialler_enabled
    assert [c["id"] for c in data["ringing"]] == [bp.id]


def test_the_ringing_endpoint_answers_even_with_no_elder(client):
    data = client.get("/api/voice/ringing").json()
    assert data["ringing"] == []


def test_voice_page_explains_the_dialler_setting(client, seeded, monkeypatch):
    stub = SimpleNamespace(sarvam_api_key="", dialler_enabled=False, ring_seconds=60, retry_delay_seconds=300)
    monkeypatch.setattr("app.routes.voice.settings", stub)
    html = client.get("/voice").text
    assert 'id="incoming"' in html and "Automatic ringing: <strong>OFF</strong>" in html
    stub.dialler_enabled = True
    html = client.get("/voice").text
    assert "Automatic ringing: <strong>ON</strong>" in html and "60 seconds" in html and "5 minute" in html


def test_the_phone_script_polls_for_incoming_calls_without_inserting_html():
    js = open("app/static/voice.js", encoding="utf-8").read()
    assert "/api/voice/ringing" in js and "setInterval(pollRinging" in js
    assert js.count("innerHTML") == js.count('innerHTML = ""')

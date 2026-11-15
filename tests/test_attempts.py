"""Milestone 3 tests, part 2: call attempts (at most two per reminder).

No real call is made anywhere: an "attempt" here is a record that a try was made and how it ended.
Covers the first and second attempt, the refused third attempt, repeated requests, the order of
attempts, resolved reminders, schedule items that stopped being eligible, timestamps, links to the
right reminder, and a failed save leaving nothing behind.
"""

import dataclasses
import threading
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.db import init_db, make_engine
from app.models import CALL_CHANNELS, CallAttempt, ElderReport, Notification, ReminderOccurrence
from app.services import reminders
from app.timeutil import utcnow
from helpers_reminders import (
    FIXED_NOW,
    FRI,
    THU,
    all_occurrences,
    count_rows,
    make_elder,
    make_item,
    make_medicine,
    make_occurrence,
    make_world,
)

LATER = datetime(2026, 11, 12, 5, 0, 0)  # half an hour after FIXED_NOW


def record(db, occurrence_id, attempt_no, outcome, **kwargs):
    kwargs.setdefault("now", FIXED_NOW)
    return reminders.record_attempt(db, occurrence_id, attempt_no, outcome, **kwargs)


def attempts_of(db, occurrence_id):
    db.expire_all()
    return list(
        db.scalars(
            select(CallAttempt).where(CallAttempt.occurrence_id == occurrence_id).order_by(CallAttempt.attempt_no)
        )
    )


def status_of(db, occurrence_id):
    db.expire_all()
    return db.get(ReminderOccurrence, occurrence_id).status


@pytest.fixture
def occurrence(db):
    """One reminder (Thursday 08:30) of an active, verified schedule item, with no attempts yet."""
    _, _, item = make_world(db, repeat_days="3")
    return make_occurrence(db, item, THU)


def date_of(offset):
    """The date `offset` days after Thursday 12 Nov 2026."""
    return date(2026, 11, 12) + timedelta(days=offset)


def refused(db, occurrence_id, attempt_no, outcome, **kwargs):
    """Record an attempt that must be refused. Returns the refusal code."""
    with pytest.raises(reminders.ReminderError) as caught:
        record(db, occurrence_id, attempt_no, outcome, **kwargs)
    return caught.value.code


# ---------------------------------------------------------------------------
# The first and the second attempt
# ---------------------------------------------------------------------------


def test_the_first_attempt_is_recorded_correctly(db, occurrence):
    result = record(db, occurrence.id, 1, "no_answer")

    assert result.created is True
    (attempt,) = attempts_of(db, occurrence.id)
    assert attempt.attempt_no == 1
    assert attempt.occurrence_id == occurrence.id
    assert attempt.outcome == "no_answer"
    assert attempt.channel == "simulator"
    assert attempt.started_at == FIXED_NOW and attempt.ended_at == FIXED_NOW


@pytest.mark.parametrize("first_outcome", ["no_answer", "failed"])
def test_the_second_attempt_is_recorded_after_a_call_that_did_not_get_through(db, occurrence, first_outcome):
    record(db, occurrence.id, 1, first_outcome)
    second = record(db, occurrence.id, 2, "answered", now=LATER)

    assert second.created is True
    first_row, second_row = attempts_of(db, occurrence.id)
    assert (first_row.attempt_no, first_row.outcome) == (1, first_outcome)
    assert (second_row.attempt_no, second_row.outcome) == (2, "answered")
    assert second_row.occurrence_id == first_row.occurrence_id == occurrence.id
    assert second_row.started_at == LATER


def test_the_first_attempt_does_not_change_the_status_of_the_reminder(db, occurrence):
    stamp_before = occurrence.status_updated_at
    record(db, occurrence.id, 1, "no_answer")
    db.expire_all()
    assert status_of(db, occurrence.id) == "scheduled"
    assert db.get(ReminderOccurrence, occurrence.id).status_updated_at == stamp_before


@pytest.mark.parametrize("second_outcome", ["no_answer", "failed"])
def test_two_calls_that_did_not_get_through_make_the_reminder_no_response(db, occurrence, second_outcome):
    record(db, occurrence.id, 1, "no_answer")
    result = record(db, occurrence.id, 2, second_outcome, now=LATER)

    assert result.occurrence_status == "no_response"
    assert status_of(db, occurrence.id) == "no_response"
    assert db.get(ReminderOccurrence, occurrence.id).status_updated_at == LATER


def test_a_second_attempt_that_is_answered_leaves_the_reminder_scheduled(db, occurrence):
    """"Answered" only says that someone picked up. What they said is a later milestone's job."""
    record(db, occurrence.id, 1, "no_answer")
    record(db, occurrence.id, 2, "answered")
    assert status_of(db, occurrence.id) == "scheduled"


def test_an_answered_first_attempt_leaves_the_reminder_scheduled(db, occurrence):
    record(db, occurrence.id, 1, "answered")
    assert status_of(db, occurrence.id) == "scheduled"


def test_a_missed_call_is_never_a_report_a_notification_or_not_taken(db, occurrence):
    record(db, occurrence.id, 1, "no_answer")
    record(db, occurrence.id, 2, "no_answer")

    assert count_rows(db, ElderReport) == 0
    assert count_rows(db, Notification) == 0
    assert status_of(db, occurrence.id) == "no_response"
    assert status_of(db, occurrence.id) != "reported_not_taken"


def test_an_attempt_changes_only_its_own_reminder(db):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    item_a = make_item(db, medicine, "08:00", "3")
    item_b = make_item(db, make_medicine(db, elder, name="Demo tablet B"), "09:00", "3")
    reminder_a, reminder_b = make_occurrence(db, item_a, THU), make_occurrence(db, item_b, THU)

    record(db, reminder_a.id, 1, "no_answer")
    record(db, reminder_a.id, 2, "no_answer")

    assert status_of(db, reminder_a.id) == "no_response"
    assert status_of(db, reminder_b.id) == "scheduled"
    assert attempts_of(db, reminder_b.id) == []


def test_every_allowed_channel_can_be_recorded(db):
    _, _, item = make_world(db, repeat_days=",".join(str(n) for n in range(7)))
    for number, channel in enumerate(CALL_CHANNELS):
        reminder = make_occurrence(db, item, date_of(number))
        record(db, reminder.id, 1, "no_answer", channel=channel)
        assert attempts_of(db, reminder.id)[0].channel == channel


# ---------------------------------------------------------------------------
# The third attempt is refused by the backend
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "first, second",
    [("no_answer", "no_answer"), ("no_answer", "failed"), ("failed", "answered"), ("no_answer", "answered")],
)
def test_a_third_attempt_is_refused_whatever_the_first_two_were(db, occurrence, first, second):
    record(db, occurrence.id, 1, first)
    record(db, occurrence.id, 2, second)
    status_before = status_of(db, occurrence.id)

    assert refused(db, occurrence.id, 3, "no_answer") == "attempt_limit"

    assert [a.attempt_no for a in attempts_of(db, occurrence.id)] == [1, 2]  # still exactly two
    assert status_of(db, occurrence.id) == status_before


@pytest.mark.parametrize("number", [3, 4, 10, 99, 1000])
def test_any_attempt_number_above_the_limit_is_refused_even_on_a_fresh_reminder(db, occurrence, number):
    assert refused(db, occurrence.id, number, "no_answer") == "attempt_limit"
    assert attempts_of(db, occurrence.id) == []


def test_asking_for_the_third_attempt_again_and_again_never_adds_one(db, occurrence):
    record(db, occurrence.id, 1, "no_answer")
    record(db, occurrence.id, 2, "no_answer")
    for _ in range(5):
        assert refused(db, occurrence.id, 3, "no_answer") == "attempt_limit"
    assert len(attempts_of(db, occurrence.id)) == 2


def test_a_third_attempt_is_not_treated_as_a_repeat_even_if_one_exists_in_the_file(db, occurrence):
    """The database alone would accept attempt 3 (it only insists on a number of 1 or more). If such a
    row is already there, asking for attempt 3 is still refused, not answered as 'already recorded'."""
    for number in (1, 2, 3):
        db.add(CallAttempt(occurrence_id=occurrence.id, attempt_no=number, channel="simulator", outcome="no_answer"))
    db.commit()
    assert refused(db, occurrence.id, 3, "no_answer") == "attempt_limit"
    assert refused(db, occurrence.id, 4, "no_answer") == "attempt_limit"
    assert len(attempts_of(db, occurrence.id)) == 3  # the odd extra row was left alone, nothing added


def test_the_limit_comes_from_the_setting_not_from_a_number_in_the_code(db, occurrence, monkeypatch):
    monkeypatch.setattr(reminders, "settings", dataclasses.replace(reminders.settings, max_call_attempts=1))
    assert refused(db, occurrence.id, 2, "no_answer") == "attempt_limit"
    result = record(db, occurrence.id, 1, "no_answer")
    assert result.occurrence_status == "no_response"  # the last allowed attempt was not answered


def test_a_larger_setting_allows_more_attempts(db, occurrence, monkeypatch):
    monkeypatch.setattr(reminders, "settings", dataclasses.replace(reminders.settings, max_call_attempts=3))
    record(db, occurrence.id, 1, "no_answer")
    record(db, occurrence.id, 2, "no_answer")
    assert status_of(db, occurrence.id) == "scheduled"  # not yet the last allowed attempt
    record(db, occurrence.id, 3, "no_answer")
    assert status_of(db, occurrence.id) == "no_response"
    assert refused(db, occurrence.id, 4, "no_answer") == "attempt_limit"


def test_the_project_limit_is_two_attempts():
    assert reminders.settings.max_call_attempts == 2


# ---------------------------------------------------------------------------
# Repeated requests never add an extra attempt
# ---------------------------------------------------------------------------


def test_the_same_request_twice_records_one_attempt(db, occurrence):
    first = record(db, occurrence.id, 1, "no_answer")
    second = record(db, occurrence.id, 1, "no_answer")

    assert first.created is True and second.created is False
    assert len(attempts_of(db, occurrence.id)) == 1
    assert second.attempt.id == first.attempt.id


def test_the_same_request_ten_times_records_one_attempt(db, occurrence):
    for _ in range(10):
        record(db, occurrence.id, 1, "no_answer")
    assert len(attempts_of(db, occurrence.id)) == 1


def test_a_repeated_request_does_not_move_the_original_timestamp(db, occurrence):
    record(db, occurrence.id, 1, "no_answer", now=FIXED_NOW)
    record(db, occurrence.id, 1, "no_answer", now=LATER)
    assert attempts_of(db, occurrence.id)[0].started_at == FIXED_NOW


def test_a_repeated_second_attempt_is_still_one_attempt_even_after_no_response(db, occurrence):
    record(db, occurrence.id, 1, "no_answer")
    record(db, occurrence.id, 2, "no_answer")  # the reminder is now "no_response"
    again = record(db, occurrence.id, 2, "no_answer")  # a double click, or a browser retry
    assert again.created is False
    assert len(attempts_of(db, occurrence.id)) == 2
    assert status_of(db, occurrence.id) == "no_response"


def test_the_same_attempt_with_a_different_outcome_is_refused_and_changes_nothing(db, occurrence):
    record(db, occurrence.id, 1, "no_answer")
    assert refused(db, occurrence.id, 1, "answered") == "attempt_already_recorded"
    (attempt,) = attempts_of(db, occurrence.id)
    assert attempt.outcome == "no_answer"


def test_the_same_attempt_on_a_different_channel_is_refused(db, occurrence):
    record(db, occurrence.id, 1, "no_answer", channel="simulator")
    assert refused(db, occurrence.id, 1, "no_answer", channel="telephone") == "attempt_already_recorded"
    assert attempts_of(db, occurrence.id)[0].channel == "simulator"


def test_when_another_request_wins_the_race_the_database_rule_turns_ours_into_a_repeat(db, occurrence, monkeypatch):
    """Two requests check at the same time, both see 'no attempt 1 yet', and both try to save it.
    The database's UNIQUE rule lets only one in. This test makes our pre-check miss on purpose, so
    the save really does collide, and then checks that we handle the collision properly."""
    record(db, occurrence.id, 1, "no_answer")  # the "other request" that got in first
    monkeypatch.setattr(reminders, "_attempts_of", lambda db_, occurrence_id: [])  # our check sees nothing

    same = record(db, occurrence.id, 1, "no_answer")
    assert same.created is False

    assert refused(db, occurrence.id, 1, "answered") == "attempt_already_recorded"
    monkeypatch.undo()
    assert len(attempts_of(db, occurrence.id)) == 1


# ---------------------------------------------------------------------------
# Order of attempts
# ---------------------------------------------------------------------------


def test_the_second_attempt_cannot_come_before_the_first(db, occurrence):
    assert refused(db, occurrence.id, 2, "no_answer") == "wrong_order"
    assert attempts_of(db, occurrence.id) == []


def test_a_retry_is_refused_after_an_answered_call(db, occurrence):
    record(db, occurrence.id, 1, "answered")
    assert refused(db, occurrence.id, 2, "no_answer") == "no_retry_needed"
    assert len(attempts_of(db, occurrence.id)) == 1


def test_a_retry_is_refused_while_the_first_call_is_still_in_progress(db, occurrence):
    db.add(CallAttempt(occurrence_id=occurrence.id, attempt_no=1, channel="simulator", outcome=None))
    db.commit()
    assert refused(db, occurrence.id, 2, "no_answer") == "wrong_order"
    assert refused(db, occurrence.id, 1, "no_answer") == "attempt_already_recorded"  # no silent change
    assert len(attempts_of(db, occurrence.id)) == 1


def test_attempt_one_is_refused_when_a_later_attempt_already_exists(db, occurrence):
    db.add(CallAttempt(occurrence_id=occurrence.id, attempt_no=2, channel="simulator", outcome="no_answer"))
    db.commit()
    assert refused(db, occurrence.id, 1, "no_answer") == "wrong_order"


# ---------------------------------------------------------------------------
# Reminders that must not be called
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "status", ["reported_taken", "reported_not_taken", "unclear", "no_response", "help_requested"]
)
def test_a_resolved_reminder_is_never_called_again(db, status):
    _, _, item = make_world(db, repeat_days="3")
    resolved = make_occurrence(db, item, THU, status=status)
    assert refused(db, resolved.id, 1, "no_answer") == "not_scheduled"
    assert attempts_of(db, resolved.id) == []
    assert status_of(db, resolved.id) == status


@pytest.mark.parametrize(
    "change",
    [
        {"verified": False, "verified_by": None, "verified_at": None},
        {"active": False},
    ],
    ids=["no longer verified", "no longer active"],
)
def test_no_attempt_is_recorded_when_the_schedule_item_is_not_active_and_verified(db, occurrence, change):
    item = occurrence.schedule_item
    for name, value in change.items():
        setattr(item, name, value)
    db.commit()

    assert refused(db, occurrence.id, 1, "no_answer") == "not_eligible"
    assert attempts_of(db, occurrence.id) == []


def test_an_unknown_reminder_is_refused(db):
    assert refused(db, 9999, 1, "no_answer") == "not_found"
    assert count_rows(db, CallAttempt) == 0


# ---------------------------------------------------------------------------
# Malformed requests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("number", [0, -1, True, False, "1", 1.0, None])
def test_a_malformed_attempt_number_is_refused(db, occurrence, number):
    assert refused(db, occurrence.id, number, "no_answer") == "bad_attempt_no"
    assert attempts_of(db, occurrence.id) == []


@pytest.mark.parametrize("outcome", ["taken", "", None, "ANSWERED", "yes", "reported_taken", " answered"])
def test_an_outcome_that_is_not_one_of_the_three_is_refused(db, occurrence, outcome):
    assert refused(db, occurrence.id, 1, outcome) == "bad_outcome"
    assert attempts_of(db, occurrence.id) == []


@pytest.mark.parametrize("channel", ["phone", "", None, "SIMULATOR"])
def test_a_channel_that_is_not_allowed_is_refused(db, occurrence, channel):
    assert refused(db, occurrence.id, 1, "no_answer", channel=channel) == "bad_channel"
    assert attempts_of(db, occurrence.id) == []


# ---------------------------------------------------------------------------
# Links and timestamps
# ---------------------------------------------------------------------------


def test_attempts_belong_to_the_right_reminder_and_are_numbered_separately(db):
    elder = make_elder(db)
    item_a = make_item(db, make_medicine(db, elder, name="Demo tablet A"), "08:00", "3,4")
    item_b = make_item(db, make_medicine(db, elder, name="Demo tablet B"), "09:00", "3,4")
    reminder_a, reminder_b = make_occurrence(db, item_a, THU), make_occurrence(db, item_b, FRI)

    record(db, reminder_a.id, 1, "no_answer")
    record(db, reminder_b.id, 1, "answered")
    record(db, reminder_a.id, 2, "no_answer")

    assert [(a.attempt_no, a.outcome) for a in attempts_of(db, reminder_a.id)] == [(1, "no_answer"), (2, "no_answer")]
    assert [(a.attempt_no, a.outcome) for a in attempts_of(db, reminder_b.id)] == [(1, "answered")]
    assert count_rows(db, CallAttempt) == 3
    # the relationship the other way round agrees
    db.expire_all()
    assert {a.attempt_no for a in db.get(ReminderOccurrence, reminder_a.id).attempts} == {1, 2}
    assert {a.attempt_no for a in db.get(ReminderOccurrence, reminder_b.id).attempts} == {1}


def test_timestamps_are_consistent(db, occurrence):
    record(db, occurrence.id, 1, "no_answer", now=FIXED_NOW)
    record(db, occurrence.id, 2, "no_answer", now=LATER)
    first, second = attempts_of(db, occurrence.id)
    assert first.started_at <= first.ended_at <= second.started_at <= second.ended_at
    assert (first.started_at, second.started_at) == (FIXED_NOW, LATER)


def test_the_attempt_time_defaults_to_the_real_utc_clock(db, occurrence):
    before = utcnow()
    reminders.record_attempt(db, occurrence.id, 1, "no_answer")
    after = utcnow()
    (attempt,) = attempts_of(db, occurrence.id)
    assert before <= attempt.started_at <= after


# ---------------------------------------------------------------------------
# A failed save leaves nothing behind
# ---------------------------------------------------------------------------


def test_a_failed_save_leaves_no_attempt_and_no_status_change(db, occurrence, monkeypatch):
    record(db, occurrence.id, 1, "no_answer")

    def commit_fails():
        raise RuntimeError("simulated disk problem")

    monkeypatch.setattr(db, "commit", commit_fails)
    with pytest.raises(RuntimeError):
        record(db, occurrence.id, 2, "no_answer")  # this would have made the reminder "no_response"
    monkeypatch.undo()

    assert [a.attempt_no for a in attempts_of(db, occurrence.id)] == [1]
    assert status_of(db, occurrence.id) == "scheduled"
    # and the same request works afterwards
    assert record(db, occurrence.id, 2, "no_answer").created is True


def test_a_refused_request_saves_nothing_at_all(db, occurrence):
    record(db, occurrence.id, 1, "no_answer")
    before = (count_rows(db, CallAttempt), status_of(db, occurrence.id))
    for number, outcome in [(3, "no_answer"), (0, "no_answer"), (2, "bad"), (1, "answered")]:
        with pytest.raises(reminders.ReminderError):
            record(db, occurrence.id, number, outcome)
    assert (count_rows(db, CallAttempt), status_of(db, occurrence.id)) == before


# ---------------------------------------------------------------------------
# Real files: persistence and two requests at the same moment
# ---------------------------------------------------------------------------


def _file_engine(path):
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    init_db(engine)
    return engine


def test_attempts_and_status_survive_closing_and_reopening_the_database(tmp_path):
    path = tmp_path / "attempts.db"

    first_engine = _file_engine(path)
    with sessionmaker(bind=first_engine)() as session:
        _, _, item = make_world(session, repeat_days="3")
        reminder = make_occurrence(session, item, THU)
        record(session, reminder.id, 1, "no_answer", now=FIXED_NOW)
        record(session, reminder.id, 2, "no_answer", now=LATER)
        reminder_id = reminder.id
    first_engine.dispose()

    second_engine = _file_engine(path)
    try:
        with sessionmaker(bind=second_engine)() as session:
            rows = attempts_of(session, reminder_id)
            assert [(a.attempt_no, a.outcome, a.started_at) for a in rows] == [
                (1, "no_answer", FIXED_NOW),
                (2, "no_answer", LATER),
            ]
            assert status_of(session, reminder_id) == "no_response"
            assert refused(session, reminder_id, 3, "no_answer") == "attempt_limit"  # still refused after a restart
    finally:
        second_engine.dispose()


def _race(tmp_path, outcomes):
    """Start one thread per outcome; every thread records attempt 1 of the same reminder together."""
    engine = _file_engine(tmp_path / "race.db")
    factory = sessionmaker(bind=engine)
    with factory() as setup:
        _, _, item = make_world(setup, repeat_days="3")
        reminder_id = make_occurrence(setup, item, THU).id

    start_together = threading.Barrier(len(outcomes))
    results, refusals, problems = [], [], []

    def worker(outcome):
        session = factory()
        try:
            start_together.wait()
            results.append(reminders.record_attempt(session, reminder_id, 1, outcome, now=FIXED_NOW))
        except reminders.ReminderError as error:
            refusals.append(error.code)
        except Exception as error:  # reported by the test
            problems.append(error)
        finally:
            session.close()

    threads = [threading.Thread(target=worker, args=(outcome,)) for outcome in outcomes]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    with factory() as check:
        rows = attempts_of(check, reminder_id)
    engine.dispose()
    return rows, results, refusals, problems


def test_four_identical_requests_at_the_same_moment_record_one_attempt(tmp_path):
    rows, results, refusals, problems = _race(tmp_path, ["no_answer"] * 4)
    assert problems == [] and refusals == []
    assert len(rows) == 1
    assert sum(1 for r in results if r.created) == 1  # exactly one request really saved it
    assert len(results) == 4  # and the other three were told it was already recorded


def test_conflicting_requests_at_the_same_moment_record_one_attempt_and_refuse_the_rest(tmp_path):
    rows, results, refusals, problems = _race(tmp_path, ["no_answer", "answered", "failed", "no_answer"])
    assert problems == []
    assert len(rows) == 1
    assert sum(1 for r in results if r.created) == 1
    assert set(refusals) <= {"attempt_already_recorded"}  # nobody got a crash, only a clear refusal
    assert len(results) + len(refusals) == 4

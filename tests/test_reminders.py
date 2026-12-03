"""Milestone 3 tests, part 1: making reminders (occurrences) from schedules.

Covers: which schedule items may create reminders, correct dates and times in Indian time,
date edges (month, year, leap day, midnight), duplicate prevention (including two identical
schedule entries and two requests at the same moment), invalid schedule data, and a failed run
leaving nothing behind.

The tests use the shared builders in helpers_reminders.py. Every test gets its own throw-away
database in memory (see conftest.py), except the ones that must use a real file.
"""

import threading
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.db import init_db, make_engine
from app.models import (
    CallAttempt,
    Elder,
    ElderReport,
    Medicine,
    Notification,
    ReminderOccurrence,
    ScheduleItem,
)
from app.services import reminders
from app.timeutil import today_ist, utcnow
from helpers_reminders import (
    ALL_DAYS,
    FIXED_NOW,
    FRI,
    MON,
    SAT,
    SUN,
    THU,
    TUE,
    WED,
    all_occurrences,
    count_rows,
    due_pairs,
    make_elder,
    make_item,
    make_medicine,
    make_occurrence,
    make_world,
)

WEEK = (MON, SUN)  # Monday 9 Nov to Sunday 15 Nov 2026


def generate(db, start, end=None, **kwargs):
    return reminders.generate_occurrences(db, start, end or start, now=FIXED_NOW, **kwargs)


# ---------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text_, expected",
    [
        ("0", {0}),
        ("6", {6}),
        ("0,2,4", {0, 2, 4}),
        ("0,1,2,3,4,5,6", {0, 1, 2, 3, 4, 5, 6}),
        ("6,0", {0, 6}),
    ],
)
def test_parse_repeat_days_accepts_what_the_form_writes(text_, expected):
    assert reminders.parse_repeat_days(text_) == frozenset(expected)


@pytest.mark.parametrize(
    "text_",
    ["", " ", "7", "-1", "a", "1,,2", "1,2,", ",1", "1, 2", " 1", "1 ", "1;2", "1,1", "01", "10", "٣", "1\n", None, 3, 3.0],
)
def test_parse_repeat_days_refuses_anything_else(text_):
    assert reminders.parse_repeat_days(text_) is None


def test_is_valid_time_accepts_every_minute_of_the_day():
    every_minute = [f"{hour:02d}:{minute:02d}" for hour in range(24) for minute in range(60)]
    assert len(every_minute) == 1440
    assert all(reminders.is_valid_time(value) for value in every_minute)


@pytest.mark.parametrize(
    "value",
    ["24:00", "23:60", "7:30", "07:3", "0730", "08:30 ", " 08:30", "08:30\n", "8:30", "ab:cd", "", "12:5",
     "-1:00", "08.30", "08:30pm", "٠٨:٣٠", None, 830],
)
def test_is_valid_time_refuses_everything_else(value):
    assert reminders.is_valid_time(value) is False


@pytest.mark.parametrize(
    "value",
    ["00:00", "00:01", "09:59", "10:00", "12:34", "19:59", "20:00", "23:58", "23:59",
     "24:00", "23:60", "7:30", "07:3", "0730", "08:30 ", "08:30\n", "ab:cd", "", "12:5", "08.30", "٠٨:٣٠"],
)
def test_the_time_rule_here_is_the_same_as_the_database_rule(db, value):
    """If the database CHECK and is_valid_time ever disagree, a reminder could get a time the
    schedule would never have accepted. This test keeps the two rules in step."""
    _, medicine, _ = make_world(db)
    db.add(ScheduleItem(medicine_id=medicine.id, time_of_day=value, repeat_days="0"))
    try:
        db.commit()
        database_accepts = True
    except IntegrityError:
        db.rollback()
        database_accepts = False
    assert reminders.is_valid_time(value) is database_accepts


def test_days_in_range_includes_both_ends():
    assert reminders.days_in_range(THU, THU) == [THU]
    assert reminders.days_in_range(WED, FRI) == [WED, THU, FRI]


def test_days_in_range_allows_31_days_and_refuses_32():
    assert len(reminders.days_in_range(date(2026, 11, 1), date(2026, 12, 1))) == 31
    with pytest.raises(reminders.ReminderError) as caught:
        reminders.days_in_range(date(2026, 11, 1), date(2026, 12, 2))
    assert caught.value.code == "range_too_long"


@pytest.mark.parametrize(
    "start, end",
    [
        (FRI, THU),  # the end is before the start
        ("2026-11-12", THU),  # text instead of a date
        (THU, "2026-11-13"),
        (None, THU),
        (THU, None),
        (datetime(2026, 11, 12, 8, 30), THU),  # a datetime is not a date (it carries a time of day)
        (THU, datetime(2026, 11, 13, 0, 0)),
        (20261112, THU),
    ],
)
def test_days_in_range_refuses_a_bad_range(start, end):
    with pytest.raises(reminders.ReminderError) as caught:
        reminders.days_in_range(start, end)
    assert caught.value.code == "bad_date_range"


@pytest.mark.parametrize(
    "utc_now, expected_india_date",
    [
        (datetime(2026, 11, 11, 18, 29, 59), date(2026, 11, 11)),  # one second before India's midnight
        (datetime(2026, 11, 11, 18, 30, 0), date(2026, 11, 12)),  # India's midnight
        (datetime(2026, 11, 11, 23, 59, 59), date(2026, 11, 12)),  # still 12 Nov in India
        (datetime(2026, 11, 12, 0, 0, 0), date(2026, 11, 12)),  # UTC midnight is 05:30 in India
        (datetime(2026, 11, 12, 18, 29, 59), date(2026, 11, 12)),
        (datetime(2026, 11, 12, 18, 30, 0), date(2026, 11, 13)),
        (datetime(2026, 12, 31, 18, 30, 0), date(2027, 1, 1)),  # New Year arrives in India first
        (datetime(2026, 11, 30, 20, 0, 0), date(2026, 12, 1)),  # and so does a new month
    ],
)
def test_today_in_india_changes_at_18_30_utc(utc_now, expected_india_date):
    assert today_ist(utc_now) == expected_india_date


def test_today_in_india_uses_the_clock_when_no_time_is_given(monkeypatch):
    import app.timeutil as timeutil

    monkeypatch.setattr(timeutil, "utcnow", lambda: datetime(2026, 11, 11, 19, 0, 0))
    assert timeutil.today_ist() == date(2026, 11, 12)


# ---------------------------------------------------------------------------
# A. Which schedule items may create reminders (active AND verified, and nothing else)
# ---------------------------------------------------------------------------


def test_an_active_verified_item_creates_a_reminder(db):
    make_world(db, time_of_day="08:30", repeat_days="3")  # Thursday
    result = generate(db, THU)
    assert result.created == 1
    assert due_pairs(db) == [(THU, "08:30")]


def test_an_unverified_item_creates_no_reminder(db):
    make_world(db, verified=False)
    result = generate(db, *WEEK)
    assert result.created == 0 and result.ignored_items == 1
    assert count_rows(db, ReminderOccurrence) == 0


def test_an_inactive_item_creates_no_reminder(db):
    make_world(db, active=False)
    result = generate(db, *WEEK)
    assert result.created == 0 and result.ignored_items == 1
    assert count_rows(db, ReminderOccurrence) == 0


def test_an_item_that_is_unverified_and_inactive_creates_no_reminder(db):
    make_world(db, verified=False, active=False)
    assert generate(db, *WEEK).created == 0
    assert count_rows(db, ReminderOccurrence) == 0


def test_a_day_that_is_not_in_the_repeat_days_creates_no_reminder(db):
    make_world(db, repeat_days="0")  # Monday only
    result = generate(db, TUE, SUN)  # Tuesday to Sunday: no Monday inside
    assert result.created == 0
    assert count_rows(db, ReminderOccurrence) == 0


def test_only_the_eligible_items_of_a_mixed_schedule_create_reminders(db):
    elder = make_elder(db)
    bp = make_medicine(db, elder)
    sugar = make_medicine(db, elder, name="Demo sugar tablet", spoken_name="sugar wali dawa")
    good = make_item(db, bp, "08:30", "3")
    make_item(db, bp, "13:00", "3", verified=False)
    make_item(db, sugar, "20:00", "3", active=False)
    make_item(db, sugar, "21:00", "3", verified=False, active=False)

    result = generate(db, THU)

    assert result.items_used == 1 and result.ignored_items == 3
    occurrences = all_occurrences(db)
    assert [(o.schedule_item_id, o.due_time) for o in occurrences] == [(good.id, "08:30")]


def test_each_run_looks_at_the_current_flags_of_every_item(db):
    """An item that was unverified at the first run and is verified at the second gets reminders
    at the second run (and not before)."""
    elder, medicine, item = make_world(db, verified=False, repeat_days="3")
    assert generate(db, THU).created == 0

    item.verified, item.verified_by, item.verified_at = True, "Demo Caregiver", FIXED_NOW
    db.commit()
    assert generate(db, THU).created == 1


def test_generation_changes_no_schedule_medicine_or_elder_row(db):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    make_item(db, medicine, "08:30", ALL_DAYS)
    make_item(db, medicine, "09:00", ALL_DAYS, verified=False)
    make_item(db, medicine, "10:00", ALL_DAYS, active=False)

    def snapshot():
        db.expire_all()
        return [
            [tuple(row) for row in db.execute(select(model)).all()] for model in (Elder, Medicine, ScheduleItem)
        ]

    before = snapshot()
    generate(db, *WEEK)
    assert snapshot() == before


def test_generation_creates_only_reminders_never_attempts_reports_or_notifications(db):
    make_world(db)
    generate(db, *WEEK)
    assert count_rows(db, ReminderOccurrence) == 7
    assert count_rows(db, CallAttempt) == 0
    assert count_rows(db, ElderReport) == 0
    assert count_rows(db, Notification) == 0
    assert {o.status for o in all_occurrences(db)} == {"scheduled"}


def test_an_empty_database_generates_nothing_and_does_not_fail(db):
    result = generate(db, *WEEK)
    assert (result.created, result.items_used, result.ignored_items) == (0, 0, 0)


# ---------------------------------------------------------------------------
# B. Correct dates and times (Indian time, Monday = 0)
# ---------------------------------------------------------------------------


def test_the_reminder_is_on_the_right_weekday_at_the_scheduled_time(db):
    make_world(db, time_of_day="08:30", repeat_days="3")  # Thursday only
    generate(db, *WEEK)
    assert due_pairs(db) == [(THU, "08:30")]  # 2026-11-12 IS a Thursday


def test_several_weekdays_give_a_reminder_on_each_of_them(db):
    make_world(db, time_of_day="07:15", repeat_days="0,2,4")  # Monday, Wednesday, Friday
    generate(db, *WEEK)
    assert due_pairs(db) == [(MON, "07:15"), (WED, "07:15"), (FRI, "07:15")]


def test_every_day_gives_seven_reminders_in_a_week(db):
    make_world(db, repeat_days=ALL_DAYS)
    generate(db, *WEEK)
    assert [pair[0] for pair in due_pairs(db)] == [MON, TUE, WED, THU, FRI, SAT, SUN]


def test_sunday_is_6_and_monday_is_0(db):
    make_world(db, time_of_day="09:00", repeat_days="6")
    make_world_two = make_elder(db, name="Demo Aaji", phone="+910000000002")
    medicine = make_medicine(db, make_world_two, name="Demo vitamin", spoken_name="vitamin")
    make_item(db, medicine, "10:00", "0")
    generate(db, *WEEK)
    assert due_pairs(db) == [(MON, "10:00"), (SUN, "09:00")]


def test_the_range_includes_its_first_and_last_day(db):
    make_world(db, repeat_days=ALL_DAYS)
    generate(db, WED, FRI)
    assert [pair[0] for pair in due_pairs(db)] == [WED, THU, FRI]


def test_a_single_day_range_works(db):
    make_world(db, repeat_days=ALL_DAYS)
    generate(db, THU, THU)
    assert due_pairs(db) == [(THU, "08:30")]


def test_a_reminder_stores_its_time_exactly_and_starts_as_scheduled(db):
    _, _, item = make_world(db, time_of_day="08:05", repeat_days="3")
    generate(db, THU)
    (occurrence,) = all_occurrences(db)
    assert occurrence.due_time == "08:05"
    assert occurrence.status == "scheduled"
    assert occurrence.schedule_item_id == item.id


def test_the_timestamps_are_the_utc_clock_given_to_the_service(db):
    make_world(db, repeat_days="3")
    generate(db, THU)
    (occurrence,) = all_occurrences(db)
    assert occurrence.created_at == FIXED_NOW
    assert occurrence.status_updated_at == FIXED_NOW


def test_the_timestamp_defaults_to_the_real_utc_clock(db):
    make_world(db, repeat_days="3")
    before = utcnow()
    reminders.generate_occurrences(db, THU, THU)
    after = utcnow()
    (occurrence,) = all_occurrences(db)
    assert before <= occurrence.created_at <= after


def test_a_reminder_is_linked_to_the_right_schedule_item_and_elder(db):
    first_elder = make_elder(db, name="Demo Dadaji", phone="+910000000001")
    second_elder = make_elder(db, name="Demo Aaji", phone="+910000000002")
    first_medicine = make_medicine(db, first_elder, name="First elder's medicine")
    second_medicine = make_medicine(db, second_elder, name="Second elder's medicine")
    first_item = make_item(db, first_medicine, "08:00", "3")
    second_item = make_item(db, second_medicine, "09:00", "3")

    generate(db, THU)

    by_time = {o.due_time: o for o in all_occurrences(db)}
    assert by_time["08:00"].schedule_item_id == first_item.id
    assert by_time["08:00"].schedule_item.medicine.elder_id == first_elder.id
    assert by_time["09:00"].schedule_item_id == second_item.id
    assert by_time["09:00"].schedule_item.medicine.elder_id == second_elder.id


def test_several_medicines_of_one_elder_each_get_their_own_reminder(db):
    elder = make_elder(db)
    bp = make_medicine(db, elder, name="Demo BP tablet")
    sugar = make_medicine(db, elder, name="Demo sugar tablet", spoken_name="sugar wali dawa")
    vitamin = make_medicine(db, elder, name="Demo vitamin", spoken_name="vitamin ki goli")
    make_item(db, bp, "08:00", "3")
    make_item(db, sugar, "08:00", "3")  # the SAME time as the BP tablet: still a separate reminder
    make_item(db, vitamin, "20:00", "3")

    result = generate(db, THU)

    assert result.created == 3 and result.duplicate_entries == 0
    medicines = sorted(o.schedule_item.medicine.name for o in all_occurrences(db))
    assert medicines == ["Demo BP tablet", "Demo sugar tablet", "Demo vitamin"]


def test_one_medicine_at_two_times_gets_two_reminders_a_day(db):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    make_item(db, medicine, "08:00", "3")
    make_item(db, medicine, "20:00", "3")
    generate(db, THU)
    assert due_pairs(db) == [(THU, "08:00"), (THU, "20:00")]


# ---------------------------------------------------------------------------
# C. Date edges: month, year, leap day, midnight
# ---------------------------------------------------------------------------


def test_a_range_across_a_month_change(db):
    make_world(db, repeat_days=ALL_DAYS)
    generate(db, date(2026, 11, 29), date(2026, 12, 2))
    assert [pair[0] for pair in due_pairs(db)] == [
        date(2026, 11, 29), date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2),
    ]


def test_a_range_across_a_year_change(db):
    make_world(db, repeat_days=ALL_DAYS)
    generate(db, date(2026, 12, 30), date(2027, 1, 2))
    assert [pair[0] for pair in due_pairs(db)] == [
        date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2),
    ]


def test_the_weekday_is_right_on_the_first_of_a_year(db):
    make_world(db, repeat_days="4")  # Friday: 1 Jan 2027 is a Friday, 31 Dec 2026 a Thursday
    generate(db, date(2026, 12, 31), date(2027, 1, 1))
    assert [pair[0] for pair in due_pairs(db)] == [date(2027, 1, 1)]


def test_a_leap_day_exists_in_a_leap_year(db):
    make_world(db, repeat_days=ALL_DAYS)
    generate(db, date(2028, 2, 28), date(2028, 3, 1))
    assert [pair[0] for pair in due_pairs(db)] == [
        date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 1),
    ]


def test_there_is_no_leap_day_in_a_normal_year(db):
    make_world(db, repeat_days=ALL_DAYS)
    generate(db, date(2027, 2, 28), date(2027, 3, 1))
    assert [pair[0] for pair in due_pairs(db)] == [date(2027, 2, 28), date(2027, 3, 1)]


@pytest.mark.parametrize("clock", ["00:00", "00:01", "05:29", "05:30", "12:00", "18:29", "18:30", "23:59"])
def test_every_reminder_stays_on_its_own_indian_date_even_around_midnight(db, clock):
    """"00:00" in India is 18:30 of the PREVIOUS day in UTC, and "23:59" in India is 18:29 UTC of the
    same day. The reminder must keep the Indian date and the typed time, with no conversion."""
    make_world(db, time_of_day=clock, repeat_days="3")  # Thursday
    generate(db, WED, FRI)
    assert due_pairs(db) == [(THU, clock)]


def test_midnight_and_one_minute_to_midnight_are_on_the_same_date(db):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    make_item(db, medicine, "00:00", "3")
    make_item(db, medicine, "23:59", "3")
    generate(db, THU)
    assert due_pairs(db) == [(THU, "00:00"), (THU, "23:59")]


# ---------------------------------------------------------------------------
# D. Duplicate prevention
# ---------------------------------------------------------------------------


def test_running_generation_twice_creates_nothing_the_second_time(db):
    make_world(db)
    first = generate(db, *WEEK)
    ids_after_first = [o.id for o in all_occurrences(db)]
    second = generate(db, *WEEK)

    assert (first.created, first.already_existed) == (7, 0)
    assert (second.created, second.already_existed) == (0, 7)
    assert [o.id for o in all_occurrences(db)] == ids_after_first  # the same rows, no new ones


def test_running_generation_ten_times_still_gives_one_reminder_per_day(db):
    make_world(db)
    for _ in range(10):
        generate(db, *WEEK)
    assert count_rows(db, ReminderOccurrence) == 7


def test_overlapping_ranges_do_not_duplicate_the_shared_days(db):
    make_world(db)
    generate(db, MON, THU)
    second = generate(db, WED, SAT)  # Wednesday and Thursday overlap
    assert second.created == 2 and second.already_existed == 2
    assert [pair[0] for pair in due_pairs(db)] == [MON, TUE, WED, THU, FRI, SAT]


def test_two_identical_schedule_entries_give_one_reminder_per_date(db):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    first = make_item(db, medicine, "08:30", ALL_DAYS)
    make_item(db, medicine, "08:30", ALL_DAYS)  # the same entry typed twice

    result = generate(db, *WEEK)

    assert result.created == 7
    assert result.duplicate_entries == 7  # the second entry's seven reminders were not created
    assert count_rows(db, ReminderOccurrence) == 7
    # The OLDEST entry owns the reminders, so the result does not depend on chance.
    assert {o.schedule_item_id for o in all_occurrences(db)} == {first.id}


def test_two_identical_schedule_entries_stay_one_reminder_after_repeated_runs(db):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    make_item(db, medicine, "08:30", ALL_DAYS)
    make_item(db, medicine, "08:30", ALL_DAYS)
    for _ in range(3):
        generate(db, *WEEK)
    assert count_rows(db, ReminderOccurrence) == 7


def test_three_identical_entries_still_give_one_reminder(db):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    for _ in range(3):
        make_item(db, medicine, "08:30", "3")
    generate(db, THU)
    assert count_rows(db, ReminderOccurrence) == 1


def test_identical_entries_with_different_days_cover_the_union_of_days_once(db):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    make_item(db, medicine, "08:30", "1,2")  # Tuesday, Wednesday
    make_item(db, medicine, "08:30", "2,3")  # Wednesday, Thursday
    generate(db, *WEEK)
    assert due_pairs(db) == [(TUE, "08:30"), (WED, "08:30"), (THU, "08:30")]  # Wednesday only once


def test_an_identical_unverified_entry_changes_nothing(db):
    elder = make_elder(db)
    medicine = make_medicine(db, elder)
    good = make_item(db, medicine, "08:30", "3")
    make_item(db, medicine, "08:30", "3", verified=False)
    result = generate(db, THU)
    assert result.created == 1 and result.duplicate_entries == 0
    assert [o.schedule_item_id for o in all_occurrences(db)] == [good.id]


def test_the_same_time_for_different_medicines_is_not_a_duplicate(db):
    elder = make_elder(db)
    first = make_medicine(db, elder, name="Demo tablet A")
    second = make_medicine(db, elder, name="Demo tablet B")
    make_item(db, first, "08:30", "3")
    make_item(db, second, "08:30", "3")
    assert generate(db, THU).created == 2


def test_two_elders_taking_the_same_time_do_not_block_each_other(db):
    for number, name in ((1, "Demo Dadaji"), (2, "Demo Aaji")):
        elder = make_elder(db, name=name, phone=f"+91000000000{number}")
        make_item(db, make_medicine(db, elder, name="Demo BP tablet"), "08:30", "3")
    assert generate(db, THU).created == 2


def test_one_medicine_on_different_dates_is_not_a_duplicate(db):
    make_world(db, repeat_days=ALL_DAYS)
    assert generate(db, THU, FRI).created == 2


@pytest.mark.parametrize("status", ["reported_taken", "reported_not_taken", "unclear", "no_response", "help_requested"])
def test_a_resolved_reminder_is_not_recreated_reset_or_touched(db, status):
    _, _, item = make_world(db, repeat_days="3")
    resolved = make_occurrence(db, item, THU, status=status)
    stamp_before = resolved.status_updated_at

    result = generate(db, THU)

    assert result.created == 0 and result.already_existed == 1
    (occurrence,) = all_occurrences(db)
    assert occurrence.id == resolved.id
    assert occurrence.status == status  # NOT reset to "scheduled"
    assert occurrence.status_updated_at == stamp_before


def test_a_reminder_with_another_time_still_blocks_a_second_one_for_the_same_item_and_date(db):
    """If a schedule item's time ever changes after its reminder was made (a later milestone may allow
    editing), generating again must neither crash on the database's UNIQUE rule nor add a second
    reminder for that item and date. The existing reminder is left exactly as it was."""
    _, _, item = make_world(db, time_of_day="08:30", repeat_days="3")
    db.add(ReminderOccurrence(schedule_item_id=item.id, due_date=THU, due_time="07:00"))
    db.commit()

    result = generate(db, THU)

    assert (result.created, result.already_existed, result.duplicate_entries) == (0, 1, 0)
    assert due_pairs(db) == [(THU, "07:00")]


def test_the_database_still_refuses_a_second_reminder_for_the_same_item_and_date(db):
    """The last line of defence: even code that skips the service cannot save such a duplicate."""
    _, _, item = make_world(db, repeat_days="3")
    make_occurrence(db, item, THU)
    db.add(ReminderOccurrence(schedule_item_id=item.id, due_date=THU, due_time="08:30"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_the_insert_statement_does_nothing_when_the_reminder_already_exists(db):
    _, _, item = make_world(db, repeat_days="3")
    assert reminders._insert_if_missing(db, item, THU, FIXED_NOW) == "created"
    assert reminders._insert_if_missing(db, item, THU, FIXED_NOW) == "already_existed"
    assert count_rows(db, ReminderOccurrence) == 1


def test_the_insert_statement_refuses_an_item_that_is_no_longer_verified(db):
    """The insert re-checks the item at the moment it writes, not only when the item was read."""
    _, _, item = make_world(db)
    stale_copy = db.get(ScheduleItem, item.id)  # read while it was still verified
    db.execute(
        update(ScheduleItem).where(ScheduleItem.id == item.id).values(verified=False, verified_by=None, verified_at=None)
    )
    assert reminders._insert_if_missing(db, stale_copy, THU, FIXED_NOW) == "changed"
    assert count_rows(db, ReminderOccurrence) == 0


def test_the_insert_statement_refuses_an_item_that_is_no_longer_active(db):
    _, _, item = make_world(db)
    stale_copy = db.get(ScheduleItem, item.id)
    db.execute(update(ScheduleItem).where(ScheduleItem.id == item.id).values(active=False))
    assert reminders._insert_if_missing(db, stale_copy, THU, FIXED_NOW) == "changed"
    assert count_rows(db, ReminderOccurrence) == 0


def test_the_insert_statement_refuses_an_item_whose_time_changed_since_it_was_read(db):
    _, medicine, item = make_world(db, time_of_day="08:30")
    # A plain stand-in for "the item as it was when we read it". (A real ORM object would be brought
    # up to date by the update below, and then it would not be stale any more.)
    stale_copy = SimpleNamespace(id=item.id, medicine_id=medicine.id, time_of_day="08:30")
    db.execute(update(ScheduleItem).where(ScheduleItem.id == item.id).values(time_of_day="09:00"))
    assert reminders._insert_if_missing(db, stale_copy, THU, FIXED_NOW) == "changed"
    assert count_rows(db, ReminderOccurrence) == 0


# ---------------------------------------------------------------------------
# E. Invalid schedule data can never become an invalid reminder
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_days", ["", "7", "a,b", "1,,2", "1, 2", "1,1", "9", "-1"])
def test_an_item_with_invalid_repeat_days_creates_nothing_and_is_reported(db, bad_days):
    _, medicine, bad = make_world(db, repeat_days=bad_days)
    good = make_item(db, make_medicine(db, make_elder(db, name="Demo Aaji", phone="+910000000002")), "09:00", "3")

    result = generate(db, THU)

    assert [s.schedule_item_id for s in result.skipped] == [bad.id]
    assert "repeat days" in result.skipped[0].reason
    # The good item was NOT held back by the bad one.
    assert [o.schedule_item_id for o in all_occurrences(db)] == [good.id]


def test_an_item_with_an_invalid_time_creates_nothing_and_is_reported(db):
    """The database normally refuses such a time, so this test switches that check off for one
    row to pretend that the file was damaged or edited by another program."""
    _, medicine, _ = make_world(db, repeat_days="3")
    db.execute(text("PRAGMA ignore_check_constraints = ON"))
    damaged = make_item(db, medicine, "25:99", "3")
    db.execute(text("PRAGMA ignore_check_constraints = OFF"))
    assert damaged.time_of_day == "25:99"  # the damaged row really is in the table

    result = generate(db, THU)

    assert [s.schedule_item_id for s in result.skipped] == [damaged.id]
    assert "time" in result.skipped[0].reason
    assert due_pairs(db) == [(THU, "08:30")]  # only the healthy item made a reminder


# ---------------------------------------------------------------------------
# F. Refused requests and failures leave nothing behind
# ---------------------------------------------------------------------------


def test_a_refused_date_range_saves_nothing(db):
    make_world(db)
    with pytest.raises(reminders.ReminderError):
        generate(db, FRI, THU)
    with pytest.raises(reminders.ReminderError):
        generate(db, date(2026, 1, 1), date(2026, 12, 31))
    assert count_rows(db, ReminderOccurrence) == 0


def test_a_failure_in_the_middle_of_a_run_leaves_no_partial_reminders(db, monkeypatch):
    make_world(db)
    real = reminders._insert_if_missing
    calls = {"count": 0}

    def fail_on_the_fourth_reminder(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 4:
            raise RuntimeError("simulated crash")
        return real(*args, **kwargs)

    monkeypatch.setattr(reminders, "_insert_if_missing", fail_on_the_fourth_reminder)
    with pytest.raises(RuntimeError, match="simulated crash"):
        generate(db, *WEEK)

    assert calls["count"] == 4  # three reminders had really been written before the crash
    assert count_rows(db, ReminderOccurrence) == 0  # ...and none of them was kept

    # The session is still usable and the next run works normally.
    monkeypatch.setattr(reminders, "_insert_if_missing", real)
    assert generate(db, *WEEK).created == 7


def test_a_failed_commit_leaves_no_partial_reminders(db, monkeypatch):
    make_world(db)

    def commit_fails():
        raise RuntimeError("simulated disk problem")

    monkeypatch.setattr(db, "commit", commit_fails)
    with pytest.raises(RuntimeError):
        generate(db, *WEEK)
    monkeypatch.undo()
    assert count_rows(db, ReminderOccurrence) == 0


# ---------------------------------------------------------------------------
# G. Real files: persistence and two requests at the same moment
# ---------------------------------------------------------------------------


def _file_engine(path):
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    init_db(engine)  # what the real server does at startup
    return engine


def test_reminders_are_still_there_after_the_database_is_closed_and_reopened(tmp_path):
    path = tmp_path / "persist.db"

    first_engine = _file_engine(path)
    with sessionmaker(bind=first_engine)() as session:
        _, _, item = make_world(session, time_of_day="08:30", repeat_days=ALL_DAYS)
        generate(session, *WEEK)
        expected = due_pairs(session)
        item_id = item.id
    first_engine.dispose()  # every connection closed, like a server that stopped

    second_engine = _file_engine(path)
    try:
        with sessionmaker(bind=second_engine)() as session:
            assert due_pairs(session) == expected
            assert len(expected) == 7
            # the links also survived
            assert {o.schedule_item_id for o in all_occurrences(session)} == {item_id}
            # and generating again after the "restart" creates nothing new
            assert generate(session, *WEEK).created == 0
    finally:
        second_engine.dispose()


def test_existing_m1_and_m2_records_stay_usable_after_generation(client, db):
    """Elders, medicines and schedules made through the dashboard are unchanged and their pages
    still work after reminders have been created from them."""
    elder, medicine, item = make_world(db, repeat_days=ALL_DAYS)
    page_before = client.get(f"/elders/{elder.id}").text
    home_before = client.get("/").text

    generate(db, *WEEK)

    assert client.get(f"/elders/{elder.id}").text == page_before
    assert client.get("/").text == home_before
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}
    # and a new schedule item can still be added afterwards, through the real form
    response = client.post(
        f"/elders/{elder.id}/schedule-items",
        data={"medicine_id": str(medicine.id), "time_of_day": "21:00", "repeat_days": ["0"], "verified": ""},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert count_rows(db, ScheduleItem) == 2


@pytest.mark.parametrize("identical_entries", [False, True])
def test_requests_at_the_same_moment_never_create_duplicates(tmp_path, identical_entries):
    """Four requests to create reminders start together on a real database file, each with its own
    connection, as if four browser tabs pressed the button at once. The result must be exactly
    one reminder per medicine, date and time, and nothing may crash."""
    engine = _file_engine(tmp_path / "race.db")
    factory = sessionmaker(bind=engine)
    with factory() as setup:
        elder = make_elder(setup)
        medicine_a = make_medicine(setup, elder, name="Demo tablet A")
        medicine_b = make_medicine(setup, elder, name="Demo tablet B")
        make_item(setup, medicine_a, "08:30", ALL_DAYS)
        if identical_entries:
            make_item(setup, medicine_a, "08:30", ALL_DAYS)  # the same entry twice
        make_item(setup, medicine_b, "20:00", ALL_DAYS)

    workers = 4
    start_together = threading.Barrier(workers)
    results, problems = [], []

    def worker():
        session = factory()
        try:
            start_together.wait()
            results.append(reminders.generate_occurrences(session, MON, SUN, now=FIXED_NOW))
        except Exception as error:  # the test reports it below
            problems.append(error)
        finally:
            session.close()

    threads = [threading.Thread(target=worker) for _ in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    try:
        assert problems == []
        assert len(results) == workers
        with factory() as check:
            rows = all_occurrences(check)
            keys = [(o.schedule_item.medicine_id, o.due_date, o.due_time) for o in rows]
        assert len(rows) == 14  # 2 medicines x 7 days
        assert len(set(keys)) == 14  # no (medicine, date, time) twice
        assert sum(r.created for r in results) == 14  # each reminder was created by exactly one request
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# H. The tables only change on purpose
# ---------------------------------------------------------------------------

# The tables as they are now: for each table, its columns in order, and the names of its CHECK and UNIQUE rules.
# Milestone 3 changed nothing. R1 added the table "caregivers" and the column "elders.caregiver_id" ON PURPOSE,
# with a safe migration (app/migrations.py, tests/test_migration.py).
EXPECTED_LAYOUT = {
    "caregivers": (
        ["id", "email", "name", "password_hash", "session_epoch", "created_at"],
        ["uq_caregivers_email"],
    ),
    "call_attempts": (
        ["id", "occurrence_id", "attempt_no", "channel", "started_at", "ended_at", "outcome"],
        ["ck_attempts_channel", "ck_attempts_number_positive", "ck_attempts_outcome", "uq_attempt_number_per_occurrence"],
    ),
    "elder_reports": (
        ["id", "occurrence_id", "call_attempt_id", "report_type", "heard_text", "matched_rule", "source",
         "corrects_report_id", "created_at"],
        ["ck_reports_source", "ck_reports_type"],
    ),
    "elders": (
        ["id", "name", "address_as", "phone", "language", "caregiver_name", "consent_given",
         "consent_recorded_at", "created_at", "caregiver_id"],
        ["ck_elders_language"],
    ),
    "medicines": (["id", "elder_id", "name", "spoken_name", "instruction_text", "created_at"], []),
    "notifications": (
        ["id", "elder_id", "occurrence_id", "kind", "message", "channel", "delivery_status", "delivered_at",
         "dedupe_key", "created_at"],
        ["ck_notifications_channel", "ck_notifications_delivery", "ck_notifications_kind"],
    ),
    "reminder_occurrences": (
        ["id", "schedule_item_id", "due_date", "due_time", "status", "status_updated_at", "created_at"],
        ["ck_occurrences_status", "uq_occurrence_schedule_and_date"],
    ),
    "schedule_items": (
        ["id", "medicine_id", "time_of_day", "repeat_days", "active", "verified", "verified_by", "verified_at",
         "created_at"],
        ["ck_schedule_items_time_format", "ck_schedule_items_verified_has_who_and_when"],
    ),
}
EXPECTED_TRIGGERS = ["elder_reports_no_delete", "elder_reports_no_update"]


def test_the_tables_are_exactly_the_expected_ones(db):
    """If this fails, a table was changed. That is only allowed on purpose: update this list AND write
    a safe migration that keeps everybody's existing data (never "delete your database")."""
    from sqlalchemy import inspect

    inspector = inspect(db.get_bind())
    assert sorted(inspector.get_table_names()) == sorted(EXPECTED_LAYOUT)
    for table, (columns, rules) in EXPECTED_LAYOUT.items():
        assert [c["name"] for c in inspector.get_columns(table)] == columns, table
        found = [c["name"] for c in inspector.get_check_constraints(table)]
        found += [u["name"] for u in inspector.get_unique_constraints(table) if u["name"]]
        assert sorted(found) == rules, table
    triggers = db.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'")).scalars().all()
    assert sorted(triggers) == EXPECTED_TRIGGERS

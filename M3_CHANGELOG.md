# Milestone 3 changelog: reminder engine

Starting point: your Milestone 2 commit `6391d22` (branch `m3-reminder-engine`). Before changing anything,
the files in that commit were compared with the Milestone 2 package: they are identical (30 files).
Nothing was committed or pushed to GitHub.

## In one paragraph

A new **Reminders** page and a new service turn every schedule item that is **active and verified** into
one reminder record per medicine and date (Indian dates, a range you choose), and record up to **two simulated
call attempts** per reminder. Repeating a request never duplicates anything, a third attempt is refused by the
backend, and one request saves everything or nothing. No real call, scheduler, speech, notification or
rule engine is added. **No table is changed, so no migration is needed.**

## Files added (10)

| File | What it is |
| --- | --- |
| `app/services/reminders.py` | The reminder engine: `generate_occurrences()`, `record_attempt()`, `reminders_for_date()`, and small checks for repeat days, times and date ranges. All the rules live here. |
| `app/services/reminder_forms.py` | Validation of the two new forms (date range; attempt). The attempt form deliberately does **not** refuse "attempt 3": the backend does. |
| `app/routes/reminders.py` | The three web addresses: `GET /reminders`, `POST /reminders/generate`, `POST /reminders/{id}/attempts`. Thin, like the Milestone 2 routes. |
| `app/templates/reminders.html` | The Reminders page. |
| `tests/helpers_reminders.py` | Small builders shared by the new tests (not a test file). |
| `tests/test_reminders.py` | 159 tests: eligibility, dates and times, date edges, duplicates, invalid data, rollback, restart, simultaneous requests, "no table changed". |
| `tests/test_attempts.py` | 70 tests: first/second/third attempt, repeated requests, order, resolved reminders, timestamps, rollback, restart, simultaneous requests. |
| `tests/test_reminders_page.py` | 97 tests: the page and its addresses, wrong input, double submit, escaping, a real restart. |
| `M3_CHANGELOG.md` | This file. |
| `M3_TEST_REPORT.md` | The test results, the environment, and what was not tested. |

## Files modified (6)

| File | Change |
| --- | --- |
| `README.md` | Rewritten for Milestone 3: new stage text, upgrade steps with an optional backup, the demo and the manual check for the Reminders page, the rules table (what the database enforces and what the service enforces), plain-word rules, known limits, and new "common errors". The old instruction to delete the database file was **removed**: it now shows how to start with an empty database by naming a new file in `.env`. |
| `app/main.py` | One import and one line: `app.include_router(reminders.router)`. |
| `app/timeutil.py` | Added `today_ist()` (the date in India now; the date changes at 18:30 UTC) and the `date` import; docstring updated. Existing functions are untouched. |
| `app/static/style.css` | One block added for the Reminders page. No existing rule was changed. |
| `app/templates/base.html` | One new menu link, "Reminders". |
| `app/templates/home.html` | The stage card now says Milestone 3 and links to the Reminders page. |

Everything else, including `app/models.py`, `app/db.py`, all Milestone 1 and 2 tests and `tests/conftest.py`,
is **byte-for-byte unchanged**. No Milestone 1 or 2 test was removed or weakened.

## Database schema: no changes

Everything Milestone 3 needs already existed: `schedule_items.active` and `.verified`, the UNIQUE rule
"one reminder per schedule item per date", `call_attempts` with one number per reminder, the occurrence
status list, and `settings.max_call_attempts = 2`. So **there is no migration, nothing to back up because of
M3, and your `data\dawai.db` is used as it is.** (The README still suggests an optional backup copy.)
A test, `test_milestone_3_did_not_change_any_table`, compares every table's columns and rule names with
Milestone 2's and fails if any table is changed without that test being updated on purpose.

Two database-level guards were considered and **not** added, because each would change a table and
therefore needs your approval and a migration:

1. A trigger that refuses `attempt_no` above 2 (the service already refuses it; the database would be a second lock).
2. A copy of the medicine id on each reminder plus a UNIQUE rule on (medicine, date, time) (the service already
   prevents duplicate reminders for identical schedule entries with one atomic SQL statement).

Until then, a program that writes straight into the database file can bypass those two rules. This is
stated in the README table.

## Design decisions, and why

| Decision | Why |
| --- | --- |
| **Reminders are created by pressing a button** (no scheduler, no background process). | The prompt asked for a reliable manual trigger and no new infrastructure. A scheduler is a later decision. |
| **Each reminder is saved with one SQL statement** (`INSERT ... SELECT ... WHERE NOT EXISTS`). The statement contains the "already exists for this item and date" check, the "identical entry" check, and a re-check that the item is still active, verified and at the same time. | SQLite takes the write lock before it runs a statement that writes, so the check and the insert cannot be split by another request or program. A "look first, then insert" in Python could. The UNIQUE rule remains as the last guard. |
| **"Identical entry" = the same medicine, the same Indian date and the same time.** The oldest schedule item owns the reminder; the later one is reported as a "duplicate entry". | Matches "same elder, medicine, due time". Two *different* medicines with the same name are different medicines. |
| **An attempt request names its attempt number.** | That is what makes a repeated request safe: "attempt 1" sent twice is recorded once. "Next attempt" semantics could not tell a double click from a real second attempt. |
| **A retry is allowed only after a call that was not answered (or failed).** | The brief says retries are for unanswered calls. Easy to change in one function if you want otherwise. |
| **If the last allowed attempt is not answered, the reminder becomes `no_response`.** A call that *failed* counts like an unanswered one. | `no_response` is an existing status meaning "every call attempt went unanswered". It is not a report and not "not taken". The attempt rows still show "Call failed" separately. |
| **Resolved reminders are never regenerated, reset or called again.** | The prompt's lifecycle rule. A repeated request for an attempt that already exists is checked **before** the status, so a double click after "No response" is still a harmless repeat. |
| **Call attempts also require the schedule item to be active and verified** at the moment they are recorded. | "Only verified, active items create reminders or calls". A reminder that exists keeps existing, but is not called if its item stops being eligible. |
| **Invalid repeat days or time: the item is skipped and listed on the page; other items continue.** | One damaged row must not stop everyone else's reminders, and must not become a malformed reminder either. |
| **Dates and times stay Indian.** A reminder stores the Indian date and the clock text as typed, with no UTC conversion. | That is what `models.py` describes (`due_time` is copied from the schedule item). Only system timestamps are UTC. |
| **The page accepts dates from 30 days ago to 60 days ahead; the service accepts any 31-day range.** | A typo guard (reminders cannot be deleted yet). The service stays free of it so tests can use any date. |
| **The attempt dropdown starts on "Choose..."** | A careless click must not record that an elder answered. |
| **The limit of two comes from `settings.max_call_attempts`**, read when used. | One source for the number. A test changes the setting to prove the code uses it. |

## What this milestone does not do

No telephone call, no scheduler, no speech, no rule engine or report (Milestone 4), no notification when a
reminder becomes "No response" (Milestone 7), no inbound call, no editing or deleting of schedules or reminders,
no login. Voice-response classification and intake confirmation are not built.

# Milestone 3 test report

Everything below was run for real in the environment named here. **Nothing was run on Windows.**
Where something was not tested, it is listed under "Not tested".

## Environment

| | |
| --- | --- |
| Operating system | Ubuntu 24.04.5 LTS (Linux, x86_64), **not Windows** |
| Python | 3.12.3 |
| SQLite library | 3.45.1 |
| Libraries | exactly `requirements.txt`: fastapi 0.162.2, uvicorn 0.54.0, SQLAlchemy 2.1.8, Jinja2 3.1.6, python-dotenv 1.2.4, pytest 9.2.0, httpx2 2.16.0, python-multipart 0.0.33 (no library was added in Milestone 3) |
| Date of the runs | 12 to 14 November 2026 |

## Results of the test suite

| Check | Result |
| --- | --- |
| Milestone 2 tests on the **untouched** Milestone 2 files, before any M3 change | **169 passed** |
| Full suite on the final code, 5 runs in a row | **495 passed** each time (8.6 to 9.8 seconds) |
| Milestone 1 and 2 tests only, after Milestone 3 (`test_database.py`, `test_health.py`, `test_caregiver.py`) | **169 passed**, files byte-identical to your commit |
| The 46 Milestone 2 "required" checks (`pytest -k test_required_`) | **46 passed** |
| Full suite from a clean unzip of the zip into an empty folder, with a brand-new virtual environment and a fresh `pip install -r requirements.txt` | **495 passed** |

Tests per file: `test_database.py` 25 and `test_health.py` 4 (Milestone 1: 29), `test_caregiver.py` 140
(Milestone 2), and the new `test_reminders.py` 159, `test_attempts.py` 70, `test_reminders_page.py` 97
(Milestone 3: 326). Total 495. No existing test was removed or weakened.

## What the required test list is covered by

| Requirement from the prompt | Where it is tested |
| --- | --- |
| Active and verified generates; unverified none; inactive none; non-matching weekday none | `test_reminders.py` section A (also: mixed schedules; flags re-read at every run; no schedule row is changed; only reminders are created, never attempts, reports or notifications) |
| Correct weekday and time; several weekdays; every day; several medicines per elder | section B |
| Month change, year change, leap day and no leap day, midnight and 23:59, India's date rolling over at 18:30 UTC | section C and the `today_ist` tests |
| Repeated generation creates no duplicates; overlapping ranges; two or three identical schedule entries; identical entries with different days; resolved reminders never reset | section D |
| Duplicate protection at the moment of writing (insert re-checks the item) and by the database UNIQUE rule | section D |
| Several requests at the same moment (4 threads, with and without identical entries) | `test_requests_at_the_same_moment_never_create_duplicates` |
| Invalid repeat days or time never become a reminder and are reported; other items continue | section E |
| Failed run leaves no partial records (crash in the middle, failed commit, refused range) | section F |
| Records survive closing and reopening the database; existing M1/M2 records and pages still work | section G, `test_reminders_page.py` restart test |
| First attempt; second attempt; **third refused by the backend** (for every combination of first two outcomes, any number above the limit, repeated asking, a stray row in the file); attempt numbers correct and per reminder | `test_attempts.py` |
| Repeated requests never add an attempt (same request 2 and 10 times; after "No response"; different outcome or channel refused; collision with another request handled; 4 and 4 simultaneous requests) | `test_attempts.py` |
| Attempts stay linked to the right reminder; timestamps consistent; a failed save leaves nothing | `test_attempts.py` |
| The limit really comes from the setting; a larger setting allows more | `test_attempts.py` |
| The page and its addresses: wrong dates, double submit, a third attempt sent straight to the backend (HTTP 409), unknown reminder (404), database error shows a friendly page (503) and saves nothing, text typed by a person cannot inject HTML, no outcome is pre-selected | `test_reminders_page.py` |
| No table was changed | `test_milestone_3_did_not_change_any_table` |

## Mutation checks (do the tests catch real mistakes?)

On throw-away copies, **57 deliberate bugs** were put into the new code one at a time (for example: unverified or
inactive items accepted, weekday off by one, the end date left out, the duplicate-entry check removed, rollback
removed, the limit changed to three, a retry allowed after an answered call, a repeated request recorded twice,
"verified" in a status label, UTC date instead of India's date). The suite was run for each.

- First run: **56 of 57 caught.** The survivor was the "same item, same date" check. That revealed a missing
  test (a reminder for the same item and date but with a different time). The test
  `test_a_reminder_with_another_time_still_blocks_...` was added, and then **57 of 57 were caught**.
- This shows the tests are sensitive to these 57 mistakes. It does not prove there are no other bugs: the 57 were
  chosen by me.

## Checks with the real server (Linux, not Windows)

1. **Upgrade test.** A database was created by the **real, unchanged Milestone 2 server** (your commit): 2 elders,
   3 medicines, 5 schedule items (verified, an identical entry typed twice, an unverified one). The Milestone 3
   server was then started on that same file.
   - Creating reminders for 12 to 18 Nov: `16 created, 7 duplicate entries suppressed, 1 item ignored`
     (7 + 7 + 2 = 16 by hand). Running it again: `0 created, 16 already existed`.
   - Attempts through HTTP: attempt 1 saved (303); the same attempt again recognised, nothing saved (303);
     attempt 2 saved, reminder became `no_response`; attempt 3 refused with **HTTP 409** and the message
     "A reminder can have at most 2 call attempts"; unknown reminder: HTTP 404. Final rows: 2 attempts,
     0 reports, 0 notifications, 0 duplicate (medicine, date, time) groups.
   - **The server was stopped and started again** (confirmed by the two server logs: first process finished,
     second process started): the reminders, both attempts, the `no_response` status and the refusal of attempt 3
     were all still there, and creating again made 0.
   - The elders, medicines and schedule items were **identical row by row** to a copy taken before Milestone 3 touched the
     file; the definitions of all 12 objects in the database file (tables, indexes and triggers) were **identical** before and after;
     `PRAGMA integrity_check` returned `ok` and `foreign_key_check` found 0 problems.
2. **Six separate operating-system processes** (not threads) created reminders for 12 to 18 Nov at the same instant
   on a copy of that database: exactly one process created the 16 reminders, the other five created 0, there were
   no errors and no duplicates. Six processes recording attempt 1 of the same reminder at the same instant: exactly
   one attempt row, one process reported "created", five reported "already recorded", no errors.
3. **Clean-unzip run of the README's own manual check** (default database, `uvicorn app.main:app --reload`):
   startup completed with no error; `/health` ok; `/`, `/elders/1`, `/reminders` open; the demo gave
   `created 1, ignored 1`, then `created 0, already existed 1`; two missed attempts gave
   "No response (calls not answered)" with no further form; the address `?date=2026-13-45` gave HTTP 422 with
   "That date is not valid"; after a restart everything was still there and attempt 3 was still refused (409).
   Naming a new file in `.env` (`DATABASE_URL=sqlite:///data/demo2.db`) started an empty database and left
   the old file unchanged (checksum compared). `git init` and `git add .` listed 38 files and none of `.env`,
   `.venv` or `data/*.db`.
   This check was made on the build immediately before `M3_CHANGELOG.md` and `M3_TEST_REPORT.md` were added to
   the zip; the code is identical.
4. The Reminders page was opened in a headless Chromium browser and looked at as a screenshot.

## Problems found and fixed while building (honest log)

- A script of mine inserted text all over `home.html` (it searched for the wrong end marker). Six existing
  Milestone 2 tests failed at once and caught it; the file was restored from your commit and edited properly.
- One new test failed because its "stale copy" of a schedule item was refreshed by the very update meant to make it stale
  (a mistake in the test, not in the code). Another assumed a `created_at` column on `call_attempts` that does not exist.
  Both tests were corrected.
- The first version of the attempt form started on "Answered", so a careless click could record a call that never
  happened. It now starts on "Choose..." and a test keeps it that way.
- A repeated request for an attempt that is still "in progress" would have said `recorded as "None"`. The message was fixed.

## Not tested

- **Windows and PowerShell.** Not run by me. The code avoids Windows-specific pitfalls that I know of (database paths
  are written with forward slashes, no `%-d` date formats, temporary database files are closed in the tests),
  but that is not proof. If any test fails on your laptop, send the first failure message.
- **A person clicking in a real browser.** Forms were posted with `curl` and with the test client; only the look of the
  page was checked in a headless browser.
- **Real phone calls, a scheduler, speech, notifications.** They do not exist yet.
- **Large data and heavy load.** The largest real run was 16 reminders; the tests use at most a few dozen.
- **Other Python or SQLite versions** than the ones above, and files on a network drive.
- **A database-level block** on a third attempt or on duplicates from two different schedule items: not built (it would change a
  table; see `M3_CHANGELOG.md`). A program that writes straight into the database file can skip those two rules.

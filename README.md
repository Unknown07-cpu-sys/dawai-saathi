# Dawai Saathi

A phone-call companion that helps seniors keep track of their daily medicines.
A caregiver enters and verifies the medicine schedule. The system reminds the senior,
records what the senior **reports**, and alerts the caregiver when help is needed.

This is a student hackathon prototype. It uses **fictional demo data only**.
It is a reminder and record-keeping tool. It does not verify that medicine was taken,
and it never gives medical advice.

## Hackathon Round 2: run the voice-first prototype with one command

**Theme: healthcare access.** An elder answers a medicine reminder by **speaking** (Hindi). No app, no typing, no secret key.

```
docker compose up --build
```

Then open **http://localhost:3000**. The first screen is the caregiver dashboard with a big **Try the voice phone** button
(or go straight to http://localhost:3000/voice). A fictional elder ("Kamla Devi (demo)") with three caregiver-verified
reminders is added automatically on the first start. **No `.env` file and no API key are needed.** To stop: `Ctrl+C`,
then `docker compose down`. **Never add `-v`:** it deletes the database volume, which now holds the caregiver accounts and all records.

### Sign in (real-product step R1)

Every page now needs a caregiver account. The first screen is **Sign in**.

- **First time:** click **Create a caregiver account** (use a made-up name and an email like `rohan@example.com`, and a password of 10+ characters).
  On a database that already had the demo elder, the **first** account that registers becomes the owner of that elder; later accounts start empty
  and see only their own elders. Another caregiver can never open your elder's pages, even by typing the address (they get "Not found").
- **Sign out** (button in the page header, next to "Signed in as ...") ends every login of that caregiver on every browser.
- Passwords are stored only as a salted scrypt hash. The login cookie is signed with `SESSION_SECRET`. Leave it empty for the local demo (a
  random one is made at each start, so you sign in again after a restart). To keep logins, put your own long secret in `.env`
  (`python -c "import secrets; print(secrets.token_urlsafe(48))"`). With `APP_ENV=production` the app refuses to start without a strong one.
- Existing databases are upgraded automatically and safely (a new `caregivers` table and an `elders.caregiver_id` column; no row is lost).
- No "forgot password" yet, and anyone can register: fine on one laptop with fictional data, **not** for a public server.
- Details, decisions and the Windows test checklist: `R1_REPORT.md`.

### Try it (2 minutes)

0. Sign in (or create an account, see above).
1. Open **Voice phone** and press **Ring** on the 8:00 BP reminder, then **Pick up**.
2. The phone speaks the reminder in Hindi. Tap **Tap and speak** (Chrome or Edge, allow the microphone) and say
   *"Haan, le li"*, *"Abhi nahi"*, *"Dobara batao"*, *"Mujhe samajh nahi aaya"*, *"Maine BP wali goli li kya?"* or *"Mujhe madad chahiye"*.
   Hindi script (`हाँ ले ली`) works too. No microphone? The example buttons and the text box send the same words
   (they are labelled **typed**, so a typed answer is never confused with a spoken one).
3. See the saved records under the phone and on **Activity**: what the elder *reported*, each call attempt, and the
   caregiver notes (dashboard only, always "pending": nobody is contacted).
4. Open **Activity** in a second tab: it refreshes by itself every 5 seconds and shows the **daily summary for the caregiver**
   (counts, one line per reminder, notes). Want to repeat the demo? Use the **Tomorrow (practice)** tab on the voice phone for a fresh
   set of reminders; saved reports are never erased.
5. On another reminder press **Ring**, then **Do not answer**, twice: after two missed calls the reminder becomes
   "No response" and one caregiver note is added. A missed call is never recorded as "not taken".

### Automatic calls (real-product step R2)

Start with `DIALLER_ENABLED=1` (Docker: `DIALLER_ENABLED=1 docker compose up --build`; PowerShell: `$env:DIALLER_ENABLED = "1"`) and
reminders **ring by themselves**: at the due time the `/voice` page shows an *Incoming call* banner with a ring sound (tap the page once so the
browser allows sound). Not picked up within `RING_SECONDS` (60) -> recorded as "no answer"; after `RETRY_DELAY_SECONDS` (300) it rings once more;
not picked up again -> "No response" and one caregiver dashboard note. A missed call is never a report and never "not taken". If the system was
off at the due time (`LATE_GRACE_SECONDS`), nothing is recorded because no call was made. To try it, add a schedule a minute or two ahead on the
dashboard, or set a short `RING_SECONDS` / `RETRY_DELAY_SECONDS`. Code: `app/services/dialler.py`.

### What is real and what is simulated

| Part | In this prototype |
|---|---|
| Listening (speech to text) | Real: the browser's own speech recognition (`hi-IN`). No key. |
| Speaking (text to speech) | Real: the browser's own `speechSynthesis` (`hi-IN`). No key. |
| Understanding the answer | Real: a deterministic, rule-based classifier (`app/services/intent.py`), no AI model, no cost. |
| Records | Real: SQLite. Reports are append-only; only the words heard are stored, never audio. |
| The phone call | **Simulated** in the browser. No real telephone call is made. |
| Caregiver alert | **Dashboard note only.** No SMS, WhatsApp or call is sent. |
| Sarvam AI voice | Not used yet. The page shows **"key not set"**; the app works without it. |

Safety rules kept everywhere: the app records what the elder **reported** and never says "verified"; it gives no medical
advice; a bare "haan", a question, or a different medicine is never saved as "taken"; a help request is always saved and is
shown to the caregiver (and the reply tells the elder to call 112 in an emergency).

### Run without Docker (Windows PowerShell, from this folder)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:SEED_DEMO_DATA = "1"
python -m uvicorn app.main:app --port 3000
```

Run the tests with `python -m pytest -q`. On Linux with Python 3.12 the full suite gives **6281 passed** (R1). The Windows and Docker runs of R1
have **not** been verified yet. Every test uses its own throw-away database; none touches `data\dawai.db`.

### Where the hackathon code is

| File | Purpose |
|---|---|
| `app/services/voice.py` | The conversation: pick-up, classify the answer, save the report, answer "did I take it?" from the records |
| `app/routes/voice.py` | The `/voice` and `/activity` pages and the JSON the phone talks to |
| `app/static/voice.js` | The browser side: microphone, speech, chat bubbles |
| `app/services/demo_data.py` | The fictional elder and today's reminders |
| `app/services/intent.py`, `lexicon.py`, `reply_text.py` | Rule-based understanding and the fixed Hindi replies |
| `Dockerfile`, `docker-compose.yml`, `.env.example` | One-command start; no secrets |
| `app/services/dialler.py` | The automatic dialler: ring windows, no-answer, retry, no response |
| `app/services/summary.py` | The caregiver daily summary (built only from saved records) |
| `app/security.py`, `app/services/auth.py`, `app/routes/auth.py` | R1: sign-in cookie, CSRF, password hashing, register/login/logout, login throttle |
| `app/services/ownership.py` | R1: "does this record belong to this caregiver?" Used by every service; foreign and missing records both give 404 |
| `app/migrations.py` | R1: safe, repeatable upgrade of an existing database (never deletes or recreates) |
| `tests/test_voice.py`, `tests/test_summary.py`, `tests/test_dialler.py` | 95 tests for the voice flow, summary, practice days, pages and Docker files |

### Known limits (honest list)

- Browser speech recognition works in Chrome and Edge on `localhost` or HTTPS, and needs an internet connection in those browsers.
- Hindi only. Marathi will be added only after a Marathi-speaking reviewer has checked every phrase.
- Some unusual spellings of "not taken" or sentences about another person can be misread by the rule engine
  (see `M4_STAGE2_REPORT.md`). That is why every answer is shown back to the elder and stored as "reported".
- Sign-in exists (R1), but registration is open to anyone, there is no password reset, and the login throttle is in memory only. Fine for a
  fictional-data demo on one laptop; restrict registration and use HTTPS before any public deployment.
- **Not safe for real elders.** The rule engine can still save a wrong "taken" for `maine ni le li`, `dadi ne le li`, `papa ne goli le li`,
  `sugar goli le li` (and a bare `le li` needs a decision). A native Hindi reviewer and separate classifier work are required first
  (details in `R1_REPORT.md`, section 7). `lexicon.py` has deliberately not been changed.
- No real telephony yet (needs a paid provider and Indian regulatory steps). No real caregiver messaging yet.

---

**Everything below this line is the older Milestone 3 guide, kept for history (its test counts and "no login" remarks are out of date).
The current work is on branch `real-product`: R1 (sign-in and ownership) and R2 (automatic dialler) are built. See `R1_REPORT.md` and
`ROADMAP_REAL_PRODUCT.md`.**

**Old stage: Milestone 3 of 9 (reminder engine).** On top of the caregiver dashboard (Milestone 2),
the new **Reminders** page turns every **verified, active** schedule into reminder records, one per
medicine and date, and keeps track of up to **two simulated call attempts** per reminder.
Nothing makes a real call, sends a message, listens to anyone, or reads a prescription yet.
The rule engine, the phone simulator, notifications and voice features come in later milestones.

## What you need

- Windows with **PowerShell**
- **Python 3.12** (tested version family; a newer Python is untested)
- Internet, only for the one-time `pip install`

Milestone 3 needs no account, no API key and no payment. It adds **no new library** and **changes no table**.

## First-time setup (PowerShell, from the project folder)

The project folder is the one that contains `requirements.txt`, `app` and `tests`.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

If `Activate.ps1` is blocked ("running scripts is disabled on this system"), run this once
and answer `Y`, then repeat the activate line:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### Already have Milestone 2 set up?

Your data is safe: Milestone 3 changes **no table**, so `data\dawai.db` is used exactly as it is.
Nothing in these steps deletes anything.

1. **Optional but recommended: make a backup copy first** (stop the server with Ctrl + C if it is running):

   ```powershell
   Copy-Item data\dawai.db data\dawai.backup.db
   ```

   (`.gitignore` already keeps every `data\*.db` file out of GitHub.)
2. Copy the Milestone 3 files over your project folder and choose **Replace** when Windows asks.
   The zip contains no `.env`, no `.venv` and no database, so those stay as they are.
3. Activate the environment and run `pip install -r requirements.txt` once more
   (it finds nothing new to install; running it is harmless).
4. Run `pytest` and start the app as described below.

## Every time you open a new PowerShell window

Go to the project folder and activate the environment again. The prompt then starts with `(.venv)`.

```powershell
cd C:\path\to\dawai-saathi
.venv\Scripts\Activate.ps1
```

## Run the tests

```powershell
pytest
```

Expected last line: **`495 passed`** (the time differs).
That is the 169 tests of Milestones 1 and 2 (29 + 140, all unchanged) plus 326 new ones.

What the tests do and do not cover:

- Every test gets its own throw-away database in memory, so tests never touch `data\dawai.db`.
  A few tests use a real temporary file on purpose (restart, and several requests at the same moment).
- The tests use FastAPI's `TestClient` **without** its startup step. They do **not** run the
  app's startup code (the `lifespan` in `app/main.py`, which creates the real tables).
  A green `pytest` therefore does **not** prove that the real server starts.
- The "restart" tests close one database connection and open a new one on the same file.
  That is a close copy of a restart, not a real one.
- That is why the manual checks below are **mandatory**.

## Start the app

```powershell
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 in your browser (type `http://`, not `https://`).
Stop the server with **Ctrl + C**.

## Using the Reminders page (a three-minute demo)

1. Add a fictional elder, a medicine and schedule items as in Milestone 2: on the dashboard click
   **Add a new elder** (for example "Dadaji", `+910000000001`, tick the consent box), then add a medicine
   such as "BP wali dawa", then add a schedule item with a time such as `08:30` and **every day ticked**.
   Tick "I have checked this schedule..." and type who checked it, so the item is saved as **Verified**.
   Add a second item and leave that box empty, so it is saved as **UNVERIFIED**.
2. Click **Reminders** in the top menu. The page opens on today's date in India.
3. In **Create reminders from schedules** leave both dates on today (or pick up to 31 days) and press
   **Create reminders**. The box that appears says how many reminders were created, how many already
   existed, and how many schedule items were ignored. The unverified item is **ignored**: it never makes a reminder.
4. Press **Create reminders** again. Nothing new is created ("0 new reminder(s) created").
5. In the list, under **Record an attempt**, choose **No answer** and press **Record**.
   The attempt appears. The form now offers **Attempt 2 of 2**.
6. Choose **No answer** again and press **Record**. The reminder becomes **No response (calls not answered)**
   and the page says **Both call attempts have been used.** There is no button for a third attempt.
7. No real call is made. Attempts are entered by hand, to test the rules.

## Mandatory completion check for Milestone 3 (do this by hand)

Milestone 3 is finished only when `pytest` passes **and** all of these are true:

1. `pytest` ends with `495 passed`.
2. `uvicorn app.main:app --reload` prints `Application startup complete.` and no error.
3. http://127.0.0.1:8000/health shows `{"status":"ok","database":"ok"}`.
4. The dashboard (`/`), an elder's page (for example `/elders/1`) and the Reminders page (`/reminders`) all open.
   Your Milestone 2 elders, medicines and schedules are still there.
5. Follow the demo above. After step 3 the result box shows `1` created (one verified item, one day) and
   `1` ignored (the unverified item).
6. After step 4 the box shows `0` created and `1` already existed.
7. After step 6 the reminder shows **No response (calls not answered)** and no further form.
8. Type a wrong date such as `2026-13-45` into the address bar as `http://127.0.0.1:8000/reminders?date=2026-13-45`.
   The page must say **That date is not valid** and show today instead.
9. **Restart check.** Press **Ctrl + C**, wait until the prompt returns, run `uvicorn app.main:app --reload`
   again and open `/reminders`. The reminder, its two attempts and its "No response" status are still there.
10. After `git init` and `git add .`, `git status` does **not** list `.env`, `.venv` or any `data\*.db` file.

## Start with an empty demo database (without deleting anything)

Your current database file is never touched by this. Stop the server, open `.env` in a text editor and add a
line with a **new file name**:

```
DATABASE_URL=sqlite:///data/demo2.db
```

The next start creates an empty database in `data\demo2.db`. To go back to your old data, remove that line
from `.env` (or put `#` in front of it). Both files stay on your computer.

## What the database enforces, what the forms and services enforce

Do **not** assume a rule is already protected unless the table says so. "Database" rules hold even if
our code has a bug. "Service" rules hold for everything that goes through our code (the pages and the
reminder engine). Another program that writes to the database file would skip them.

| Rule | Database | Forms / services | Tested by |
| --- | --- | --- | --- |
| A row cannot point to a row that does not exist (foreign keys) | **Yes** (switched on in `app/db.py`) | - | M1 |
| Allowed values: language, occurrence status, call channel and outcome, report type and source, notification kind, channel and delivery status | **Yes** (CHECK rules) | Language is also checked by the form | M1, M2 |
| A schedule time is `HH:MM` from 00:00 to 23:59 | **Yes** | **Yes**, refused with a message before saving | M1, M2, M3 (the two rules are compared) |
| A schedule item marked "verified" has `verified_by` and `verified_at` | **Yes** | **Yes** | M1, M2 |
| A schedule item belongs to a medicine of the same elder | **No** | **Yes** (the form lists only this elder's medicines, and the service checks again) | M2 |
| Consent is ticked before a profile is saved | **No** | **Yes** | M2 |
| Format of `repeat_days` (days 0 to 6) and of phone numbers | **No** | **Yes** for the dashboard forms. The reminder engine also re-checks `repeat_days` and the time and **skips and reports** an item whose data is not valid | M2, M3 |
| One reminder per schedule item per date | **Yes** (UNIQUE) | **Yes**: created only if missing, in one SQL statement | M1, M3 |
| The same medicine at the same time on the same date gets one reminder, even if the schedule entry was typed twice | **No** | **Yes**, in the same SQL statement | M3 |
| Only **verified, active** schedule items create reminders or allow call attempts | **No** | **Yes** (the reminder engine; the insert statement re-checks at the moment it writes) | M3 |
| At most two call attempts per reminder (first try plus one retry) | **No** (only "one number per reminder" and "number 1 or more") | **Yes**, the backend refuses the third | M3 |
| One attempt number per reminder | **Yes** (UNIQUE) | **Yes**: a repeated request is recognised and saves nothing | M1, M3 |
| A resolved reminder is never created again and never called again | **No** | **Yes** | M3 |
| A missed call never becomes a report or a "not taken" status | **No** | **Yes** (a missed call only leads to "no_response") | M3 |
| Reports cannot be edited or deleted; a correction is a new row | **Yes** (two triggers) | - | M1 (M4 builds the correction feature) |
| The same notification cannot be saved twice | **Yes**, if the same `dedupe_key` is used | - | M1 (M7 builds the key) |
| A report matches its occurrence and call attempt; the occurrence status follows the newest report | **No** | - (**M4 report service**) | - |
| A bare "haan" is never "taken"; confusion and help are checked first | **No** | - (**M4 rule engine**) | - |
| The inbound history feature only reads and never writes | **No** | - (**M6**) | - |
| A notification says "delivered" only if it was delivered | **No** | - (**M7**) | - |

"Verified" on a schedule means only that the caregiver says they checked it. The system does not
check it, and it never calls an elder's report "verified".

## How the reminder engine decides (in plain words)

- **Who gets a reminder:** a schedule item that is **active and verified**. An unverified or inactive item
  never does. Both flags are checked when the item is read **and again** at the moment the reminder is saved.
- **Which dates:** the dates you choose (at most 31 days at a time), on the weekdays the item repeats
  (Monday = 0 ... Sunday = 6). Dates and times are **Indian time**. A reminder keeps the Indian date and
  the time as typed in the schedule ("08:30" stays "08:30"); nothing is converted to UTC for them.
  "Today" is the date in India right now (it changes at 18:30 UTC).
- **No duplicates:** running it again, or twice at once, creates nothing twice. If the same schedule entry
  was typed twice, the oldest entry owns the reminder and the second one is reported as a
  "duplicate entry", not created. The same medicine at two different times, or two different medicines at
  the same time, are different reminders on purpose.
- **Never changed:** an existing reminder is never created again, reset or edited by generation. A reminder
  the elder already answered keeps its status.
- **Call attempts:** at most **2** per reminder. Attempt 1 first, then attempt 2 only if attempt 1 was not
  answered (or failed). The third is refused by the backend even if a request skips the page.
  Sending the same attempt twice records it once. Sending the same attempt number with a different outcome is refused.
- **Status:** a reminder starts as *Scheduled*. If the last allowed attempt is not answered it becomes
  *No response (calls not answered)*. An answered call leaves it *Scheduled*: what the elder said is
  Milestone 4's job. A missed call is never a report and never "not taken".
- **Bad data:** a schedule item whose repeat days or time are not valid makes **no** reminders and is listed
  on the page. The other items are not held back.
- **All or nothing:** one request saves everything or nothing. If anything fails, it is rolled back.

## Known limits of Milestone 3 (on purpose)

- **Nothing runs by itself.** Reminders are created when someone presses **Create reminders**. There is no
  scheduler yet, and nothing calls anyone. The attempts are simulated by hand.
- **No alert is sent** when a reminder becomes "No response". Notifications are Milestone 7.
- **Past and future dates:** the page accepts dates from 30 days ago to 60 days ahead (a guard against typing 2062
  for 2026, because reminders cannot be deleted yet). A reminder for a day that has already passed stays
  "Scheduled" until an attempt is recorded for it.
- **Reminders cannot be deleted or cancelled.** If a schedule item stops being active or verified, its existing
  reminders stay in the list, but no call attempt can be recorded for them and no new ones are created.
- **Two medicines with the same name** are two different medicines. Only the same medicine entry typed twice is
  recognised as a duplicate.
- The database alone does **not** stop a third attempt or a duplicate reminder for two different schedule
  items (see the table). The protection is in the reminder engine, so a program that writes straight into the
  database file would skip it. Adding a database-level guard would change a table and needs a migration; it is
  not done in this milestone.
- An existing schedule item still cannot be edited, deleted or verified later. To fix one, add a new item.
- (Milestone 3 wording.) There was no login then; R1 added one. Still: run it on one laptop with fictional data and do not put it
  on the internet with real data.
- Times typed in schedules are Indian Standard Time. Times stored by the system (consent, verification,
  attempts, creation) are kept in UTC and shown as IST.

## Folders

| Folder | What lives there |
| --- | --- |
| `app/` | The application code |
| `app/routes/` | Web addresses (pages and checks). Kept short. |
| `app/services/` | The logic: form checks, dashboard saving, and the reminder engine (`reminders.py`); the rule engine, speech and alerts later |
| `app/templates/` | HTML pages |
| `app/static/` | CSS (and later the phone simulator's JavaScript) |
| `data/` | The SQLite database file, created automatically (never uploaded to GitHub) |
| `tests/` | Automatic tests. Run them with `pytest`. |

The Milestone 3 files are listed in `M3_CHANGELOG.md`; the test results are in `M3_TEST_REPORT.md`.

## Secrets

Real keys go only in `.env`, which is listed in `.gitignore` and must never be uploaded
or pasted into a chat. `.env.example` shows the names of the settings with empty values.

## Common errors

| What you see | Fix |
| --- | --- |
| `python` is not recognized | Close and reopen PowerShell. If it still fails, install Python 3.12 and tick "Add python.exe to PATH". You can also try `py -m venv .venv` |
| `Activate.ps1 cannot be loaded ... running scripts is disabled` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, answer `Y`, activate again |
| `ModuleNotFoundError: No module named 'fastapi'` (or `sqlalchemy`) | The environment is not active. Run `.venv\Scripts\Activate.ps1`, then `pip install -r requirements.txt` |
| The browser shows "Internal Server Error" after you press Save, and PowerShell shows `The python-multipart library must be installed to use form parsing` | The library is missing. Activate the environment and run `pip install -r requirements.txt`, then start the server again |
| `ModuleNotFoundError: No module named 'app'` | You are not in the project folder. `cd` into the folder that contains `pytest.ini` |
| `uvicorn` is not recognized | Activate the environment, or run `python -m uvicorn app.main:app --reload` |
| The server will not start because the address is already in use (error 10048) | Use another port: `uvicorn app.main:app --reload --port 8001` and open `http://127.0.0.1:8001` |
| The browser cannot connect | The server window was closed, or the address starts with `https`. Start `uvicorn` again and use `http://127.0.0.1:8000` |
| The browser shows `{"detail":"Elder profile not found"}` or `{"detail":"Reminder not found"}` after you typed an address like `/elders/7` | That elder or reminder does not exist in the database file that is in use (for example after you changed `DATABASE_URL`). Go back to the dashboard |
| The Reminders page says **Please fix the messages below. Nothing was created.** | A date is empty, not a real date, outside the allowed days, or the range is longer than 31 days. Fix the date and press the button again. Nothing was saved |
| The page says **Nothing was saved. A reminder can have at most 2 call attempts** | This is the rule working. A reminder never gets a third attempt |
| The page says **...a retry is only for calls that were not answered** | Attempt 1 was recorded as "Answered", so there is nothing to retry |
| The page looks unstyled (plain text) | Press Ctrl + F5 to reload without the old stylesheet |

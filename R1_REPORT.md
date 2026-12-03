# R1 report: caregiver accounts, sign-in and data ownership

Branch: `real-product` only. `main` (the frozen hackathon submission, `60e0442`) was not touched.
Cost: Rs 0. No paid service, no new account, no external identity provider, no password-reset email.
Data: fictional only.

**Status in one line:** R1 is built and tested on Linux (Python 3.12, clean virtualenv: **6281 passed, 0 failed**) and
checked against a real running server. **Docker build and the Windows run are NOT yet verified** by the team.
**The product is NOT safe for real elders** (see "Not safe for real elders" below).

## 1. What R1 adds

| Need | What was built | Where |
|---|---|---|
| Caregiver accounts | `caregivers` table; register, sign in, sign out | `app/models.py`, `app/routes/auth.py`, `app/services/auth.py` |
| No plaintext passwords | Only a salted **scrypt** hash is stored (`scrypt$n$r$p$salt$hash`, 16-byte random salt, `hmac.compare_digest`). Python standard library, no extra package. The password is never stored, logged, or placed in a cookie | `app/services/auth.py` |
| Sessions | Signed cookie `dawai_session` (Starlette `SessionMiddleware` + `itsdangerous`). HttpOnly, SameSite=Lax, Secure by default in production, 8 h absolute lifetime. The cookie holds only caregiver id, epoch, issue time and CSRF token | `app/security.py` |
| Real sign-out | Signing out adds 1 to `caregivers.session_epoch`; every older cookie of that caregiver then stops working (proved by test and by a live check) | `app/security.py`, `app/services/auth.py` |
| Signing secret | `SESSION_SECRET` from the environment only. `APP_ENV=production` **refuses to start** without 32+ characters. Development makes a random per-run secret and warns. Never logged | `app/security.py` |
| CSRF | Token (form field `csrf_token` or header `X-CSRF-Token`) plus an Origin check on **every** POST/PUT/PATCH/DELETE, including login and register | `app/security.py` |
| Default deny | Every page and every `/api/` address needs a signed-in caregiver. Only `/health`, `/login`, `/register`, `/logout`, `/static` are public | `app/main.py` |
| Data ownership | `elders.caregiver_id`. Every service and route checks the owner in the **backend**, not by hiding links | `app/services/ownership.py` + every service |
| Safe migration | Existing R2 databases are upgraded in place, no row lost, nothing dropped or recreated | `app/migrations.py` |
| Old data | The **first** account ever registered takes over the elders that existed before accounts; later accounts start empty | `app/services/auth.py` |

## 2. Commits (all on `real-product`)

| Commit | What |
|---|---|
| `b5d975f` | Docker fix: the image now copies `Dockerfile`, `docker-compose.yml`, `.env.example` (R2's Windows test failed on this; the team verified R2 after it) |
| `1c6f154` | R1 implementation: code, tests, real-R2 database fixture, compose and `.env.example` |
| docs commit | This report, README, roadmap status |

## 3. Database migration

`app/migrations.py`, called from `init_db()` after `create_all()`. Idempotent. One transaction (all or nothing).

1. `CREATE TABLE caregivers` (only if missing).
2. `ALTER TABLE elders ADD COLUMN caregiver_id INTEGER REFERENCES caregivers(id)` (only if the column is missing; checked with `PRAGMA table_info`).
3. `CREATE INDEX IF NOT EXISTS ix_elders_caregiver_id`.

**Existing data is preserved.** Evidence:
- `tests/test_migration.py` (20 tests) loads a real dump of an R2 database (`tests/fixtures/legacy_r2_dump.sql`), upgrades it, and compares every row of the 7 old tables byte for byte. It also covers: running it twice, a half-done upgrade, the append-only triggers surviving, foreign-key and integrity checks, and the first-account claim (including atomic rollback).
- Live check on a copy of that dump with the real server: elders 1 → 1, medicines 3 → 3, schedule items 3 → 3, reminders 3 → 3, call attempts 4 → 4, reports 2 → 2, notifications 2 → 2. The old elder became owned by the first registered account.
- Nothing deletes or recreates a database. `docker compose down -v` is **never** needed and must **not** be used (it deletes the volume that holds accounts and data).

`elders.caregiver_id` is **nullable** on purpose (old rows have no owner until the first account claims them). An elder with no owner is **inert**: invisible to every caregiver and never called by the dialler.

## 4. Protections (what a test proves)

- **No account, no data.** Walking every route of the app proves each non-public route redirects to `/login` (pages) or answers `401` JSON (`/api/*`).
- **Another caregiver's records are not reachable, and their existence is not leaked.** A foreign elder, medicine, schedule item, reminder, call attempt or report returns the **same 404 body** as one that does not exist, and the database is unchanged afterwards. This covers pages, forms, the JSON voice API and the activity feed.
- **`IS NULL` trap closed.** `owned_by()` returns "false" for a missing id, so an ownerless elder never matches "caregiver is NULL".
- **Dialler isolation.** The automatic dialler (R2) only rings elders that have an owner; each caregiver's `/voice` page lists only their own ringing calls. R2 behaviour for owned elders is unchanged (its 27 tests pass).
- **CSRF** on every unsafe request; a foreign or `null` Origin is refused.
- **Open redirect blocked** (`?next=` accepts only a path on this site).
- **Login errors are generic** ("The email or the password is not correct."); unknown emails take about as long as known ones.
- **Throttle:** 5 wrong passwords per 15 minutes per (address, email), 20 per address.
- **Headers:** `Cache-Control: no-store`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`. `/docs`, `/redoc`, `/openapi.json` are switched off.
- **Mutation checks:** 25 deliberate breakages of the new code (remove a check, flip a condition, unprotect a router) were each caught by at least one test. One candidate (unprotecting only the voice router) turned out to be an *equivalent mutant*, because those endpoints also need the owner object; it was replaced by one on the elders router, which was caught.

## 5. Tests

| Run | Result |
|---|---|
| Linux, **clean Python 3.12.3 venv built only from `requirements.txt`** | **6281 passed, 0 failed** (about 60 s) |
| New tests | `test_auth` 95, `test_csrf` 30, `test_ownership` 76, `test_migration` 20 = **221 new**; the 6060 older tests were updated only to sign in as an owner |
| Isolation | Every test uses its own throw-away database. No test touches the real `data/dawai.db` |
| Live check (real `uvicorn`, `curl` with a cookie jar) | register claims the old elder; second account sees nothing and gets 404 on elder 1; no CSRF token gives 403; logout kills the old cookie; wrong password 401, right password 303; the server log contains no password |
| Docker-style environment (empty `SESSION_SECRET`, `APP_ENV`, `SESSION_COOKIE_SECURE`) | App starts, `/health` 200, `/` redirects to sign in |
| `APP_ENV=production` with no or short secret | App refuses to start (checked) |

**Not run, so UNVERIFIED:** `docker build`, `docker compose up`, the tests inside the Docker image, anything on Windows, a real browser with a real login, the sign-in pages in Edge/Chrome. The Linux sandbox has no Docker daemon.

## 6. Decisions and deviations the team should know about

1. **Extra column `caregivers.session_epoch`.** Beyond the minimum fields (email, name, hash, created). Needed so that Sign out really ends every cookie. Without it a copied cookie would keep working until it expired.
2. **Sign out signs out every device of that caregiver.** A consequence of 1.
3. **Open registration.** Anyone who can open the page can create an account. The first account on an upgraded database takes over the old (fictional) elders. Fine on one laptop; **must be restricted (invite code or admin approval) before any public deployment.**
4. **Login throttle is in memory.** It resets when the server restarts and is per process. It slows guessing; it is not a firewall.
5. **No password reset and no "forgot password".** Out of scope for R1 by instruction. A caregiver who forgets a password has no self-service way back.
6. **Cookie `Secure` flag.** On by default only when `APP_ENV=production`. Over plain `http://localhost` it is off, so sign-in works in development. Production therefore needs HTTPS.
7. **Random development secret.** If `SESSION_SECRET` is empty, everyone must sign in again after every restart. Put your own in `.env` to keep logins.
8. **Demo elder.** At first start the app adds one fictional elder only when there is no elder and no caregiver; the first registered caregiver takes it over. The **Add the demo elder** button gives the signed-in caregiver their own separate copy, once. No duplicates are ever made for one caregiver.
9. **Renamed tests.** `test_all_eight_tables_exist` and `test_the_tables_are_exactly_the_expected_ones` were updated for the new table and column (not weakened: they still list the exact expected columns).
10. **Route-walk tests depend on the pinned FastAPI version** (0.162.2 keeps included routers lazy; the tests use `effective_route_contexts()`). Upgrading FastAPI may need a small change to `tests/test_auth.py` helpers.
11. **One small pre-existing flaky test was fixed** (`test_caregiver.py`: it searched the whole page for a clock time; it now searches only the schedule section).

## 7. Unresolved: the classifier and lexicon (NOT fixed, on instruction)

`app/services/lexicon.py`, `intent.py` and `reply_text.py` are **unchanged** (empty diff). These phrases were run again on 3 Dec 2026 and are **still saved as `reported_taken`**:

| Phrase | What it really means | Result now |
|---|---|---|
| `maine ni le li` | "I did not take it" (spelling "ni" for "nahi") | `reported_taken` (**wrong**) |
| `dadi ne le li` | "Grandma took it" (someone else) | `reported_taken` (**wrong**) |
| `papa ne goli le li` | "Dad took the tablet" (someone else) | `reported_taken` (**wrong**) |
| `sugar goli le li` | A different medicine from the one being reminded | `reported_taken` (**wrong**) |
| `le li` | Bare "took it", no medicine and no subject | `reported_taken` (needs a reviewer's decision) |

Control: `maine nahi le li` → `reported_not_taken` (correct); `haan le li` → `reported_taken` (correct).

A wrong "taken" record is the most dangerous mistake this product can make, because a caregiver may believe a dose was taken.

### Not safe for real elders. What must happen first

1. A **native Hindi speaker** reviews every phrase in `lexicon.py` (negation spellings, third-person sentences, other medicines, bare answers) and signs off on the expected result for each.
2. **Separate classifier work**, reviewed as its own change: fix at least the four wrong cases above, add the reviewed phrases as permanent tests, and keep the rule "when unsure, ask again, never save `taken`".
3. R3 privacy basics (notice, export, erase), R4 real caregiver alerts (today notes are dashboard-only and "pending"), HTTPS hosting, and restricted registration (item 3 above).
4. Informed consent from the real elder and family, and a check of the Indian telephony and health-data rules before real calls (R7).

Until all four are done, use fictional people only.

## 8. What still needs manual Windows testing

Run these yourselves (commands are in section 9) and write down the result:

1. `docker compose up --build` completes; open http://localhost:3000; you land on the **sign-in** page.
2. Register the first account. You land on the dashboard with a "claimed" notice and **one** Kamla Devi (demo). No second demo elder.
3. Open a private window, register a **second** account. Its dashboard is empty. Typing `http://localhost:3000/elders/1` shows "Not found".
4. In window 1: Ring, Pick up, say or type "haan le li" on the voice phone. The report is saved. Window 2's Activity page shows nothing of it.
5. **Sign out** in window 1; the Back button must not show the dashboard again.
6. Restart (`Ctrl+C`, `docker compose up`) **without** `down -v`. Accounts and the saved report are still there. (Without your own `SESSION_SECRET` you sign in again; that is expected.)
7. R2 still works: `DIALLER_ENABLED=1`, add a schedule a minute ahead, it rings, no answer after `RING_SECONDS`, retry, then "No response".
8. Inside Docker, run the tests in a throw-away container that has **no data volume** (command in section 9). Write down the last line. Expected: `6281 passed`.
9. Microphone and Hindi voice in Chrome or Edge still work after signing in.

## 9. Commands for the Windows laptop (PowerShell, in the project folder)

```powershell
git fetch origin
git checkout real-product
git pull origin real-product
docker compose up --build
```

Run the tests in Docker (a second PowerShell window). This builds the same image and runs the tests in a throw-away
container with **no data volume**, so your real database is never involved:

```powershell
docker build -t dawai-saathi-test .
docker run --rm dawai-saathi-test python -m pytest -q
```

Optional: keep logins across restarts and make a strong secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
# put it in a file named .env  as:  SESSION_SECRET=<the long text>
```

Stop with `Ctrl+C`, then `docker compose down`. **Never** add `-v`: it deletes the database volume, including accounts.

## 10. Files changed in R1 (`1c6f154`, 49 files)

New: `app/migrations.py`, `app/routes/auth.py`, `app/security.py`, `app/services/auth.py`, `app/services/ownership.py`,
`app/templates/error.html`, `login.html`, `register.html`, `tests/fixtures/legacy_r2_dump.sql`, `tests/helpers_auth.py`,
`tests/test_auth.py`, `tests/test_csrf.py`, `tests/test_migration.py`, `tests/test_ownership.py`.

Changed: `.env.example`, `docker-compose.yml`, `requirements.txt` (+`itsdangerous==2.2.0`), `app/config.py`, `app/db.py`, `app/main.py`,
`app/models.py`, `app/templating.py`, `app/routes/{elders,pages,reminders,voice}.py`,
`app/services/{caregiver,demo_data,dialler,reminders,summary,voice}.py`, `app/static/{activity.js,style.css,voice.js}`,
`app/templates/{base,elder_detail,elder_form,home,reminders}.html`, and nine existing test files updated to sign in as an owner
(`conftest.py`, `helpers_reminders.py`, `test_caregiver.py`, `test_database.py`, `test_dialler.py`, `test_reminders.py`,
`test_reminders_page.py`, `test_summary.py`, `test_voice.py`).

Not changed: `lexicon.py`, `intent.py`, `reply_text.py`, anything on `main`.

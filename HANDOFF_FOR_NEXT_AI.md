# Hand-off: Dawai Saathi hackathon Round 2 (written Mon 30 Nov 2026)

You are taking over a working prototype. Read this file first, then `README.md` (top section).

## What this is
Voice-first medicine-reminder companion for Indian elders (theme: healthcare access). The elder answers a reminder
**by speaking Hindi**; the app records what the elder *reported*. FastAPI + SQLAlchemy + SQLite + Jinja2. The browser does
speech-to-text and text-to-speech (Web Speech API, `hi-IN`), so **no API key is needed**.

## Hackathon requirements and where we stand
| Requirement | Status |
|---|---|
| Public GitHub repo | Repo `Unknown07-cpu-sys/dawai-saathi` is public. Hackathon code is on branch `hackathon-round2` (PR into `main`). **`main` must contain it before submitting** (judges clone the default branch). |
| `docker-compose.yml`, one command | Written: `docker compose up --build`. **NOT yet run on a machine with Docker** (the sandbox had no Docker daemon). Please run it once and open http://localhost:3000. |
| App on a port, shows the app (not a default page) | Port 3000. `/` = dashboard with a "Try the voice phone" button; `/voice` = the voice phone. Checked with `uvicorn` in a clean virtualenv with an empty environment: `/`, `/voice`, `/activity`, `/health` return 200. |
| Starts without secret keys / `.env` | Yes (checked as above). `SARVAM_API_KEY` is optional and shows "key not set". `.env.example` has placeholders only. |
| ~300+ lines of our own code | Yes: about 1,500 new lines this round (`voice.py`, `routes/voice.py`, `voice.js`, templates, tests, plus the rule-based classifier in `intent.py`). |
| Demo video (YouTube, <= 3 min) | **TODO by the team.** Suggested script below. |
| Pitch deck PDF (text, 4 parts) | **TODO by the team.** Outline below. |
| Live link (optional) | Not done. |

## Verified vs not verified
- Verified (run in the Linux sandbox): `python -m pytest -q` -> 6033 passed (includes 68 new tests in `tests/test_voice.py` and `tests/test_summary.py`);
  live server in a clean venv with an empty environment; a real headless Chromium click-through of Ring -> Pick up -> answers
  with no JavaScript errors; API flow with curl (taken, not taken, repeat, question, help, unclear x2, two missed calls).
- NOT verified: `docker compose up` itself; real microphone and Hindi voice quality in Chrome/Edge on a laptop (headless
  Chromium cannot listen); Windows run of the new code.

## How a call works (read these files in this order)
1. `app/services/demo_data.py` - fictional elder + 3 verified medicines; `ensure_today()` makes today's reminders.
2. `app/services/voice.py` - `start_call` (records an answered attempt, returns the Hindi reminder), `handle_reply`
   (classify -> save a report -> reply), `history_answer` ("Maine BP wali goli li kya?" - read-only), `record_no_answer`.
3. `app/services/intent.py` - `classify(text, medicine_name)` rule ladder R1..R10 (help first, even when negated).
4. `app/services/reply_text.py` - the approved fixed Hindi replies. `lexicon.py` is read-only (do not edit without the owner).
5. `app/routes/voice.py` - `/voice`, `/activity`, `POST /api/voice/{id}/pickup|reply|no-answer`, `GET /api/voice/{id}/state`.
6. `app/static/voice.js` - microphone, speech, chat bubbles (never uses innerHTML to insert text).

## Safety rules that must not be broken
Say "Elder reported ...", never "verified". No medical advice. Only fictional data. A bare "haan", a question, a repeat
request or another medicine is never saved as "taken". Help requests always raise a dashboard note (even when negated).
A missed call is never a report. Caregiver notes are dashboard-only and stay "pending" (nobody is contacted).
Audio is never stored. No real keys in git. Marathi only after a Marathi reviewer checks the phrases.

## Known issue (owner decision pending)
The rule engine can save a wrong `reported_taken` for unlisted spellings of negation, third-person subjects ("papa ne le li")
or unnamed other medicines. Fix needs `lexicon.py` changes - see `M4_STAGE2_REPORT.md`.

## Suggested 3-minute demo video
0:00 problem (elders miss medicines, apps are hard) -> 0:25 caregiver dashboard (`/`) -> 0:45 `/voice`: Ring, Pick up, speak
"Haan, le li" -> 1:20 ask "Maine BP wali goli li kya?" (answers from records, saves nothing) -> 1:40 "Mujhe madad chahiye"
(note on Activity page, reply says call 112) -> 2:10 unanswered calls x2 -> No response -> 2:30 `docker compose up` in one line,
no keys -> 2:50 safety: reported, never verified.

## Suggested pitch-deck outline (text only)
1. Problem and solution  2. Who it is for (elders on basic phones + family caregivers in India; how many users)
3. Dependencies and cost risk: browser speech (free) today; real calls need a paid telephony provider (India regulation,
per-minute cost); Sarvam AI for better Hindi/Marathi speech (pay-as-you-go); fallback = typed buttons and the rule engine
(no LLM cost)  4. Launch plan: family pilot of 10 elders, Maharashtra first, then Hindi belt; caregiver-paid.

## Added after the first push (branch `real-product`, not in the submitted `main`)
Caregiver daily summary (`app/services/summary.py`, shown on `/` and `/activity`), practice days (`/voice?day=YYYY-MM-DD`, today
to +3 days), live-refreshing Activity page (`app/static/activity.js`), "Hear again" button and a Hindi-voice hint on the voice phone.

## R2 automatic dialler (branch `real-product`)
`app/services/dialler.py` + loop in `app/main.py` (only when `DIALLER_ENABLED=1`) + `GET /api/voice/ringing` + incoming-call banner in
`voice.js`. Ring state is NOT stored: it is worked out from the clock and saved call attempts. No schema change, no new library.
Checked in the sandbox: 27 dialler tests, 7 hand-made code breakages (5 caught, 2 equivalent), and a real-browser run (rang at the due
time, unanswered -> "No answer", retry rang, pick-up, report saved, no JS errors). NOT run on Windows or with a real microphone.
See `ROADMAP_REAL_PRODUCT.md` for what comes next.

"""Tests for the hackathon voice phone: demo data, the voice conversation, the pages and the Docker files.

These tests use the fictional demo elder only. They never touch data/dawai.db and never need a secret key.
"""

import pathlib
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models import CallAttempt, Elder, ElderReport, Medicine, Notification, ReminderOccurrence, ScheduleItem
from app.services import demo_data, voice
from helpers_auth import DEFAULT_CAREGIVER_ID, ensure_caregiver, seed_owned_demo

ROOT = pathlib.Path(__file__).resolve().parent.parent


def fake_settings(key):
    """Just the settings the voice page reads, so a test can choose the Sarvam key."""
    return SimpleNamespace(sarvam_api_key=key, dialler_enabled=False, ring_seconds=60, retry_delay_seconds=300)


@pytest.fixture
def seeded(db):
    seed_owned_demo(db)  # the demo elder, owned by the default demo caregiver (R1)
    return db


def occurrence_ids(db):
    """{'08:00': id, '14:00': id, '20:00': id}"""
    rows = db.execute(select(ReminderOccurrence.due_time, ReminderOccurrence.id)).all()
    return {time: ident for time, ident in rows}


def count(db, model):
    db.expire_all()
    return db.scalar(select(func.count()).select_from(model))


def post(client, url, **body):
    return client.post(url, json=body)


def say(client, occurrence_id, text, source="text"):
    response = client.post(f"/api/voice/{occurrence_id}/reply", json={"text": text, "source": source})
    return response


def pick_up(client, occurrence_id):
    response = client.post(f"/api/voice/{occurrence_id}/pickup")
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------------------
# Demo data
# ---------------------------------------------------------------------------
def test_seed_creates_one_fictional_elder_with_three_verified_medicines(db):
    assert demo_data.seed_demo_data(db) is True  # the start-up seed: no caregiver yet, so the elder has no owner
    assert db.scalar(select(Elder)).caregiver_id is None
    assert count(db, Elder) == 1
    assert count(db, Medicine) == 3
    assert count(db, ScheduleItem) == 3
    elder = db.scalar(select(Elder))
    assert "demo" in elder.name.lower()
    assert elder.consent_given is True
    assert all(item.verified and item.active and item.verified_by for item in db.scalars(select(ScheduleItem)))


def test_seed_twice_adds_nothing(db):
    demo_data.seed_demo_data(db)
    assert demo_data.seed_demo_data(db) is False
    assert (count(db, Elder), count(db, Medicine), count(db, ScheduleItem)) == (1, 3, 3)


def test_seed_does_not_touch_an_app_that_already_has_an_elder(db):
    db.add(Elder(name="Someone", address_as="x", phone="+91 90000 00009", language="hi", caregiver_name="c"))
    db.commit()
    assert demo_data.seed_demo_data(db) is False
    assert count(db, Elder) == 1


def test_ensure_today_is_repeatable(seeded):
    assert count(seeded, ReminderOccurrence) == 3
    assert demo_data.ensure_today(seeded) == 0
    assert count(seeded, ReminderOccurrence) == 3


# ---------------------------------------------------------------------------
# Pages: they must show the app with no secret key and no data
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("url", ["/", "/voice", "/activity", "/health"])
def test_pages_open_on_an_empty_database(client, url):
    assert client.get(url).status_code == 200


def test_home_page_leads_to_the_voice_phone(client):
    html = client.get("/").text
    assert 'href="/voice"' in html
    assert "speaking" in html


def test_voice_page_says_key_not_set_and_lists_todays_calls(client, seeded, monkeypatch):
    monkeypatch.setattr("app.routes.voice.settings", fake_settings(""))
    html = client.get("/voice").text
    assert "key not set" in html
    assert html.count('class="call"') == 3
    assert "BP wali dawa" in html
    assert "/static/voice.js" in html


def test_voice_page_never_prints_the_key(client, seeded, monkeypatch):
    monkeypatch.setattr("app.routes.voice.settings", fake_settings("sk-SECRET-123"))
    html = client.get("/voice").text
    assert "sk-SECRET-123" not in html
    assert "Sarvam AI key: set" in html


def test_static_files_are_served(client):
    assert client.get("/static/voice.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_seed_endpoint_adds_the_demo_elder_once(client, db):
    first = client.post("/api/demo/seed").json()
    second = client.post("/api/demo/seed").json()
    assert first["seeded"] is True and first["reminders_created"] == 3
    assert second == {"seeded": False, "reminders_created": 0}


# ---------------------------------------------------------------------------
# Picking up
# ---------------------------------------------------------------------------
def test_pickup_records_one_answered_attempt_and_returns_the_reminder(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    data = pick_up(client, bp)
    assert "BP wali dawa" in data["greeting"]
    assert "सुबह 8:00 बजे" in data["greeting"]
    pick_up(client, bp)  # a second pickup of the same call adds nothing
    seeded.expire_all()
    attempts = seeded.scalars(select(CallAttempt)).all()
    assert len(attempts) == 1 and attempts[0].outcome == "answered" and attempts[0].channel == "simulator"


def test_reply_before_pickup_is_refused_and_saves_nothing(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    response = say(client, bp, "Haan, le li")
    assert response.status_code == 409
    assert count(seeded, ElderReport) == 0


# ---------------------------------------------------------------------------
# What the elder says
# ---------------------------------------------------------------------------
def test_taken_is_saved_as_reported_taken_with_the_words_heard(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    turn = say(client, bp, "Haan, le li", source="voice").json()
    assert turn["label"] == "reported_taken" and turn["saved"] is True
    assert turn["occurrence_status"] == "reported_taken"
    report = seeded.scalars(select(ElderReport)).one()
    assert report.report_type == "REPORTED_TAKEN"
    assert report.heard_text == "Haan, le li"
    assert report.source == "simulator_voice"
    assert report.matched_rule == "R8_taken"


def test_typed_answers_are_labelled_as_typed(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    say(client, bp, "Abhi nahi", source="text")
    assert seeded.scalars(select(ElderReport)).one().source == "simulator_text"


def test_abhi_nahi_is_reported_not_taken(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    turn = say(client, bp, "Abhi nahi").json()
    assert turn["report_type"] == "REPORTED_NOT_TAKEN"
    assert turn["occurrence_status"] == "reported_not_taken"


def test_devanagari_speech_works_like_latin_text(client, seeded):
    ids = occurrence_ids(seeded)
    pick_up(client, ids["08:00"])
    assert say(client, ids["08:00"], "हाँ ले ली", "voice").json()["report_type"] == "REPORTED_TAKEN"
    pick_up(client, ids["14:00"])
    assert say(client, ids["14:00"], "अभी नहीं", "voice").json()["report_type"] == "REPORTED_NOT_TAKEN"


@pytest.mark.parametrize("words", ["Hmm", "haan", "हां", "kuch bhi"])
def test_an_unclear_answer_is_never_taken(client, seeded, words):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    turn = say(client, bp, words).json()
    assert turn["report_type"] == "NEEDS_CLARIFICATION"
    assert turn["keep_listening"] is True
    assert turn["occurrence_status"] == "scheduled"  # still nothing reported


def test_unclear_twice_is_recorded_as_unclear(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    say(client, bp, "Hmm")
    turn = say(client, bp, "Hmm").json()
    assert turn["report_type"] == "UNCLEAR"
    assert turn["occurrence_status"] == "unclear"


def test_repeat_request_says_the_reminder_again_and_saves_nothing(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    turn = say(client, bp, "Dobara batao").json()
    assert turn["label"] == "repeat_request" and turn["saved"] is False
    assert "BP wali dawa" in turn["reply"]
    assert count(seeded, ElderReport) == 0
    # "I did not understand" is also a repeat request, never a report
    assert say(client, bp, "Mujhe samajh nahi aaya").json()["saved"] is False
    assert count(seeded, ElderReport) == 0


def test_help_is_saved_and_leaves_one_pending_dashboard_note(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    turn = say(client, bp, "Mujhe madad chahiye").json()
    assert turn["report_type"] == "HELP_REQUESTED" and turn["notification_created"] is True
    assert "112" in turn["reply"]
    say(client, bp, "Mujhe madad chahiye")  # asking twice must not add a second note
    note = seeded.scalars(select(Notification)).one()
    assert note.kind == "HELP_REQUESTED"
    assert note.delivery_status == "pending" and note.channel == "dashboard" and note.delivered_at is None
    assert "nobody has been contacted" in note.message


def test_help_in_hindi_script_also_raises_the_note(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    assert say(client, bp, "मुझे मदद चाहिए", "voice").json()["report_type"] == "HELP_REQUESTED"
    assert count(seeded, Notification) == 1


def test_a_negated_help_phrase_still_asks_the_caregiver(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    assert say(client, bp, "madad nahi chahiye").json()["report_type"] == "HELP_REQUESTED"


def test_the_replies_never_claim_verification_or_give_medical_advice(client, seeded):
    ids = occurrence_ids(seeded)
    for text in ["Haan, le li", "Abhi nahi", "Hmm", "Mujhe madad chahiye", "Maine BP wali goli li kya?"]:
        bp = ids["08:00"]
        pick_up(client, bp)
        reply = say(client, bp, text).json()["reply"].lower()
        for banned in ("verified", "confirmed", "double", "skip", "stop taking", "dose"):
            assert banned not in reply


# ---------------------------------------------------------------------------
# "Maine BP wali goli li kya?" - answered from the records, writes nothing
# ---------------------------------------------------------------------------
def test_history_question_before_any_report_says_nothing_is_recorded(client, seeded):
    ids = occurrence_ids(seeded)
    pick_up(client, ids["08:00"])
    turn = say(client, ids["08:00"], "Maine BP wali goli li kya?").json()
    assert turn["rule_id"] == "R2_question" and turn["saved"] is False
    assert "कोई जवाब दर्ज नहीं" in turn["reply"]
    assert turn["occurrence_status"] == "scheduled"
    assert count(seeded, ElderReport) == 0


def test_history_question_after_a_report_repeats_only_what_was_reported(client, seeded):
    ids = occurrence_ids(seeded)
    pick_up(client, ids["08:00"])
    say(client, ids["08:00"], "Haan, le li")
    turn = say(client, ids["08:00"], "Maine BP wali goli li kya?").json()
    assert "आपने ले ली है" in turn["reply"]
    assert "सिर्फ़ आपकी बताई हुई बात" in turn["reply"]
    assert turn["saved"] is False
    assert count(seeded, ElderReport) == 1  # the question added nothing


def test_asking_about_another_medicine_never_marks_it_taken(client, seeded):
    ids = occurrence_ids(seeded)
    pick_up(client, ids["08:00"])
    turn = say(client, ids["08:00"], "Maine sugar wali goli li kya?").json()
    assert "sugar wali dawa" in turn["reply"] and "कोई जवाब दर्ज नहीं" in turn["reply"]
    assert turn["keep_listening"] is False  # do not invite an answer that could land on the wrong medicine
    seeded.expire_all()
    assert all(o.status == "scheduled" for o in seeded.scalars(select(ReminderOccurrence)))
    assert count(seeded, ElderReport) == 0


def test_a_report_for_one_medicine_does_not_change_the_others(client, seeded):
    ids = occurrence_ids(seeded)
    pick_up(client, ids["08:00"])
    say(client, ids["08:00"], "Haan, le li")
    seeded.expire_all()
    statuses = {o.due_time: o.status for o in seeded.scalars(select(ReminderOccurrence))}
    assert statuses == {"08:00": "reported_taken", "14:00": "scheduled", "20:00": "scheduled"}


def test_the_latest_report_wins_but_history_is_kept(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    say(client, bp, "Abhi nahi")
    say(client, bp, "Haan, le li")
    state = client.get(f"/api/voice/{bp}/state").json()
    assert state["status"] == "reported_taken"
    assert [r["report_type"] for r in state["reports"]] == ["REPORTED_TAKEN", "REPORTED_NOT_TAKEN"]


# ---------------------------------------------------------------------------
# Unanswered calls
# ---------------------------------------------------------------------------
def test_two_missed_calls_make_no_response_and_one_note_never_a_report(client, seeded):
    sugar = occurrence_ids(seeded)["14:00"]
    first = client.post(f"/api/voice/{sugar}/no-answer").json()
    assert first == {"attempt_no": 1, "status": "scheduled", "caregiver_note_created": False}
    second = client.post(f"/api/voice/{sugar}/no-answer").json()
    assert second["status"] == "no_response" and second["caregiver_note_created"] is True
    third = client.post(f"/api/voice/{sugar}/no-answer")
    assert third.status_code == 409
    assert count(seeded, ElderReport) == 0  # a missed call is not "not taken"
    note = seeded.scalars(select(Notification)).one()
    assert note.kind == "NO_RESPONSE" and note.delivery_status == "pending"
    assert count(seeded, CallAttempt) == 2


def test_a_missed_call_then_a_pickup_is_the_second_attempt(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    client.post(f"/api/voice/{bp}/no-answer")
    pick_up(client, bp)
    seeded.expire_all()
    attempts = sorted(seeded.scalars(select(CallAttempt)), key=lambda a: a.attempt_no)
    assert [(a.attempt_no, a.outcome) for a in attempts] == [(1, "no_answer"), (2, "answered")]
    assert say(client, bp, "Haan, le li").json()["report_type"] == "REPORTED_TAKEN"


def test_an_answered_call_cannot_be_recorded_as_missed(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    assert client.post(f"/api/voice/{bp}/no-answer").status_code == 409
    assert count(seeded, Notification) == 0


def test_after_no_response_the_call_cannot_be_picked_up(client, seeded):
    sugar = occurrence_ids(seeded)["14:00"]
    client.post(f"/api/voice/{sugar}/no-answer")
    client.post(f"/api/voice/{sugar}/no-answer")
    assert client.post(f"/api/voice/{sugar}/pickup").status_code == 409


# ---------------------------------------------------------------------------
# Bad requests
# ---------------------------------------------------------------------------
def test_empty_text_is_refused_and_saves_nothing(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    assert say(client, bp, "    ").status_code == 422
    assert count(seeded, ElderReport) == 0


def test_very_long_text_is_refused(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    assert say(client, bp, "ha " * 400).status_code == 422


def test_unknown_source_and_missing_reminder(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    assert client.post(f"/api/voice/{bp}/reply", json={"text": "le li", "source": "carrier-pigeon"}).status_code == 422
    assert client.post("/api/voice/9999/pickup").status_code == 404
    assert client.get("/api/voice/9999/state").status_code == 404


def test_an_unverified_schedule_cannot_be_called(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    item = seeded.scalars(select(ScheduleItem).where(ScheduleItem.time_of_day == "08:00")).one()
    item.verified = False
    item.verified_by = None
    item.verified_at = None
    seeded.commit()
    assert client.post(f"/api/voice/{bp}/pickup").status_code == 409


def test_an_elder_without_consent_cannot_be_called(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    seeded.scalar(select(Elder)).consent_given = False
    seeded.commit()
    assert client.post(f"/api/voice/{bp}/pickup").status_code == 409
    assert voice.todays_calls(seeded, caregiver_id=DEFAULT_CAREGIVER_ID) == []


# ---------------------------------------------------------------------------
# Activity page
# ---------------------------------------------------------------------------
def test_activity_page_shows_reports_as_reported_and_notes_as_pending(client, seeded):
    ids = occurrence_ids(seeded)
    pick_up(client, ids["08:00"])
    say(client, ids["08:00"], "Haan, le li", "voice")
    pick_up(client, ids["14:00"])
    say(client, ids["14:00"], "Mujhe madad chahiye")
    html = client.get("/activity").text
    assert "Elder reported: taken" in html
    assert "Elder asked for help" in html
    assert "pending" in html and "No message, call or SMS has been sent" in html
    assert "verified by the elder" not in html.lower()


def test_activity_page_escapes_what_was_heard(client, seeded):
    bp = occurrence_ids(seeded)["08:00"]
    pick_up(client, bp)
    say(client, bp, "<script>alert(1)</script> le li")
    html = client.get("/activity").text
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_activity_page_survives_a_bad_date(client, seeded):
    assert client.get("/activity?date=not-a-date").status_code == 200
    assert client.get("/activity?date=2020-01-01").status_code == 200


# ---------------------------------------------------------------------------
# Docker files (the hackathon needs `docker compose up` to work with no secrets)
# ---------------------------------------------------------------------------
def test_compose_file_opens_port_3000_and_needs_no_env_file():
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "3000:3000" in text
    assert "env_file" not in text  # a missing .env must not stop the start
    assert "SARVAM_API_KEY" in text and ":-}" in text  # optional, empty by default


def test_dockerfile_listens_on_all_addresses_on_port_3000():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "0.0.0.0" in text and "3000" in text and "app.main:app" in text


def test_env_example_has_only_placeholders():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "SARVAM_API_KEY=\n" in text
    assert not any(line.startswith("SARVAM_API_KEY=") and len(line) > len("SARVAM_API_KEY=") for line in text.splitlines())


def test_the_voice_script_never_inserts_heard_text_as_html():
    js = (ROOT / "app" / "static" / "voice.js").read_text(encoding="utf-8")
    assert "textContent" in js
    # innerHTML may only be used to CLEAR a box (= ""), never to insert anything
    assert js.count("innerHTML") == js.count('innerHTML = ""')
    assert "eval(" not in js

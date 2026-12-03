"""R1: a caregiver reaches ONLY their own elders and everything that hangs below them.

Two caregivers, Alice (id 1) and Bob (id 2), each own one fictional elder with a medicine, a verified schedule
item and a reminder for today. Every test tries to cross from one to the other: by page, by API, by changing an id
in the address, by calling the service directly, and through the automatic dialler.

The rule for the answers: a record of somebody else and a record that does not exist must look EXACTLY the same
(same status, same body), so nobody can find out which ids exist.
"""

import json
from datetime import datetime, time, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text

from app import security
from app.main import app
from app.models import CallAttempt, Elder, ElderReport, Medicine, Notification, ReminderOccurrence, ScheduleItem
from app.services import caregiver, demo_data, dialler, ownership, reminders, summary, voice
from app.services.reminders import ReminderError
from app.services.voice import VoiceError
from app.timeutil import IST_OFFSET, today_ist
from helpers_auth import anonymous_client, ensure_caregiver, seed_owned_demo, signed_in_client
from helpers_reminders import make_elder, make_item, make_medicine, make_occurrence

ALICE, BOB = 1, 2
POLICY = dialler.Policy(ring_seconds=60, retry_delay_seconds=300, late_grace_seconds=1800)
MISSING = 99999


def build_household(db, owner_id, tag, due="08:30"):
    """One owned elder with a medicine, a verified schedule item and a reminder for today."""
    elder = make_elder(db, name=f"{tag} Elder", address_as=f"{tag}ji", phone=f"+9100000{owner_id:05d}", caregiver_id=owner_id)
    medicine = make_medicine(db, elder, name=f"{tag} Tablet", spoken_name=f"{tag} dawa")
    item = make_item(db, medicine, time_of_day=due)
    occurrence = make_occurrence(db, item, day=today_ist())
    return SimpleNamespace(elder=elder, medicine=medicine, item=item, occurrence=occurrence)


@pytest.fixture
def world(client, db):
    """Alice = the `client` browser. Bob = a second signed-in browser. Both talk to the same test database."""
    ensure_caregiver(db, ALICE, name="Alice")
    ensure_caregiver(db, BOB, name="Bob")
    return SimpleNamespace(
        db=db,
        alice=client,
        bob=signed_in_client(BOB),
        a=build_household(db, ALICE, "Alpha"),
        b=build_household(db, BOB, "Bravo"),
    )


def everything(db) -> dict:
    """Every row of every table (read with plain SQL), to prove that a refused request changed NOTHING."""
    db.expire_all()
    tables = db.execute(text("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")).scalars().all()
    return {t: [tuple(r) for r in db.execute(text(f"SELECT * FROM {t} ORDER BY 1"))] for t in tables}


def same_answer(foreign, missing):
    """A foreign id and a missing id must be indistinguishable."""
    assert foreign.status_code == missing.status_code
    assert foreign.headers["content-type"] == missing.headers["content-type"]
    assert foreign.text == missing.text


# ---------------------------------------------------------------------------
# 8. Caregiver A cannot see caregiver B's elders
# ---------------------------------------------------------------------------
def test_each_dashboard_shows_only_its_own_elders_and_totals(world):
    alice_page = world.alice.get("/").text
    bob_page = world.bob.get("/").text
    assert "Alpha Elder" in alice_page and "Bravo Elder" not in alice_page
    assert "Bravo Elder" in bob_page and "Alpha Elder" not in bob_page
    assert "Alpha Tablet" not in bob_page and "Bravo Tablet" not in alice_page


def test_the_totals_count_only_my_own_records(world, db):
    make_medicine(db, world.a.elder, name="Alpha second", spoken_name="x")
    assert caregiver.dashboard_summary(db, caregiver_id=ALICE)["medicine_count"] == 2
    assert caregiver.dashboard_summary(db, caregiver_id=BOB)["medicine_count"] == 1
    assert caregiver.dashboard_summary(db, caregiver_id=ALICE)["elder_count"] == 1
    assert [row.elder.name for row in caregiver.elder_rows(db, caregiver_id=BOB)] == ["Bravo Elder"]


def test_a_caregiver_without_elders_sees_an_empty_dashboard(client, db):
    ensure_caregiver(db, 7, name="New Person")
    page = signed_in_client(7).get("/")
    assert page.status_code == 200
    assert "Alpha" not in page.text and "Kamla" not in page.text
    assert caregiver.dashboard_summary(db, caregiver_id=7)["elder_count"] == 0


def test_the_elder_profile_of_somebody_else_is_a_404_identical_to_a_missing_one(world):
    foreign = world.bob.get(f"/elders/{world.a.elder.id}")
    missing = world.bob.get(f"/elders/{MISSING}")
    assert foreign.status_code == 404
    same_answer(foreign, missing)
    assert "Alpha" not in foreign.text
    assert world.alice.get(f"/elders/{world.a.elder.id}").status_code == 200


# ---------------------------------------------------------------------------
# 9 + 10. Another caregiver cannot change records; changing ids in the address does not help
# ---------------------------------------------------------------------------
def medicine_form():
    return {"name": "Injected tablet", "spoken_name": "injected dawa", "instruction_text": "x"}


def schedule_form(medicine_id):
    return {
        "medicine_id": str(medicine_id),
        "time_of_day": "09:00",
        "repeat_days": "0",
        "verified": "1",
        "verified_by": "Bob pretending",
    }


def test_adding_a_medicine_to_somebody_elses_elder_is_refused_and_changes_nothing(world):
    before = everything(world.db)
    foreign = world.bob.post(f"/elders/{world.a.elder.id}/medicines", data=medicine_form())
    missing = world.bob.post(f"/elders/{MISSING}/medicines", data=medicine_form())
    assert foreign.status_code == 404
    same_answer(foreign, missing)
    assert everything(world.db) == before


def test_adding_a_schedule_item_to_somebody_elses_elder_is_refused_and_changes_nothing(world):
    before = everything(world.db)
    foreign = world.bob.post(f"/elders/{world.a.elder.id}/schedule-items", data=schedule_form(world.a.medicine.id))
    missing = world.bob.post(f"/elders/{MISSING}/schedule-items", data=schedule_form(world.a.medicine.id))
    assert foreign.status_code == 404
    same_answer(foreign, missing)
    assert everything(world.db) == before


def test_bobs_own_elder_cannot_be_given_alices_medicine_id(world):
    """Right elder, wrong (foreign) medicine id: the id in the form is checked against THIS elder's medicines."""
    before = everything(world.db)
    reply = world.bob.post(f"/elders/{world.b.elder.id}/schedule-items", data=schedule_form(world.a.medicine.id))
    assert reply.status_code == 422
    assert everything(world.db) == before


def test_a_reminder_attempt_on_somebody_elses_reminder_is_refused_and_changes_nothing(world):
    before = everything(world.db)
    body = {"attempt_no": "1", "outcome": "answered"}
    foreign = world.bob.post(f"/reminders/{world.a.occurrence.id}/attempts", data=body)
    missing = world.bob.post(f"/reminders/{MISSING}/attempts", data=body)
    assert foreign.status_code == 404
    same_answer(foreign, missing)
    assert everything(world.db) == before


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/voice/{id}/pickup", None),
        ("post", "/api/voice/{id}/reply", {"text": "haan le li", "source": "text"}),
        ("post", "/api/voice/{id}/no-answer", None),
        ("get", "/api/voice/{id}/state", None),
    ],
)
def test_the_voice_api_of_somebody_elses_reminder_is_refused_and_changes_nothing(world, method, path, body):
    before = everything(world.db)
    send = getattr(world.bob, method)
    kwargs = {"json": body} if body is not None else {}
    foreign = send(path.format(id=world.a.occurrence.id), **kwargs)
    missing = send(path.format(id=MISSING), **kwargs)
    assert foreign.status_code == 404
    same_answer(foreign, missing)
    assert "Alpha" not in foreign.text
    assert everything(world.db) == before


def test_the_owner_still_can_use_the_same_voice_api(world):
    reply = world.alice.post(f"/api/voice/{world.a.occurrence.id}/pickup")
    assert reply.status_code == 200
    answer = world.alice.post(f"/api/voice/{world.a.occurrence.id}/reply", json={"text": "haan le li", "source": "text"})
    assert answer.status_code == 200
    assert world.alice.get(f"/api/voice/{world.a.occurrence.id}/state").status_code == 200


@pytest.mark.parametrize("method", ["delete", "put", "patch"])
@pytest.mark.parametrize(
    "path",
    ["/elders/{elder}", "/elders/{elder}/medicines", "/elders/{elder}/schedule-items", "/reminders/{occ}/attempts", "/api/voice/{occ}/state"],
)
def test_there_is_no_way_to_edit_or_delete_records_and_nothing_changes_if_somebody_tries(world, method, path):
    """The app only has 'add' and 'read' addresses. Trying to PUT / PATCH / DELETE one is refused (405)."""
    before = everything(world.db)
    address = path.format(elder=world.a.elder.id, occ=world.a.occurrence.id)
    assert getattr(world.bob, method)(address).status_code == 405
    assert getattr(world.alice, method)(address).status_code == 405
    assert everything(world.db) == before


def test_no_route_of_the_app_can_change_or_delete_with_put_patch_or_delete():
    methods = {m for _, _, route in all_endpoints() for m in route.methods}
    assert methods <= {"GET", "HEAD", "POST"}


def test_walking_through_other_ids_never_reveals_anything(world):
    """Try a range of ids on every id-based address as Bob: every id that is not Bob's gives the same 404."""
    mine_elder, mine_occ = world.b.elder.id, world.b.occurrence.id
    for number in range(1, 40):
        elder = world.bob.get(f"/elders/{number}")
        occurrence = world.bob.get(f"/api/voice/{number}/state")
        assert elder.status_code == (200 if number == mine_elder else 404), number
        assert occurrence.status_code == (200 if number == mine_occ else 404), number
        if number != mine_elder:
            same_answer(elder, world.bob.get(f"/elders/{MISSING}"))
        if number != mine_occ:
            same_answer(occurrence, world.bob.get(f"/api/voice/{MISSING}/state"))


# ---------------------------------------------------------------------------
# Reminders: generation, pages and dates
# ---------------------------------------------------------------------------
def test_generating_reminders_creates_them_only_for_my_own_elders(world):
    tomorrow = (today_ist() + timedelta(days=1)).isoformat()
    reply = world.bob.post("/reminders/generate", data={"start_date": tomorrow, "end_date": tomorrow})
    assert reply.status_code == 200
    world.db.expire_all()
    rows = world.db.scalars(select(ReminderOccurrence).where(ReminderOccurrence.due_date == today_ist() + timedelta(days=1))).all()
    assert [r.schedule_item_id for r in rows] == [world.b.item.id]  # only Bob's schedule item; Alice's got nothing


def test_each_reminders_page_lists_only_my_reminders(world):
    alice_page = world.alice.get("/reminders").text
    bob_page = world.bob.get("/reminders").text
    assert "Alpha Elder" in alice_page and "Bravo Elder" not in alice_page
    assert "Bravo Elder" in bob_page and "Alpha Elder" not in bob_page


def test_the_date_search_never_returns_somebody_elses_reminders(world):
    day = today_ist().isoformat()
    assert "Alpha" not in world.bob.get(f"/reminders?date={day}").text
    assert reminders.first_reminder_date(world.db, today_ist(), today_ist(), caregiver_id=BOB) == today_ist()
    ensure_caregiver(world.db, 7)
    assert reminders.first_reminder_date(world.db, today_ist(), today_ist(), caregiver_id=7) is None


# ---------------------------------------------------------------------------
# 12. Voice phone and activity page
# ---------------------------------------------------------------------------
def test_the_voice_phone_lists_only_my_calls(world):
    assert "Alpha Elder" in world.alice.get("/voice").text
    assert "Bravo Elder" not in world.alice.get("/voice").text
    assert "Alpha Elder" not in world.bob.get("/voice").text


def test_the_activity_page_shows_only_my_reports_attempts_and_notes(world, db):
    # Alice's elder asks for help; Bob's elder reports a medicine as taken.
    world.alice.post(f"/api/voice/{world.a.occurrence.id}/pickup")
    world.alice.post(f"/api/voice/{world.a.occurrence.id}/reply", json={"text": "madad chahiye", "source": "text"})
    world.bob.post(f"/api/voice/{world.b.occurrence.id}/pickup")
    world.bob.post(f"/api/voice/{world.b.occurrence.id}/reply", json={"text": "haan le li", "source": "text"})
    assert db.scalar(select(Notification)) is not None

    alice_page = world.alice.get("/activity").text
    bob_page = world.bob.get("/activity").text
    assert "Alpha Elder" in alice_page and "Bravo Elder" not in alice_page
    assert "Bravo Elder" in bob_page and "Alpha Elder" not in bob_page
    # the help note is about Alice's elder, so Bob's page must not show it in any form
    note = db.scalar(select(Notification).where(Notification.elder_id == world.a.elder.id))
    assert note is not None
    assert note.message not in bob_page
    assert db.scalar(select(Notification).where(Notification.elder_id == world.b.elder.id)) is None


def test_the_activity_notes_list_is_filtered_in_the_query_not_just_hidden(world, db):
    """21 notes from Alice, none from Bob: Bob's page must not even be crowded by Alice's (limit 20)."""
    for number in range(21):
        db.add(Notification(elder_id=world.a.elder.id, occurrence_id=None, kind="NO_RESPONSE", message=f"Alpha note {number}",
                            channel="dashboard", delivery_status="pending", dedupe_key=f"alpha-{number}"))
    db.add(Notification(elder_id=world.b.elder.id, occurrence_id=None, kind="NO_RESPONSE", message="Bravo note only",
                        channel="dashboard", delivery_status="pending", dedupe_key="bravo-1"))
    db.commit()
    page = world.bob.get("/activity").text
    assert "Bravo note only" in page
    assert "Alpha note" not in page


def test_the_daily_summary_counts_only_my_elders(world, db):
    mine = summary.daily_summary(db, today_ist(), caregiver_id=ALICE)
    assert len(mine["rows"]) == 1
    assert "Alpha" in json.dumps(mine, default=str)
    assert "Bravo" not in json.dumps(mine, default=str)
    assert "Alpha" not in json.dumps(summary.daily_summary(db, today_ist(), caregiver_id=BOB), default=str)


def test_a_report_made_by_one_caregiver_is_never_counted_for_the_other(world, db):
    world.alice.post(f"/api/voice/{world.a.occurrence.id}/pickup")
    world.alice.post(f"/api/voice/{world.a.occurrence.id}/reply", json={"text": "haan le li", "source": "text"})
    db.expire_all()  # this test's session must re-read what the app saved through its own session
    assert summary.daily_summary(db, today_ist(), caregiver_id=ALICE)["counts"]["reported_taken"] == 1
    assert summary.daily_summary(db, today_ist(), caregiver_id=BOB)["counts"]["reported_taken"] == 0


# ---------------------------------------------------------------------------
# 13. The automatic dialler never rings somebody else's elder
# ---------------------------------------------------------------------------
def due_moment(clock="08:30", seconds=5):
    """A UTC moment `seconds` after the given Indian clock time today."""
    return datetime.combine(today_ist(), time.fromisoformat(clock)) - IST_OFFSET + timedelta(seconds=seconds)


def test_the_ringing_list_of_each_caregiver_has_only_their_own_calls(world):
    moment = due_moment()
    alice_calls = dialler.ringing_calls(world.db, moment, POLICY, caregiver_id=ALICE)
    bob_calls = dialler.ringing_calls(world.db, moment, POLICY, caregiver_id=BOB)
    assert [c["id"] for c in alice_calls] == [world.a.occurrence.id]
    assert [c["id"] for c in bob_calls] == [world.b.occurrence.id]
    both = dialler.ringing_calls(world.db, moment, POLICY)  # the background loop works for everybody
    assert sorted(c["id"] for c in both) == sorted([world.a.occurrence.id, world.b.occurrence.id])


def test_the_ringing_api_of_one_caregiver_never_contains_the_others_elder(world, monkeypatch):
    monkeypatch.setattr(dialler, "utcnow", lambda: due_moment())
    alice = world.alice.get("/api/voice/ringing").json()["ringing"]
    bob = world.bob.get("/api/voice/ringing").json()["ringing"]
    assert [c["id"] for c in alice] == [world.a.occurrence.id]
    assert [c["id"] for c in bob] == [world.b.occurrence.id]
    assert "Bravo" not in json.dumps(alice) and "Alpha" not in json.dumps(bob)


def test_a_caregiver_with_no_elders_hears_nothing_ring(world, monkeypatch):
    ensure_caregiver(world.db, 7)
    monkeypatch.setattr(dialler, "utcnow", lambda: due_moment())
    assert signed_in_client(7).get("/api/voice/ringing").json()["ringing"] == []


def test_the_background_round_never_touches_an_elder_with_no_owner(world, db):
    orphan = make_elder(db, name="Orphan Elder", caregiver_id=None, phone="+910000099999")
    item = make_item(db, make_medicine(db, orphan, name="Orphan tablet"), time_of_day="08:30")
    occurrence = make_occurrence(db, item, day=today_ist())

    moment = due_moment(seconds=5)
    assert occurrence.id not in [c["id"] for c in dialler.ringing_calls(db, moment, POLICY)]
    dialler.tick(db, due_moment(seconds=200), POLICY)  # long after it would have expired
    db.expire_all()
    assert db.get(ReminderOccurrence, occurrence.id).status == "scheduled"
    assert db.scalars(select(CallAttempt).where(CallAttempt.occurrence_id == occurrence.id)).all() == []
    # ... and no reminders are created for its schedule
    tomorrow = today_ist() + timedelta(days=1)
    reminders.generate_occurrences(db, tomorrow, tomorrow)
    assert db.scalars(select(ReminderOccurrence).where(ReminderOccurrence.schedule_item_id == item.id, ReminderOccurrence.due_date == tomorrow)).all() == []


def test_the_background_round_still_works_for_every_owned_elder(world, db):
    dialler.tick(db, due_moment(seconds=70), POLICY)  # both calls were missed once
    db.expire_all()
    attempts = db.scalars(select(CallAttempt)).all()
    assert sorted(a.occurrence_id for a in attempts) == sorted([world.a.occurrence.id, world.b.occurrence.id])


def test_a_missed_call_note_is_shown_only_to_the_owner(world, db):
    dialler.tick(db, due_moment(seconds=70), POLICY)
    dialler.tick(db, due_moment(seconds=70 + 360 + 70), POLICY)  # the retry was missed too -> no response + note
    note = db.scalar(select(Notification).where(Notification.elder_id == world.a.elder.id))
    assert note is not None
    assert note.message in world.alice.get("/activity").text
    assert note.message not in world.bob.get("/activity").text


def test_the_dialler_does_not_create_other_peoples_reminders_when_asked_for_one_caregiver(world, db):
    tomorrow = today_ist() + timedelta(days=1)
    result = reminders.generate_occurrences(db, tomorrow, tomorrow, caregiver_id=ALICE)
    assert result.created == 1
    assert demo_data.ensure_day(db, tomorrow, BOB) == 1
    assert demo_data.ensure_day(db, tomorrow, BOB) == 0  # repeating adds nothing


# ---------------------------------------------------------------------------
# 18. A new elder belongs to the caregiver who created it
# ---------------------------------------------------------------------------
def new_elder_form(**changes):
    values = {
        "name": "Created By Bob", "address_as": "Bobji", "phone": "+91 90000 12345", "language": "hi",
        "caregiver_name": "Bob", "consent": "on",
    }  # fmt: skip
    values.update(changes)
    return values


def test_a_new_elder_belongs_to_the_caregiver_who_created_it(world, db):
    reply = world.bob.post("/elders", data=new_elder_form(), follow_redirects=False)
    assert reply.status_code == 303
    created = db.scalar(select(Elder).where(Elder.name == "Created By Bob"))
    assert created.caregiver_id == BOB
    assert world.bob.get(reply.headers["location"]).status_code == 200
    assert world.alice.get(reply.headers["location"]).status_code == 404  # Alice cannot open it
    assert "Created By Bob" not in world.alice.get("/").text


@pytest.mark.parametrize("field", ["caregiver_id", "owner", "owner_id", "id"])
def test_the_form_cannot_choose_the_owner(world, db, field):
    world.bob.post("/elders", data=new_elder_form(**{field: str(ALICE)}))
    created = db.scalar(select(Elder).where(Elder.name == "Created By Bob"))
    assert created.caregiver_id == BOB
    assert created.id != ALICE


def test_the_services_refuse_to_create_an_elder_without_an_owner(db):
    with pytest.raises(TypeError):
        caregiver.create_elder(db, {})  # caregiver_id is required


# ---------------------------------------------------------------------------
# 11. Medicines and schedule respect elder ownership (service level, a second lock behind the routes)
# ---------------------------------------------------------------------------
def test_the_services_refuse_another_caregivers_elder_even_when_called_directly(world, db):
    with pytest.raises(ownership.NotOwned):
        caregiver.add_medicine(db, world.a.elder, {"name": "x", "spoken_name": "y", "instruction_text": ""}, caregiver_id=BOB)
    with pytest.raises(ownership.NotOwned):
        caregiver.add_schedule_item(
            db, world.a.elder, {"medicine_id": world.a.medicine.id, "time_of_day": "09:00", "repeat_days": "0"}, caregiver_id=BOB
        )
    assert caregiver.get_elder(db, world.a.elder.id, caregiver_id=BOB) is None
    assert db.scalar(select(Medicine).where(Medicine.name == "x")) is None


def test_the_services_refuse_another_caregivers_reminder_even_when_called_directly(world, db):
    occurrence = world.a.occurrence.id
    assert reminders.get_occurrence(db, occurrence, caregiver_id=BOB) is None
    with pytest.raises(ReminderError) as refused:
        reminders.record_attempt(db, occurrence, 1, "answered", caregiver_id=BOB)
    assert refused.value.code == "not_found"
    for call in (
        lambda: voice.start_call(db, occurrence, caregiver_id=BOB),
        lambda: voice.handle_reply(db, occurrence, "haan le li", caregiver_id=BOB),
        lambda: voice.record_no_answer(db, occurrence, caregiver_id=BOB),
        lambda: voice.occurrence_state(db, occurrence, caregiver_id=BOB),
    ):
        with pytest.raises(VoiceError) as refused_voice:
            call()
        assert refused_voice.value.code == "not_found"
    assert db.scalars(select(CallAttempt)).all() == []
    assert db.scalars(select(ElderReport)).all() == []


def test_listing_services_only_return_the_callers_rows(world, db):
    assert [r.elder.name for r in reminders.reminders_for_date(db, today_ist(), caregiver_id=ALICE)] == ["Alpha Elder"]
    assert [r.elder.name for r in reminders.reminders_for_date(db, today_ist(), caregiver_id=BOB)] == ["Bravo Elder"]
    assert len(voice.todays_calls(db, caregiver_id=BOB)) == 1
    assert "Alpha" not in json.dumps(voice.todays_calls(db, caregiver_id=BOB), default=str)
    assert "Bravo" in json.dumps(voice.todays_calls(db, caregiver_id=BOB), default=str)


@pytest.mark.parametrize("not_a_caregiver", [None, True, False, "1", 1.0, 0, -1, MISSING])
def test_a_missing_or_strange_caregiver_id_matches_nothing_not_even_elders_without_an_owner(world, db, not_a_caregiver):
    """The classic trap: in SQL, 'owner = NULL' written carelessly can match rows that have no owner."""
    orphan = make_elder(db, name="Orphan Elder", caregiver_id=None, phone="+910000099999")
    orphan_item = make_item(db, make_medicine(db, orphan, name="Orphan tablet"))
    orphan_occurrence = make_occurrence(db, orphan_item, day=today_ist())
    assert caregiver.get_elder(db, orphan.id, caregiver_id=not_a_caregiver) is None
    assert caregiver.elder_rows(db, caregiver_id=not_a_caregiver) == []
    assert caregiver.dashboard_summary(db, caregiver_id=not_a_caregiver)["elder_count"] == 0
    assert reminders.reminders_for_date(db, today_ist(), caregiver_id=not_a_caregiver) == []
    assert reminders.get_occurrence(db, orphan_occurrence.id, caregiver_id=not_a_caregiver) is None
    assert ownership.get_owned_elder(db, orphan.id, not_a_caregiver) is None
    assert ownership.get_owned_occurrence(db, orphan_occurrence.id, not_a_caregiver) is None
    assert voice.todays_calls(db, caregiver_id=not_a_caregiver) == []
    with pytest.raises(ownership.NotOwned):
        ownership.require_elder_owner(orphan, not_a_caregiver)


def test_an_elder_without_an_owner_is_invisible_and_untouchable_for_everybody(world, db):
    orphan = make_elder(db, name="Orphan Elder", caregiver_id=None, phone="+910000099999")
    for browser in (world.alice, world.bob):
        assert browser.get(f"/elders/{orphan.id}").status_code == 404
        assert browser.post(f"/elders/{orphan.id}/medicines", data=medicine_form()).status_code == 404
        assert "Orphan" not in browser.get("/").text
    with pytest.raises(VoiceError):
        voice.start_call(db, make_occurrence(db, make_item(db, make_medicine(db, orphan)), day=today_ist()).id)


def test_the_not_owned_error_is_shown_as_a_plain_404(world, monkeypatch):
    def refuse(*args, **kwargs):
        raise ownership.NotOwned()

    monkeypatch.setattr(caregiver, "add_medicine", refuse)
    reply = world.alice.post(f"/elders/{world.a.elder.id}/medicines", data=medicine_form())
    assert reply.status_code == 404
    assert "Alpha" not in reply.text


# ---------------------------------------------------------------------------
# Demo data: one copy per caregiver, never duplicated, never shared
# ---------------------------------------------------------------------------
def test_the_demo_button_gives_each_caregiver_their_own_single_copy(client, db):
    ensure_caregiver(db, ALICE)
    ensure_caregiver(db, BOB)
    bob = signed_in_client(BOB)
    first = bob.post("/api/demo/seed").json()
    second = bob.post("/api/demo/seed").json()
    assert first["seeded"] is True and second["seeded"] is False
    demo_elders = db.scalars(select(Elder).where(Elder.name == demo_data.DEMO_ELDER_NAME)).all()
    assert [e.caregiver_id for e in demo_elders] == [BOB]  # one copy, Bob's
    assert "Kamla" not in client.get("/").text  # Alice sees nothing of it
    assert client.post("/api/demo/seed").json()["seeded"] is True  # Alice may add HER OWN copy
    assert sorted(e.caregiver_id for e in db.scalars(select(Elder).where(Elder.name == demo_data.DEMO_ELDER_NAME))) == [ALICE, BOB]


def test_the_demo_copies_are_separate_records(client, db):
    seed_owned_demo(db, ALICE)
    seed_owned_demo(db, BOB)
    alice_elder = db.scalar(select(Elder).where(Elder.caregiver_id == ALICE))
    bob_elder = db.scalar(select(Elder).where(Elder.caregiver_id == BOB))
    assert alice_elder.id != bob_elder.id
    assert {m.id for m in alice_elder.medicines}.isdisjoint({m.id for m in bob_elder.medicines})
    assert signed_in_client(BOB).get(f"/elders/{alice_elder.id}").status_code == 404


def test_the_start_up_seed_makes_one_ownerless_elder_and_only_on_a_brand_new_database(db):
    assert demo_data.seed_demo_data(db) is True
    assert demo_data.seed_demo_data(db) is False  # no duplicate on the next start
    assert [e.caregiver_id for e in db.scalars(select(Elder))] == [None]


def test_the_start_up_seed_does_nothing_once_any_caregiver_exists(db):
    ensure_caregiver(db, ALICE)
    assert demo_data.seed_demo_data(db) is False
    assert db.scalars(select(Elder)).all() == []


def test_the_first_account_takes_the_start_up_demo_elder_and_the_second_does_not(engine):
    from sqlalchemy.orm import Session

    from app.services import auth

    with Session(engine) as db:
        demo_data.seed_demo_data(db)
        first = auth.register_caregiver(db, "first@example.com", "First", "a-long-demo-password")
        second = auth.register_caregiver(db, "second@example.com", "Second", "a-long-demo-password")
        assert (first.claimed_elders, second.claimed_elders) == (1, 0)
        assert [e.caregiver_id for e in db.scalars(select(Elder))] == [first.caregiver.id]
        assert caregiver.elder_rows(db, caregiver_id=second.caregiver.id) == []
        assert demo_data.seed_demo_data(db) is False  # restarting the app does not add a second Kamla Devi


# ---------------------------------------------------------------------------
# 7. Unauthenticated users cannot reach anything protected  (default deny, checked route by route)
# ---------------------------------------------------------------------------
PUBLIC = {("GET", "/health"), ("GET", "/login"), ("POST", "/login"), ("GET", "/register"), ("POST", "/register"), ("POST", "/logout")}


def effective_routes():
    """Every real route of the app AS IT IS SERVED. In this FastAPI version the routers that main.py includes are
    kept as lazy "_IncludedRouter" objects; their effective routes carry the router-level dependencies
    (require_caregiver, verify_csrf), which is exactly what must be checked."""
    for route in app.routes:
        if type(route).__name__ == "_IncludedRouter":
            yield from route.effective_route_contexts()
        elif hasattr(route, "dependant"):
            yield route


def all_endpoints():
    """(method, path, route) for every real route of the app (the /static mount is checked separately)."""
    found = []
    for route in effective_routes():
        for method in sorted(getattr(route, "methods", None) or ()):
            if method != "HEAD":
                found.append((method, route.path, route))
    assert len(found) >= 20, "the route walk found too few routes: has FastAPI changed how it stores included routers?"
    return found


def calls_below(dependant) -> set:
    seen, stack = set(), [dependant]
    while stack:
        current = stack.pop()
        for sub in current.dependencies:
            seen.add(sub.call)
            stack.append(sub)
    return seen


def test_the_list_of_public_addresses_is_exactly_the_short_known_one():
    public = {(m, p) for m, p, route in all_endpoints() if security.require_caregiver not in calls_below(route.dependant)}
    assert public == PUBLIC


def test_every_route_checks_the_csrf_token_so_none_can_be_forgotten():
    for method, path, route in all_endpoints():
        assert security.verify_csrf in calls_below(route.dependant), (method, path)


def test_the_app_has_only_the_expected_mount():
    mounts = [r for r in app.routes if r.__class__.__name__ == "Mount"]
    assert [m.path for m in mounts] == ["/static"]


def concrete(path: str) -> str:
    import re

    return re.sub(r"\{[^}]+\}", "1", path)


def test_every_protected_address_refuses_a_visitor_who_is_not_signed_in():
    """GET pages send you to /login (303); every /api/ address answers 401; nothing answers 200."""
    refused = 0
    for method, path, _ in all_endpoints():
        if (method, path) in PUBLIC:
            continue
        browser = anonymous_client()
        token = security_token(browser)  # a real anonymous session, so the CSRF check passes and AUTH is what refuses
        headers = {"X-CSRF-Token": token}
        reply = browser.request(method, concrete(path), headers=headers, json={"text": "x"} if method == "POST" and path.startswith("/api") else None,
                                data=None if path.startswith("/api") else {}, follow_redirects=False)
        if path.startswith("/api/"):
            assert reply.status_code == 401, (method, path, reply.status_code)
            assert reply.json()["detail"]["code"] == "not_signed_in"
        else:
            assert reply.status_code == 303 and reply.headers["location"].startswith("/login"), (method, path, reply.status_code)
        refused += 1
    assert refused >= 14


def security_token(browser) -> str:
    import re

    return re.search(r'<meta name="csrf-token" content="([^"]+)"', browser.get("/login").text).group(1)


def test_a_refused_visitor_changes_nothing_in_the_database(world):
    before = everything(world.db)
    for method, path, _ in all_endpoints():
        if (method, path) in PUBLIC or method != "POST":
            continue
        browser = anonymous_client()
        token = security_token(browser)
        browser.post(concrete(path).replace("{id}", "1"), headers={"X-CSRF-Token": token}, json={"text": "haan le li"} if path.startswith("/api") else None,
                     data=None if path.startswith("/api") else medicine_form(), follow_redirects=False)
    assert everything(world.db) == before


def test_the_static_files_stay_public_but_hold_nothing_private(anon_client=None):
    reply = anonymous_client().get("/static/style.css")
    assert reply.status_code == 200
    assert anonymous_client().get("/static/voice.js").status_code == 200
    from pathlib import Path

    for path in (Path(__file__).resolve().parent.parent / "app" / "static").iterdir():
        content = path.read_text(encoding="utf-8").lower()
        assert "password" not in content or path.name == "style.css"


def test_the_health_check_is_public_and_shows_no_data(client):
    reply = anonymous_client().get("/health")
    assert reply.status_code == 200
    assert "Alpha" not in reply.text and "elder" not in reply.text.lower()

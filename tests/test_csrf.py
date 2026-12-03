"""R1: CSRF protection.

CSRF = another website makes your browser send a request to this app while you are signed in. The app defends in
three ways, and these tests check each one: (1) every request that can change something must carry a secret token
that only this app's pages know, (2) the Origin of the request must be this site, (3) the login cookie is SameSite=Lax
(checked in test_auth.py). Reading pages (GET) never changes anything and needs no token.
"""

import pathlib
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import security
from app.main import app
from app.models import Elder, Medicine
from helpers_auth import TEST_CSRF, anonymous_client, ensure_caregiver, signed_cookie, signed_in_client
from helpers_reminders import make_elder, make_item, make_medicine, make_occurrence
from app.timeutil import today_ist
from test_ownership import PUBLIC, all_endpoints, concrete, everything

ROOT = pathlib.Path(__file__).resolve().parent.parent
ALICE = 1


def cookie_only_browser(caregiver_id=ALICE, csrf=TEST_CSRF):
    """Signed in (a valid login cookie) but WITHOUT sending any CSRF token, like a forged cross-site form."""
    browser = TestClient(app)
    browser.cookies.set(security.SESSION_COOKIE, signed_cookie(caregiver_id, csrf=csrf))
    return browser


ELDER_FORM = {
    "name": "Posted Elder", "address_as": "Dadiji", "phone": "+91 90000 12345", "language": "hi",
    "caregiver_name": "Rohan", "consent": "on",
}  # fmt: skip


@pytest.fixture
def household(client, db):
    ensure_caregiver(db, ALICE)
    elder = make_elder(db, name="Alpha Elder", caregiver_id=ALICE)
    medicine = make_medicine(db, elder)
    item = make_item(db, medicine)
    occurrence = make_occurrence(db, item, day=today_ist())
    return elder, medicine, item, occurrence


# ---------------------------------------------------------------------------
# 19. State-changing requests without a valid token are refused, on EVERY address
# ---------------------------------------------------------------------------
def post_endpoints():
    return [(m, p) for m, p, _ in all_endpoints() if m == "POST"]


def test_every_post_address_refuses_a_signed_in_browser_that_has_no_csrf_token(household, db):
    before = everything(db)
    count = 0
    for method, path in post_endpoints():
        reply = cookie_only_browser().post(concrete(path), data=ELDER_FORM, follow_redirects=False)
        assert reply.status_code == 403, (path, reply.status_code)
        count += 1
    assert count >= 11
    assert everything(db) == before  # not one row changed


def test_the_json_api_answers_a_missing_token_with_a_clear_403(household):
    reply = cookie_only_browser().post(f"/api/voice/{household[3].id}/pickup")
    assert reply.status_code == 403
    assert reply.json()["detail"]["code"] == "csrf_failed"


def test_the_html_pages_answer_a_missing_token_with_a_readable_page(household):
    reply = cookie_only_browser().post("/elders", data=ELDER_FORM)
    assert reply.status_code == 403
    assert "The security check failed" in reply.text
    assert "Posted Elder" not in reply.text


@pytest.mark.parametrize("wrong", ["", "wrong-token", TEST_CSRF + "x", TEST_CSRF[:-1], TEST_CSRF.upper(), " " + TEST_CSRF, "ü" * 5])
def test_a_wrong_token_is_refused_in_a_form_and_in_a_header(household, db, wrong):
    before = everything(db)
    in_form = cookie_only_browser().post("/elders", data={**ELDER_FORM, "csrf_token": wrong}, follow_redirects=False)
    in_header = cookie_only_browser().post("/elders", data=ELDER_FORM, headers={"X-CSRF-Token": wrong.encode("utf-8")}, follow_redirects=False)
    assert in_form.status_code == 403
    assert in_header.status_code == 403
    assert everything(db) == before


def test_the_right_token_in_the_form_is_accepted(household, db):
    reply = cookie_only_browser().post("/elders", data={**ELDER_FORM, "csrf_token": TEST_CSRF}, follow_redirects=False)
    assert reply.status_code == 303
    assert db.scalar(select(Elder).where(Elder.name == "Posted Elder")).caregiver_id == ALICE


def test_the_right_token_in_the_header_is_accepted(household):
    reply = cookie_only_browser().post("/elders", data=ELDER_FORM, headers={"X-CSRF-Token": TEST_CSRF}, follow_redirects=False)
    assert reply.status_code == 303


def test_a_token_in_the_address_is_not_accepted(household):
    reply = cookie_only_browser().post(f"/elders?csrf_token={TEST_CSRF}", data=ELDER_FORM, follow_redirects=False)
    assert reply.status_code == 403


def test_a_token_from_another_session_does_not_work(household, db):
    """Bob's token (a real, valid token) must not unlock a request that arrives with Alice's cookie."""
    ensure_caregiver(db, 2)
    bobs_token = "a-completely-different-token-9876543210"
    assert signed_in_client(2, csrf=bobs_token).post("/elders", data=ELDER_FORM, follow_redirects=False).status_code == 303
    attacker = cookie_only_browser(ALICE, csrf=TEST_CSRF)
    assert attacker.post("/elders", data=ELDER_FORM, headers={"X-CSRF-Token": bobs_token}).status_code == 403


def test_a_session_that_has_no_token_at_all_cannot_pass(household):
    import base64
    import json
    import os
    import time

    import itsdangerous

    payload = {"cid": ALICE, "epoch": 0, "iat": int(time.time())}  # no "csrf" key
    value = itsdangerous.TimestampSigner(os.environ["SESSION_SECRET"]).sign(base64.b64encode(json.dumps(payload).encode())).decode()
    browser = TestClient(app)
    browser.cookies.set(security.SESSION_COOKIE, value)
    assert browser.post("/elders", data={**ELDER_FORM, "csrf_token": ""}).status_code == 403
    assert browser.post("/elders", data=ELDER_FORM, headers={"X-CSRF-Token": ""}).status_code == 403


def test_a_refused_csrf_check_does_not_reveal_whether_a_record_exists(household, db):
    elder = household[0]
    ensure_caregiver(db, 2)
    attacker = cookie_only_browser(2)
    foreign = attacker.post(f"/elders/{elder.id}/medicines", data={"name": "x"})
    missing = attacker.post("/elders/99999/medicines", data={"name": "x"})
    assert foreign.status_code == missing.status_code == 403
    assert foreign.text == missing.text


def test_the_comparison_of_tokens_is_constant_time(household, monkeypatch):
    calls = []
    real = security.hmac.compare_digest
    monkeypatch.setattr(security.hmac, "compare_digest", lambda a, b: calls.append(1) or real(a, b))
    cookie_only_browser().post("/elders", data=ELDER_FORM, headers={"X-CSRF-Token": TEST_CSRF})
    assert calls  # compare_digest was used, never "=="


# ---------------------------------------------------------------------------
# Login and registration are protected too (a forged login would sign you in as the attacker)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/login", "/register"])
def test_login_and_register_forms_need_the_token_too(engine, path):
    from app.db import get_db
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=engine)

    def use_test_database():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = use_test_database
    try:
        browser = anonymous_client()
        browser.get(path)  # gets an anonymous session with its own token
        data = {"email": "a@example.com", "password": "a-long-demo-password", "password_again": "a-long-demo-password", "name": "A"}
        assert browser.post(path, data=data, follow_redirects=False).status_code == 403
        assert browser.post(path, data={**data, "csrf_token": "nope"}, follow_redirects=False).status_code == 403
        assert anonymous_client().post(path, data=data, follow_redirects=False).status_code == 403  # no session at all
    finally:
        app.dependency_overrides.clear()


def test_logout_needs_the_token(household):
    assert cookie_only_browser().post("/logout", follow_redirects=False).status_code == 403
    assert cookie_only_browser().post("/logout", data={"csrf_token": TEST_CSRF}, follow_redirects=False).status_code == 303


# ---------------------------------------------------------------------------
# Origin check
# ---------------------------------------------------------------------------
def test_a_request_from_another_website_is_refused_even_with_the_right_token(household, db):
    before = everything(db)
    for origin in ("https://evil.example", "http://testserver.evil.example", "http://evil.example:80", "null"):
        reply = cookie_only_browser().post(
            "/elders", data=ELDER_FORM, headers={"X-CSRF-Token": TEST_CSRF, "Origin": origin}, follow_redirects=False
        )
        assert reply.status_code == 403, origin
    assert everything(db) == before


def test_a_request_from_this_same_site_is_accepted(household):
    reply = cookie_only_browser().post(
        "/elders", data=ELDER_FORM, headers={"X-CSRF-Token": TEST_CSRF, "Origin": "http://testserver"}, follow_redirects=False
    )
    assert reply.status_code == 303


# ---------------------------------------------------------------------------
# Reading never needs a token and never changes anything
# ---------------------------------------------------------------------------
def test_get_requests_need_no_token_and_change_nothing(household, db):
    before = everything(db)
    for method, path, _ in all_endpoints():
        if method != "GET" or (method, path) in PUBLIC:
            continue
        reply = cookie_only_browser().get(concrete(path).replace("/1/state", f"/{household[3].id}/state"), follow_redirects=False)
        assert reply.status_code in (200, 404), (path, reply.status_code)
    assert everything(db) == before


# ---------------------------------------------------------------------------
# Every page that has a form carries the token; our JavaScript sends it
# ---------------------------------------------------------------------------
def forms_and_tokens(html: str):
    """(number of <form method=post>, number of hidden csrf_token inputs) in a page."""
    forms = len(re.findall(r'<form[^>]*method="post"', html, flags=re.I))
    tokens = len(re.findall(r'<input type="hidden" name="csrf_token" value="[^"]+"', html))
    return forms, tokens


def test_every_post_form_in_every_page_has_a_csrf_field(household, db, client):
    elder, medicine, item, occurrence = household
    pages = ["/", "/elders/new", f"/elders/{elder.id}", "/reminders", "/voice", "/activity", "/login", "/register"]
    found = 0
    for path in pages:
        html = (client if path not in ("/login", "/register") else anonymous_client()).get(path).text
        forms, tokens = forms_and_tokens(html)
        assert forms == tokens, (path, forms, tokens)
        found += forms
    assert found >= 5  # the sign-out form on each page plus the real forms


def test_the_forms_with_rows_also_have_the_token(household, db, client):
    """The reminders page has one small form PER reminder (record an attempt)."""
    html = client.get("/reminders").text
    forms, tokens = forms_and_tokens(html)
    assert forms >= 3 and forms == tokens


def test_the_templates_cannot_gain_a_form_without_a_token():
    """A guard on the source: every <form method="post"> in a template is followed by a csrf_token input."""
    for path in (ROOT / "app" / "templates").glob("*.html"):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r'<form[^>]*method="post"[^>]*>', text, flags=re.I):
            following = text[match.end() : match.end() + 200]
            assert 'name="csrf_token"' in following, f"{path.name}: a POST form has no csrf_token field"


def test_every_page_has_the_token_in_a_meta_tag_for_javascript(client):
    assert 'meta name="csrf-token" content="' + TEST_CSRF + '"' in client.get("/").text


def test_the_phone_simulator_javascript_sends_the_token_on_every_request():
    script = (ROOT / "app" / "static" / "voice.js").read_text(encoding="utf-8")
    assert 'meta[name="csrf-token"]' in script
    assert "X-CSRF-Token" in script
    assert script.count("fetch(") == 1  # one place that sends requests, and it adds the header
    assert script.count("api(") >= 5


def test_the_token_never_appears_in_an_address(client):
    for path in ("/", "/reminders", "/voice", "/activity"):
        for link in re.findall(r'(?:href|action)="([^"]*)"', client.get(path).text):
            assert "csrf" not in link.lower(), link


def test_two_different_sessions_get_different_tokens():
    first = anonymous_client()
    second = anonymous_client()
    token_one = re.search(r'name="csrf-token" content="([^"]+)"', first.get("/login").text).group(1)
    token_two = re.search(r'name="csrf-token" content="([^"]+)"', second.get("/login").text).group(1)
    assert token_one != token_two
    assert len(token_one) >= 32
    # and the same browser keeps its token between visits
    assert re.search(r'name="csrf-token" content="([^"]+)"', first.get("/login").text).group(1) == token_one

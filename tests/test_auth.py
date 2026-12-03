"""R1: caregiver accounts, passwords, sign-in, sign-out, the login cookie and the signing secret.

All tests use throw-away databases (the `engine` fixture is in memory). The real data/dawai.db is never touched.
Passwords used here are fictional test strings.
"""

import base64
import json
import logging
import pathlib
import re
import time

import itsdangerous
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app import config, security
from app.main import app
from app.models import Caregiver
from app.services import auth
from helpers_auth import (
    DEFAULT_CAREGIVER_ID,
    TEST_CSRF,
    anonymous_client,
    ensure_caregiver,
    signed_cookie,
    signed_in_client,
)

ROOT = pathlib.Path(__file__).resolve().parent.parent
PASSWORD = "a-fictional-test-password"


def csrf_from(page_text: str) -> str:
    return re.search(r'<meta name="csrf-token" content="([^"]+)"', page_text).group(1)


@pytest.fixture
def anon(engine):
    """A browser that is not signed in, talking to the throw-away test database."""
    from app.db import get_db

    factory = sessionmaker(bind=engine)

    def use_test_database():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = use_test_database
    yield anonymous_client()
    app.dependency_overrides.clear()


def register_by_form(browser, email="rohan@example.com", name="Rohan Demo", password=PASSWORD, again=None):
    token = csrf_from(browser.get("/register").text)
    return browser.post(
        "/register",
        data={
            "csrf_token": token,
            "email": email,
            "name": name,
            "password": password,
            "password_again": password if again is None else again,
        },
        follow_redirects=False,
    )


def login_by_form(browser, email="rohan@example.com", password=PASSWORD, next_url=None):
    token = csrf_from(browser.get("/login").text)
    data = {"csrf_token": token, "email": email, "password": password}
    if next_url is not None:
        data["next"] = next_url
    return browser.post("/login", data=data, follow_redirects=False)


def count_caregivers(engine) -> int:
    with sessionmaker(bind=engine)() as db:
        return db.scalar(select(func.count()).select_from(Caregiver))


# ---------------------------------------------------------------------------
# Password hashing (scrypt from the standard library)
# ---------------------------------------------------------------------------
def test_a_hash_has_the_documented_format_and_never_contains_the_password():
    stored = auth.hash_password(PASSWORD)
    scheme, n, r, p, salt, digest = stored.split("$")
    assert (scheme, int(n), int(r), int(p)) == ("scrypt", auth.SCRYPT_N, auth.SCRYPT_R, auth.SCRYPT_P)
    assert len(base64.b64decode(salt)) == auth.SALT_BYTES
    assert len(base64.b64decode(digest)) == auth.SCRYPT_KEY_BYTES
    assert PASSWORD not in stored


def test_the_same_password_gives_a_different_hash_every_time_because_of_the_random_salt():
    assert auth.hash_password(PASSWORD) != auth.hash_password(PASSWORD)


def test_a_hash_accepts_the_right_password_and_refuses_the_wrong_one():
    stored = auth.hash_password(PASSWORD)
    assert auth.verify_password(PASSWORD, stored) is True
    assert auth.verify_password(PASSWORD + "x", stored) is False
    assert auth.verify_password(PASSWORD.upper(), stored) is False
    assert auth.verify_password("", stored) is False


def test_passwords_with_hindi_letters_and_emoji_work():
    stored = auth.hash_password("पासवर्ड-दादी-🙂-123")
    assert auth.verify_password("पासवर्ड-दादी-🙂-123", stored) is True
    assert auth.verify_password("पासवर्ड-दादी-123", stored) is False


@pytest.mark.parametrize(
    "broken",
    [
        "", "plaintext", "scrypt$1$2$3", "md5$16384$8$1$AAAA$AAAA", "scrypt$x$8$1$AAAA$AAAA",
        "scrypt$16384$8$1$!!!$AAAA", "scrypt$16384$8$1$AAAA$", "scrypt$999999999999$8$1$AAAA$AAAA",
        "scrypt$16384$999$1$AAAA$AAAA", "scrypt$16384$8$1$AAAA$AAAA$extra",
    ],
)  # fmt: skip
def test_a_damaged_stored_hash_simply_refuses_and_never_crashes(broken):
    assert auth.verify_password(PASSWORD, broken) is False


def test_verification_uses_a_constant_time_comparison(monkeypatch):
    calls = []
    real = auth.hmac.compare_digest
    monkeypatch.setattr(auth.hmac, "compare_digest", lambda a, b: calls.append(1) or real(a, b))
    auth.verify_password(PASSWORD, auth.hash_password(PASSWORD))
    assert calls == [1]


def test_authentication_still_does_the_slow_check_for_an_email_nobody_has(engine, monkeypatch):
    """An unknown email must cost as much as a known one, so response time does not reveal which emails exist."""
    checked = []
    real = auth.verify_password
    monkeypatch.setattr(auth, "verify_password", lambda pw, stored: checked.append(stored) or real(pw, stored))
    with sessionmaker(bind=engine)() as db:
        assert auth.authenticate(db, "nobody@example.com", PASSWORD) is None
    assert checked == [auth._DUMMY_HASH]


# ---------------------------------------------------------------------------
# 1. Registration succeeds   3. the password is stored as a hash
# ---------------------------------------------------------------------------
def test_the_register_page_opens_without_signing_in(anon):
    page = anon.get("/register")
    assert page.status_code == 200
    assert 'name="password_again"' in page.text
    assert 'name="csrf_token"' in page.text


def test_registration_creates_the_account_signs_in_and_goes_to_the_dashboard(anon, engine):
    reply = register_by_form(anon)
    assert reply.status_code == 303
    assert reply.headers["location"] == "/?notice=welcome"
    assert count_caregivers(engine) == 1

    dashboard = anon.get(reply.headers["location"])
    assert dashboard.status_code == 200
    assert "Signed in as Rohan Demo" in dashboard.text
    assert "Your account is ready" in dashboard.text


def test_the_password_is_stored_only_as_a_hash(anon, engine):
    register_by_form(anon, password="my-secret-demo-phrase-77")
    with sessionmaker(bind=engine)() as db:
        caregiver = db.scalar(select(Caregiver))
        assert caregiver.password_hash.startswith("scrypt$")
        everything = " ".join(str(getattr(caregiver, c.name)) for c in Caregiver.__table__.columns)
        assert "my-secret-demo-phrase-77" not in everything
        assert auth.verify_password("my-secret-demo-phrase-77", caregiver.password_hash)


def test_the_email_is_stored_in_lower_case_without_spaces(anon, engine):
    register_by_form(anon, email="  Rohan.Demo@Example.COM ")
    with sessionmaker(bind=engine)() as db:
        assert db.scalar(select(Caregiver.email)) == "rohan.demo@example.com"


def test_the_password_is_never_sent_back_to_the_browser(anon):
    reply = register_by_form(anon, password="a-long-demo-password", again="a-different-one-123")
    assert reply.status_code == 422
    assert "a-long-demo-password" not in reply.text
    assert "a-different-one-123" not in reply.text


# ---------------------------------------------------------------------------
# Registration checks (clear messages, nothing saved when something is wrong)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("changes", "field", "message"),
    [
        ({"email": ""}, "email", "valid email"),
        ({"email": "not-an-email"}, "email", "valid email"),
        ({"email": "a b@example.com"}, "email", "valid email"),
        ({"email": "x" * 250 + "@example.com"}, "email", "valid email"),
        ({"name": "   "}, "name", "enter your name"),
        ({"name": "n" * 101}, "name", "at most 100"),
        ({"password": "short", "again": "short"}, "password", "at least 10"),
        ({"password": "p" * 129, "again": "p" * 129}, "password", "at most 128"),
        ({"password": "password123", "again": "password123"}, "password", "too easy"),
        ({"password": "PASSWORD123", "again": "PASSWORD123"}, "password", "too easy"),
        ({"again": "a-different-password-1"}, "password_again", "not the same"),
    ],
)  # fmt: skip
def test_bad_registration_forms_are_refused_with_a_clear_message_and_save_nothing(anon, engine, changes, field, message):
    values = {"email": "rohan@example.com", "name": "Rohan Demo", "password": PASSWORD, "again": PASSWORD}
    values.update(changes)
    reply = register_by_form(
        anon, email=values["email"], name=values["name"], password=values["password"], again=values["again"]
    )
    assert reply.status_code == 422
    assert message in reply.text
    assert count_caregivers(engine) == 0


def test_a_password_equal_to_the_email_is_refused(anon, engine):
    reply = register_by_form(anon, email="long.address@example.com", password="long.address@example.com")
    assert reply.status_code == 422
    assert count_caregivers(engine) == 0


# ---------------------------------------------------------------------------
# 2. Duplicate email is refused
# ---------------------------------------------------------------------------
def test_a_second_account_with_the_same_email_is_refused_even_in_other_capitals(anon, engine):
    assert register_by_form(anon).status_code == 303
    second_browser = anonymous_client()
    reply = register_by_form(second_browser, email="ROHAN@example.com", name="Somebody Else", password="another-demo-password")
    assert reply.status_code == 409
    assert "cannot be used" in reply.text
    assert count_caregivers(engine) == 1


def test_the_database_itself_refuses_two_accounts_with_one_email(engine):
    from sqlalchemy.exc import IntegrityError

    with sessionmaker(bind=engine)() as db:
        ensure_caregiver(db, 1, email="same@example.com")
        db.add(Caregiver(email="same@example.com", name="x", password_hash="x", session_epoch=0))
        with pytest.raises(IntegrityError):
            db.commit()


# ---------------------------------------------------------------------------
# 4. Correct password permits login   5. Incorrect password is refused
# ---------------------------------------------------------------------------
def test_the_right_password_signs_in_and_goes_to_the_dashboard(anon):
    register_by_form(anon)
    other_browser = anonymous_client()
    reply = login_by_form(other_browser)
    assert reply.status_code == 303
    assert reply.headers["location"] == "/"
    assert other_browser.get("/").status_code == 200


def test_the_wrong_password_is_refused_and_nobody_is_signed_in(anon):
    register_by_form(anon)
    other_browser = anonymous_client()
    reply = login_by_form(other_browser, password="the-wrong-password-1")
    assert reply.status_code == 401
    assert auth_error_text(reply) in reply.text
    assert other_browser.get("/", follow_redirects=False).status_code == 303  # still sent to /login


def auth_error_text(reply):
    from app.routes.auth import GENERIC_LOGIN_ERROR

    return GENERIC_LOGIN_ERROR


def test_an_unknown_email_and_a_wrong_password_look_exactly_the_same(anon):
    register_by_form(anon)
    one = login_by_form(anonymous_client(), email="rohan@example.com", password="the-wrong-password-1")
    two = login_by_form(anonymous_client(), email="nobody@example.com", password="the-wrong-password-1")
    assert one.status_code == two.status_code == 401
    assert "The email or the password is not correct." in one.text
    assert "The email or the password is not correct." in two.text
    assert "not registered" not in one.text.lower() + two.text.lower()


def test_login_with_missing_fields_is_just_a_refusal(anon):
    register_by_form(anon)
    token = csrf_from(anonymous_client().get("/login").text)
    browser = anonymous_client()
    token = csrf_from(browser.get("/login").text)
    assert browser.post("/login", data={"csrf_token": token}, follow_redirects=False).status_code == 401
    assert browser.post("/login", data={"csrf_token": token, "email": "rohan@example.com"}).status_code == 401


def test_a_signed_in_person_who_opens_the_login_page_goes_to_the_dashboard(client):
    reply = client.get("/login", follow_redirects=False)
    assert reply.status_code == 303
    assert reply.headers["location"] == "/"


def test_login_sends_the_person_back_to_the_page_they_wanted(anon):
    register_by_form(anon)
    browser = anonymous_client()
    assert login_by_form(browser, next_url="/reminders?date=2026-11-12").headers["location"] == "/reminders?date=2026-11-12"


@pytest.mark.parametrize(
    "target",
    ["https://evil.example/", "//evil.example/", "/\\evil.example", "javascript:alert(1)", "evil.example", "/login", "", "/a\r\nb"],
)  # fmt: skip
def test_login_never_redirects_to_another_website(anon, target):
    register_by_form(anon)
    reply = login_by_form(anonymous_client(), next_url=target)
    assert reply.status_code == 303
    assert reply.headers["location"] == "/"


def test_an_unsigned_in_visitor_is_sent_to_login_and_then_back(anon):
    register_by_form(anon)
    browser = anonymous_client()
    first = browser.get("/reminders?date=2026-11-12", follow_redirects=False)
    assert first.status_code == 303
    assert first.headers["location"] == "/login?next=%2Freminders%3Fdate%3D2026-11-12"
    page = browser.get(first.headers["location"])
    assert 'name="next" value="/reminders?date=2026-11-12"' in page.text


# ---------------------------------------------------------------------------
# Too many wrong passwords
# ---------------------------------------------------------------------------
def test_five_wrong_passwords_lock_that_email_for_a_while_even_for_the_right_password(anon):
    register_by_form(anon)
    browser = anonymous_client()
    for _ in range(5):
        assert login_by_form(browser, password="the-wrong-password-1").status_code == 401
    locked = login_by_form(browser, password=PASSWORD)  # the RIGHT password, but too many wrong tries
    assert locked.status_code == 429
    assert "Too many wrong attempts" in locked.text
    assert browser.get("/", follow_redirects=False).status_code == 303  # and nobody was signed in


def test_the_lock_is_per_email_so_other_accounts_still_work(anon):
    register_by_form(anon)
    register_by_form(anonymous_client(), email="second@example.com", password="another-demo-password")
    browser = anonymous_client()
    for _ in range(5):
        login_by_form(browser, password="the-wrong-password-1")
    assert login_by_form(browser, email="second@example.com", password="another-demo-password").status_code == 303


def test_a_correct_login_clears_the_wrong_attempts():
    throttle = auth.LoginThrottle(limit=3, window_seconds=60)
    for _ in range(2):
        throttle.record_failure("1.2.3.4", "a@example.com", now=100)
    throttle.clear("1.2.3.4", "a@example.com")
    assert throttle.blocked("1.2.3.4", "a@example.com", now=101) is False


def test_the_throttle_blocks_at_the_limit_and_forgets_after_the_window():
    throttle = auth.LoginThrottle(limit=3, window_seconds=60)
    for moment in (100, 101, 102):
        assert throttle.blocked("1.2.3.4", "a@example.com", now=moment) is False
        throttle.record_failure("1.2.3.4", "a@example.com", now=moment)
    assert throttle.blocked("1.2.3.4", "a@example.com", now=103) is True
    assert throttle.blocked("1.2.3.4", "other@example.com", now=103) is False  # another email: not blocked
    assert throttle.blocked("9.9.9.9", "a@example.com", now=103) is False  # another address: not blocked
    assert throttle.blocked("1.2.3.4", "a@example.com", now=100 + 59) is True  # all three are still inside the window
    assert throttle.blocked("1.2.3.4", "a@example.com", now=102 + 60) is False  # all three are now older than the window


def test_one_address_cannot_try_endless_different_emails():
    throttle = auth.LoginThrottle(limit=5, window_seconds=60, per_address_limit=6)
    for number in range(6):
        throttle.record_failure("1.2.3.4", f"user{number}@example.com", now=10)
    assert throttle.blocked("1.2.3.4", "brand-new@example.com", now=11) is True
    assert throttle.blocked("5.6.7.8", "brand-new@example.com", now=11) is False


def test_the_throttle_does_not_grow_without_limit():
    throttle = auth.LoginThrottle(limit=5, window_seconds=60)
    for number in range(auth.LoginThrottle.MAX_REMEMBERED + 50):
        throttle.record_failure("1.2.3.4", f"user{number}@example.com", now=10)
    assert len(throttle._failures) <= auth.LoginThrottle.MAX_REMEMBERED + 1


# ---------------------------------------------------------------------------
# 6. Logout invalidates the session
# ---------------------------------------------------------------------------
def test_logout_ends_the_session_and_the_old_cookie_stops_working(anon):
    register_by_form(anon)
    old_cookie = anon.cookies.get(security.SESSION_COOKIE)
    assert anon.get("/").status_code == 200

    reply = anon.post("/logout", data={"csrf_token": csrf_from(anon.get("/").text)}, follow_redirects=False)
    assert reply.status_code == 303
    assert reply.headers["location"] == "/login?notice=signed_out"
    assert anon.get("/", follow_redirects=False).status_code == 303  # this browser: signed out

    # Somebody who copied the cookie earlier gets nothing either: the server counts the sign-out.
    thief = anonymous_client()
    thief.cookies.set(security.SESSION_COOKIE, old_cookie)
    assert thief.get("/", follow_redirects=False).status_code == 303
    assert thief.get("/api/voice/ringing").status_code == 401


def test_logout_adds_one_to_the_caregivers_session_epoch(anon, engine):
    register_by_form(anon)
    with sessionmaker(bind=engine)() as db:
        assert db.scalar(select(Caregiver.session_epoch)) == 0
    anon.post("/logout", data={"csrf_token": csrf_from(anon.get("/").text)})
    with sessionmaker(bind=engine)() as db:
        assert db.scalar(select(Caregiver.session_epoch)) == 1


def test_logout_needs_the_csrf_token_and_a_get_does_not_log_out(anon):
    register_by_form(anon)
    assert anon.post("/logout", follow_redirects=False).status_code == 403  # no token: refused
    assert anon.get("/", follow_redirects=False).status_code == 200  # still signed in
    assert anon.get("/logout", follow_redirects=False).status_code == 405
    assert anon.get("/", follow_redirects=False).status_code == 200


def test_signing_in_again_after_logout_works(anon):
    register_by_form(anon)
    anon.post("/logout", data={"csrf_token": csrf_from(anon.get("/").text)})
    assert login_by_form(anon).status_code == 303
    assert anon.get("/").status_code == 200


def test_after_logout_the_login_page_says_so(anon):
    register_by_form(anon)
    reply = anon.post(
        "/logout", data={"csrf_token": csrf_from(anon.get("/").text)}, follow_redirects=True
    )
    assert reply.status_code == 200
    assert "You have been signed out." in reply.text
    assert "Signed in as" not in reply.text


# ---------------------------------------------------------------------------
# Session: expiry, tampering, wrong secret, deleted account
# ---------------------------------------------------------------------------
def browser_with_cookie(value):
    browser = anonymous_client()
    browser.cookies.set(security.SESSION_COOKIE, value)
    return browser


def test_a_good_cookie_is_accepted(client):
    assert client.get("/", follow_redirects=False).status_code == 200


def test_a_cookie_older_than_the_session_hours_is_refused(client, monkeypatch):
    monkeypatch.setattr(config.settings.__class__, "session_hours", 8, raising=False)
    old = int(time.time()) - 8 * 3600 - 60
    browser = browser_with_cookie(signed_cookie(DEFAULT_CAREGIVER_ID, issued_at=old))
    assert browser.get("/", follow_redirects=False).status_code == 303


def test_a_cookie_just_inside_the_session_hours_is_accepted(client):
    recent = int(time.time()) - 8 * 3600 + 120
    browser = browser_with_cookie(signed_cookie(DEFAULT_CAREGIVER_ID, issued_at=recent))
    assert browser.get("/", follow_redirects=False).status_code == 200


def test_a_cookie_from_the_future_is_refused(client):
    browser = browser_with_cookie(signed_cookie(DEFAULT_CAREGIVER_ID, issued_at=int(time.time()) + 3600))
    assert browser.get("/", follow_redirects=False).status_code == 303


def test_a_cookie_with_the_wrong_epoch_is_refused(client):
    assert browser_with_cookie(signed_cookie(DEFAULT_CAREGIVER_ID, epoch=7)).get("/", follow_redirects=False).status_code == 303


def test_a_cookie_for_an_account_that_does_not_exist_is_refused(client):
    assert browser_with_cookie(signed_cookie(4242)).get("/", follow_redirects=False).status_code == 303


def test_a_changed_cookie_is_refused(client):
    good = signed_cookie(DEFAULT_CAREGIVER_ID)
    payload, _, signature = good.partition(".")
    forged_payload = base64.b64encode(json.dumps({"cid": 1, "epoch": 0, "iat": int(time.time()), "csrf": "x", "extra": 1}).encode()).decode()
    for forged in (good[:-2] + ("AA" if not good.endswith("AA") else "BB"), forged_payload + "." + signature, "garbage", ""):
        assert browser_with_cookie(forged).get("/", follow_redirects=False).status_code == 303, forged


def test_a_cookie_signed_with_another_secret_is_refused(client):
    payload = {"cid": DEFAULT_CAREGIVER_ID, "epoch": 0, "iat": int(time.time()), "csrf": TEST_CSRF}
    data = base64.b64encode(json.dumps(payload).encode())
    forged = itsdangerous.TimestampSigner("an-attackers-guess-of-the-secret-0123456789").sign(data).decode()
    assert browser_with_cookie(forged).get("/", follow_redirects=False).status_code == 303


@pytest.mark.parametrize(
    "payload",
    [
        {"cid": "1", "epoch": 0, "iat": 1}, {"cid": True, "epoch": 0, "iat": 1}, {"cid": 1.5, "epoch": 0, "iat": 1},
        {"cid": None, "epoch": 0, "iat": 1}, {"epoch": 0, "iat": 1}, {"cid": 1}, {"cid": [1], "epoch": 0, "iat": 1},
    ],
)  # fmt: skip
def test_a_cookie_with_the_wrong_kind_of_values_is_refused(client, payload):
    data = base64.b64encode(json.dumps({**payload, "csrf": TEST_CSRF}).encode())
    value = itsdangerous.TimestampSigner(__import__("os").environ["SESSION_SECRET"]).sign(data).decode()
    assert browser_with_cookie(value).get("/", follow_redirects=False).status_code == 303


# ---------------------------------------------------------------------------
# 19 (part). The cookie itself: flags, contents
# ---------------------------------------------------------------------------
def test_the_login_cookie_is_httponly_samesite_lax_with_an_expiry_and_not_secure_on_plain_http(anon):
    reply = register_by_form(anon)
    header = next(h for h in reply.headers.get_list("set-cookie") if h.startswith(security.SESSION_COOKIE))
    lowered = header.lower()
    assert "httponly" in lowered
    assert "samesite=lax" in lowered
    assert "path=/" in lowered
    assert f"max-age={config.settings.session_hours * 3600}" in lowered
    assert "secure" not in lowered.replace("samesite", "")  # development over http://localhost


def test_the_cookie_options_become_secure_when_the_setting_is_on():
    from types import SimpleNamespace

    options = security.session_middleware_options(SimpleNamespace(session_hours=8, session_cookie_secure=True), "x" * 40)
    assert options["https_only"] is True
    assert options["same_site"] == "lax"
    assert options["max_age"] == 8 * 3600
    assert options["session_cookie"] == security.SESSION_COOKIE


def test_the_running_app_uses_exactly_those_cookie_options():
    layer = next(m for m in app.user_middleware if m.cls.__name__ == "SessionMiddleware")
    assert layer.kwargs["same_site"] == "lax"
    assert layer.kwargs["https_only"] == config.settings.session_cookie_secure
    assert layer.kwargs["max_age"] == config.settings.session_hours * 3600
    assert layer.kwargs["session_cookie"] == security.SESSION_COOKIE


def test_the_cookie_holds_no_password_no_hash_and_not_the_secret(anon):
    register_by_form(anon, password="my-secret-demo-phrase-77")
    raw = anon.cookies.get(security.SESSION_COOKIE)
    decoded = base64.b64decode(raw.split(".")[0]).decode()
    contents = json.loads(decoded)
    assert set(contents) == {"cid", "epoch", "iat", "csrf"}
    for forbidden in ("my-secret-demo-phrase-77", "scrypt$", __import__("os").environ["SESSION_SECRET"]):
        assert forbidden not in raw and forbidden not in decoded


def test_sign_in_makes_a_brand_new_csrf_token(anon):
    before = csrf_from(anon.get("/login").text)
    register_by_form(anon)  # makes its own session; use the login path for the comparison
    anon.post("/logout", data={"csrf_token": csrf_from(anon.get("/").text)})
    fresh = anonymous_client()
    first_token = csrf_from(fresh.get("/login").text)
    login_by_form(fresh)
    assert csrf_from(fresh.get("/").text) != first_token != before


def test_pages_are_not_cached_and_have_the_basic_safety_headers(client):
    page = client.get("/")
    assert page.headers["cache-control"] == "no-store"
    assert page.headers["x-frame-options"] == "DENY"
    assert page.headers["x-content-type-options"] == "nosniff"
    assert client.get("/static/style.css").headers.get("cache-control") != "no-store"


# ---------------------------------------------------------------------------
# The signing secret
# ---------------------------------------------------------------------------
def test_production_refuses_to_start_without_a_secret():
    with pytest.raises(security.SecurityConfigError, match="SESSION_SECRET"):
        security.resolve_session_secret("production", "")
    with pytest.raises(security.SecurityConfigError):
        security.resolve_session_secret("production", "   ")


def test_production_refuses_a_short_secret():
    with pytest.raises(security.SecurityConfigError):
        security.resolve_session_secret("production", "too-short-secret")


def test_production_accepts_a_strong_secret_and_returns_it_unchanged():
    secret = "s" * 40
    assert security.resolve_session_secret("production", secret) == secret


def test_development_without_a_secret_makes_a_random_one_each_time_and_warns(caplog):
    with caplog.at_level(logging.WARNING):
        first = security.resolve_session_secret("development", "")
        second = security.resolve_session_secret("development", "")
    assert first != second
    assert len(first) >= security.MIN_SECRET_LENGTH
    assert "SESSION_SECRET is not set" in caplog.text


def test_the_secret_is_never_written_to_the_log(caplog):
    configured = "this-is-my-very-long-development-secret-123456"
    with caplog.at_level(logging.DEBUG):
        security.resolve_session_secret("development", configured)
        security.resolve_session_secret("development", "short")
        security.resolve_session_secret("development", "")
        random_secret = security.resolve_session_secret("development", "")
    assert configured not in caplog.text and "short" not in caplog.text.replace("shorter", "")
    assert random_secret not in caplog.text


def test_the_settings_read_the_secret_and_the_mode_from_the_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SESSION_SECRET", "e" * 40)
    monkeypatch.delenv("SESSION_COOKIE_SECURE", raising=False)
    loaded = config.load_settings()
    assert loaded.app_env == "production"
    assert loaded.session_secret == "e" * 40
    assert loaded.session_cookie_secure is True  # production default


def test_the_cookie_is_https_only_in_production_unless_switched_off_and_off_in_development(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "0")
    assert config.load_settings().session_cookie_secure is False
    monkeypatch.delenv("APP_ENV")
    monkeypatch.delenv("SESSION_COOKIE_SECURE")
    assert config.load_settings().session_cookie_secure is False
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "1")
    assert config.load_settings().session_cookie_secure is True


def test_an_unknown_app_env_is_treated_as_development_not_as_a_silent_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "prod ")
    assert config.load_settings().app_env == "development"


def test_the_session_hours_setting_has_a_sensible_default_and_can_be_changed(monkeypatch):
    monkeypatch.delenv("SESSION_HOURS", raising=False)
    assert config.load_settings().session_hours == 8
    monkeypatch.setenv("SESSION_HOURS", "2")
    assert config.load_settings().session_hours == 2


def test_no_signing_secret_or_password_is_written_in_the_source_files():
    """The source, the example settings and docker-compose.yml must not contain a secret value."""
    for path in list((ROOT / "app").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"secret_key\s*=\s*[\"'][^\"']+[\"']", text), path
        assert not re.search(r"SESSION_SECRET\s*=\s*[\"'][^\"']+[\"']", text), path
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    values = [line.split("=", 1)[1].strip() for line in example.splitlines() if line.startswith("SESSION_SECRET=")]
    assert values == [""]  # the line exists and is EMPTY
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    for line in compose.splitlines():
        if "SESSION_SECRET" in line and not line.lstrip().startswith("#"):
            assert "${SESSION_SECRET" in line, line  # only a pass-through from the environment, never a value


def test_the_password_and_secret_are_not_logged_when_signing_in(anon, caplog):
    with caplog.at_level(logging.DEBUG):
        register_by_form(anon, password="my-secret-demo-phrase-77")
        login_by_form(anonymous_client(), password="my-WRONG-demo-phrase-88")
    assert "my-secret-demo-phrase-77" not in caplog.text
    assert "my-WRONG-demo-phrase-88" not in caplog.text
    assert __import__("os").environ["SESSION_SECRET"] not in caplog.text
    assert "rohan@example.com" not in caplog.text  # not even the email


def test_the_documentation_pages_that_list_every_address_are_switched_off(anon):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert anon.get(path, follow_redirects=False).status_code in (303, 404), path
    assert app.docs_url is None and app.openapi_url is None


def test_signing_in_does_not_need_any_paid_service_or_extra_package():
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "itsdangerous" in text
    for name in ("passlib", "bcrypt", "argon2", "fastapi-users", "authlib", "flask", "django", "stripe", "twilio"):
        assert name not in text.lower()

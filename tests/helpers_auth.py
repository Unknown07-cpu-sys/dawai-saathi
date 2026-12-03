"""Builders for the sign-in tests (R1). Not a test file itself.

The tests must never use the real database, and they must be fast. So:
  * caregivers are written straight into the throw-away test database (the password hash is computed ONCE per run);
  * a test browser is given a correctly SIGNED login cookie made here, instead of walking through the sign-in
    form every time. The few tests about the sign-in form itself do use the real form.
The signing secret of the test run is random (set in conftest.py) and exists only in memory.
"""

import base64
import json
import os
import time

import itsdangerous
from fastapi.testclient import TestClient

from app.main import app
from app.models import Caregiver
from app.security import SESSION_COOKIE
from app.services import demo_data
from app.services.auth import hash_password

DEFAULT_CAREGIVER_ID = 1
DEFAULT_EMAIL = "rohan.demo@example.com"
DEFAULT_PASSWORD = "demo-password-for-tests"  # a fictional test password, not used anywhere real
TEST_CSRF = "test-csrf-token-0123456789"

_HASH_CACHE: dict[str, str] = {}


def password_hash_for(password: str) -> str:
    """scrypt is slow on purpose, so each distinct test password is hashed only once per run."""
    if password not in _HASH_CACHE:
        _HASH_CACHE[password] = hash_password(password)
    return _HASH_CACHE[password]


def ensure_caregiver(
    db, caregiver_id: int = DEFAULT_CAREGIVER_ID, *, email: str | None = None, password: str = DEFAULT_PASSWORD, name=None
) -> Caregiver:
    """The caregiver with this id (created if missing). Safe to call many times."""
    caregiver = db.get(Caregiver, caregiver_id)
    if caregiver is None:
        caregiver = Caregiver(
            id=caregiver_id,
            email=email or (DEFAULT_EMAIL if caregiver_id == DEFAULT_CAREGIVER_ID else f"caregiver{caregiver_id}@example.com"),
            name=name or f"Demo Caregiver {caregiver_id}",
            password_hash=password_hash_for(password),
            session_epoch=0,
        )
        db.add(caregiver)
        db.commit()
    return caregiver


def seed_owned_demo(db, caregiver_id: int = DEFAULT_CAREGIVER_ID) -> None:
    """The fictional demo elder (three verified medicines) OWNED by this caregiver, plus today's reminders."""
    ensure_caregiver(db, caregiver_id)
    demo_data.seed_demo_data(db, caregiver_id)
    demo_data.ensure_today(db, caregiver_id)


def signed_cookie(caregiver_id: int, *, epoch: int = 0, issued_at: int | None = None, csrf: str = TEST_CSRF) -> str:
    """A login cookie exactly as the app would have signed it (same secret, same format)."""
    payload = {"cid": caregiver_id, "epoch": epoch, "iat": int(time.time()) if issued_at is None else issued_at, "csrf": csrf}
    data = base64.b64encode(json.dumps(payload).encode("utf-8"))
    return itsdangerous.TimestampSigner(os.environ["SESSION_SECRET"]).sign(data).decode("utf-8")


def signed_in_client(caregiver_id: int = DEFAULT_CAREGIVER_ID, **cookie_options) -> TestClient:
    """A test browser that is signed in as this caregiver and sends the CSRF token the way our pages do."""
    csrf = cookie_options.get("csrf", TEST_CSRF)
    browser = TestClient(app, headers={"X-CSRF-Token": csrf})
    browser.cookies.set(SESSION_COOKIE, signed_cookie(caregiver_id, **cookie_options))
    return browser


def anonymous_client() -> TestClient:
    """A test browser that is not signed in (no cookie, no token)."""
    return TestClient(app)

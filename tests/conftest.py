"""Shared test setup (pytest loads this file automatically).

Every test gets its OWN brand-new database that lives only in memory. So tests never
touch data/dawai.db, and one test can never disturb another.

IMPORTANT LIMIT OF THIS TEST SUITE: it does NOT run the app's startup code (the FastAPI
"lifespan" in app/main.py, which creates the tables of the real data/dawai.db). The tests
build their own tables with init_db(engine) instead. So a green pytest run does not prove
that the real server starts. That is why the manual startup check in README.md
("Mandatory completion check") must also pass before Milestone 1 counts as finished.
"""

import os
import secrets

# The login cookie needs a signing secret. The tests use a random one that exists only in memory for this run,
# set BEFORE the app is imported. (It must never be a fixed value, and it is never written anywhere.)
os.environ["SESSION_SECRET"] = secrets.token_urlsafe(48)
os.environ.pop("APP_ENV", None)

import pytest  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db import get_db, init_db, make_engine  # noqa: E402
from app.main import app  # noqa: E402
from helpers_auth import DEFAULT_CAREGIVER_ID, ensure_caregiver, signed_in_client  # noqa: E402
from app.services.auth import login_throttle  # noqa: E402


@pytest.fixture
def engine():
    """A fresh, empty, in-memory database with all seven tables created."""
    test_engine = make_engine("sqlite://")
    init_db(test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def db(engine):
    """A database session for tests that talk to the database directly."""
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


@pytest.fixture(autouse=True)
def _fresh_login_throttle():
    """The wrong-password counter lives in memory; every test starts with an empty one."""
    login_throttle.reset()
    yield
    login_throttle.reset()


@pytest.fixture
def client(engine):
    """A pretend browser, SIGNED IN as the default demo caregiver (id 1). It talks to the real app, but the
    app uses the test database. For a browser that is not signed in, use helpers_auth.anonymous_client()."""
    test_session_factory = sessionmaker(bind=engine)

    def use_test_database():
        session = test_session_factory()
        try:
            yield session
        finally:
            session.close()

    # "Whenever a route asks for get_db, give it the test database instead."
    app.dependency_overrides[get_db] = use_test_database
    with test_session_factory() as setup:
        ensure_caregiver(setup)  # the account that the signed-in test browser belongs to
    # No "with" here on purpose: "with TestClient(app)" would run the lifespan startup code
    # and create the real data/dawai.db. Without it the lifespan is NOT run (see the top of this file).
    yield signed_in_client(DEFAULT_CAREGIVER_ID)
    app.dependency_overrides.clear()

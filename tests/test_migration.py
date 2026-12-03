"""R1 database migration and the first-account claim.

The fixture tests/fixtures/legacy_r2_dump.sql is a REAL database made by the R2 code (commit b5d975f, before
accounts existed): one fictional elder, 3 medicines, 3 schedule items, 3 reminders, 4 call attempts, 2 elder reports
and 2 caregiver notes. Every test loads it into a throw-away file under pytest's tmp_path. The real
data/dawai.db is never opened.
"""

import pathlib
import sqlite3

import pytest
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app import migrations
from app.db import get_db, init_db, make_engine
from app.main import app
from app.models import Caregiver, Elder
from app.services import auth
from helpers_auth import signed_in_client

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "legacy_r2_dump.sql"
OLD_TABLES = [
    "elders", "medicines", "schedule_items", "reminder_occurrences", "call_attempts", "elder_reports", "notifications",
]  # fmt: skip
EXPECTED_ROWS = {
    "elders": 1, "medicines": 3, "schedule_items": 3, "reminder_occurrences": 3,
    "call_attempts": 4, "elder_reports": 2, "notifications": 2,
}  # fmt: skip


def build_legacy_file(directory) -> pathlib.Path:
    """A fresh copy of the R2 database (made from the dump) in a throw-away folder."""
    database_file = pathlib.Path(directory) / "legacy.db"
    connection = sqlite3.connect(database_file)
    connection.executescript(FIXTURE.read_text(encoding="utf-8"))
    connection.commit()
    connection.close()
    return database_file


def snapshot(database_file, skip_columns=()) -> dict:
    """Every row of every old table, read with plain sqlite3 (so SQLAlchemy cannot hide a change)."""
    connection = sqlite3.connect(database_file)
    connection.row_factory = sqlite3.Row
    try:
        result = {}
        for table in OLD_TABLES:
            rows = connection.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
            result[table] = [{k: row[k] for k in row.keys() if k not in skip_columns} for row in rows]
        return result
    finally:
        connection.close()


@pytest.fixture
def legacy(tmp_path):
    database_file = build_legacy_file(tmp_path)
    engine = make_engine(f"sqlite:///{database_file.as_posix()}")
    yield database_file, engine
    engine.dispose()


# ---------------------------------------------------------------------------
# The fixture itself is what it claims to be
# ---------------------------------------------------------------------------
def test_the_fixture_really_is_an_r2_database_without_accounts(legacy):
    database_file, engine = legacy
    inspector = inspect(engine)
    assert "caregivers" not in inspector.get_table_names()
    assert "caregiver_id" not in [c["name"] for c in inspector.get_columns("elders")]
    assert {t: len(rows) for t, rows in snapshot(database_file).items()} == EXPECTED_ROWS


# ---------------------------------------------------------------------------
# 14. The migration keeps every old record
# ---------------------------------------------------------------------------
def test_migration_adds_the_table_the_column_and_the_index(legacy):
    _, engine = legacy
    init_db(engine)
    inspector = inspect(engine)
    assert "caregivers" in inspector.get_table_names()
    assert "caregiver_id" in [c["name"] for c in inspector.get_columns("elders")]
    assert "ix_elders_caregiver_id" in [i["name"] for i in inspector.get_indexes("elders")]
    foreign_keys = inspector.get_foreign_keys("elders")
    assert [(fk["constrained_columns"], fk["referred_table"]) for fk in foreign_keys] == [(["caregiver_id"], "caregivers")]


def test_migration_preserves_every_old_row_exactly(legacy):
    database_file, engine = legacy
    before = snapshot(database_file)
    init_db(engine)
    after = snapshot(database_file, skip_columns=("caregiver_id",))  # the new column is the only difference allowed
    assert after == before
    assert {t: len(rows) for t, rows in after.items()} == EXPECTED_ROWS


def test_old_elders_have_no_owner_until_somebody_claims_them(legacy):
    _, engine = legacy
    init_db(engine)
    with Session(engine) as db:
        assert [e.caregiver_id for e in db.scalars(select(Elder))] == [None]
        assert db.scalar(select(func.count()).select_from(Caregiver)) == 0


def test_migration_leaves_no_broken_foreign_keys(legacy):
    _, engine = legacy
    init_db(engine)
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_key_check")).fetchall() == []
        assert connection.execute(text("PRAGMA integrity_check")).scalar() == "ok"


def test_the_migrated_tables_match_a_brand_new_database(legacy, engine):
    """An upgraded database and a new one have the same columns, so the app cannot tell them apart."""
    _, upgraded = legacy
    init_db(upgraded)
    for table in OLD_TABLES + ["caregivers"]:
        assert [c["name"] for c in inspect(upgraded).get_columns(table)] == [
            c["name"] for c in inspect(engine).get_columns(table)
        ], table


# ---------------------------------------------------------------------------
# 15. Running it twice is harmless
# ---------------------------------------------------------------------------
def test_the_migration_can_run_twice_and_the_second_run_changes_nothing(legacy):
    database_file, engine = legacy
    assert migrations.upgrade(engine) == ["added elders.caregiver_id"]  # the first run does the work
    first = snapshot(database_file)
    assert migrations.upgrade(engine) == []
    init_db(engine)
    init_db(engine)
    assert snapshot(database_file) == first


def test_the_upgrade_reports_what_it_changed_only_the_first_time(tmp_path):
    database_file = build_legacy_file(tmp_path)
    engine = make_engine(f"sqlite:///{database_file.as_posix()}")
    try:
        assert migrations.upgrade(engine) == ["added elders.caregiver_id"]
        assert migrations.upgrade(engine) == []
    finally:
        engine.dispose()


def test_the_migration_finishes_a_half_done_upgrade(legacy):
    """caregivers table already there, column missing (e.g. an earlier run was interrupted)."""
    database_file, engine = legacy
    connection = sqlite3.connect(database_file)
    connection.execute(
        "CREATE TABLE caregivers (id INTEGER NOT NULL, email VARCHAR(254) NOT NULL, name VARCHAR(100) NOT NULL, "
        "password_hash VARCHAR(255) NOT NULL, session_epoch INTEGER NOT NULL, created_at DATETIME NOT NULL, "
        "PRIMARY KEY (id), CONSTRAINT uq_caregivers_email UNIQUE (email))"
    )
    connection.commit()
    connection.close()
    before = snapshot(database_file)
    init_db(engine)
    assert "caregiver_id" in [c["name"] for c in inspect(engine).get_columns("elders")]
    assert snapshot(database_file, skip_columns=("caregiver_id",)) == before


def test_the_migration_adds_a_missing_index_when_the_column_exists(legacy):
    database_file, engine = legacy
    init_db(engine)
    with engine.begin() as connection:
        connection.execute(text("DROP INDEX ix_elders_caregiver_id"))
    assert "ix_elders_caregiver_id" not in [i["name"] for i in inspect(engine).get_indexes("elders")]
    migrations.upgrade(engine)
    assert "ix_elders_caregiver_id" in [i["name"] for i in inspect(engine).get_indexes("elders")]


# ---------------------------------------------------------------------------
# 21. Elder reports are still append-only after the migration
# ---------------------------------------------------------------------------
def test_the_append_only_triggers_survive_the_migration(legacy):
    _, engine = legacy
    init_db(engine)
    with engine.connect() as connection:
        names = connection.execute(text("SELECT name FROM sqlite_master WHERE type = 'trigger'")).scalars().all()
    assert sorted(names) == ["elder_reports_no_delete", "elder_reports_no_update"]


@pytest.mark.parametrize(
    "statement",
    ["UPDATE elder_reports SET heard_text = 'changed' WHERE id = 1", "DELETE FROM elder_reports WHERE id = 1"],
)
def test_old_reports_still_cannot_be_changed_or_deleted_after_the_migration(legacy, statement):
    database_file, engine = legacy
    init_db(engine)
    before = snapshot(database_file)
    with pytest.raises(DBAPIError, match="append-only"):
        with engine.begin() as connection:
            connection.execute(text(statement))
    assert snapshot(database_file) == before


# ---------------------------------------------------------------------------
# 16 + 17. The first account claims the old elders; nobody after that does
# ---------------------------------------------------------------------------
def register(db, email, name="Rohan Demo", password="a-long-demo-password"):
    return auth.register_caregiver(db, email, name, password)


def test_the_first_caregiver_claims_the_old_demo_elder(legacy):
    _, engine = legacy
    init_db(engine)
    with Session(engine) as db:
        registered = register(db, "first@example.com")
        assert registered.claimed_elders == 1
        assert registered.caregiver.id == 1
        assert [e.caregiver_id for e in db.scalars(select(Elder))] == [registered.caregiver.id]


def test_the_second_caregiver_cannot_claim_anything(legacy):
    _, engine = legacy
    init_db(engine)
    with Session(engine) as db:
        first = register(db, "first@example.com")
        second = register(db, "second@example.com")
        assert second.claimed_elders == 0
        assert [e.caregiver_id for e in db.scalars(select(Elder))] == [first.caregiver.id]


def test_a_caregiver_who_registers_later_never_gets_elders_that_appear_unowned_afterwards(legacy):
    """Only the very FIRST account (the lowest id) may claim. Even if an unowned elder shows up later, account 2
    and 3 cannot take it."""
    _, engine = legacy
    init_db(engine)
    with Session(engine) as db:
        register(db, "first@example.com")
        db.execute(
            text(
                "INSERT INTO elders (name, address_as, phone, language, caregiver_name, consent_given, created_at) "
                "VALUES ('Later Elder', 'x', '+91 90000 00009', 'hi', 'c', 0, '2026-12-01 00:00:00')"
            )
        )
        db.commit()
        third = register(db, "second@example.com")
        assert third.claimed_elders == 0
        assert db.scalar(select(Elder.caregiver_id).where(Elder.name == "Later Elder")) is None


def test_creating_the_account_and_claiming_the_elders_happen_together_or_not_at_all(legacy, monkeypatch):
    _, engine = legacy
    init_db(engine)

    def fail(self):
        raise RuntimeError("the disk is full (pretend)")

    with Session(engine) as db:
        monkeypatch.setattr(Session, "commit", fail)
        with pytest.raises(RuntimeError):
            register(db, "first@example.com")
        monkeypatch.undo()
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Caregiver)) == 0  # no account was left behind
        assert [e.caregiver_id for e in db.scalars(select(Elder))] == [None]  # and nothing was claimed


def test_a_refused_duplicate_email_claims_nothing(legacy):
    _, engine = legacy
    init_db(engine)
    with Session(engine) as db:
        register(db, "first@example.com")
        with pytest.raises(auth.EmailTaken):
            register(db, "FIRST@example.com")  # the same email in capitals
        assert db.scalar(select(func.count()).select_from(Caregiver)) == 1


def test_an_empty_database_gives_the_first_caregiver_nothing_to_claim(engine):
    with Session(engine) as db:
        assert register(db, "first@example.com").claimed_elders == 0


# ---------------------------------------------------------------------------
# 20. The migrated demo elder works in the real app, for the first account only
# ---------------------------------------------------------------------------
@pytest.fixture
def migrated_app(legacy):
    _, engine = legacy
    init_db(engine)
    factory = sessionmaker(bind=engine)

    def use_this_file():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = use_this_file
    yield factory
    app.dependency_overrides.clear()


def test_after_migration_the_first_caregiver_sees_the_old_demo_data_and_the_second_sees_none(migrated_app):
    with migrated_app() as db:
        first = register(db, "first@example.com", "First Caregiver")
        second = register(db, "second@example.com", "Second Caregiver")
        first_id, second_id = first.caregiver.id, second.caregiver.id

    page = signed_in_client(first_id).get("/")
    assert page.status_code == 200
    assert "Kamla Devi (demo)" in page.text

    other = signed_in_client(second_id).get("/")
    assert other.status_code == 200
    assert "Kamla Devi" not in other.text

    assert signed_in_client(first_id).get("/elders/1").status_code == 200
    assert signed_in_client(second_id).get("/elders/1").status_code == 404

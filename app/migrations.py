"""Small, safe database upgrades for databases that were made by an older version of the app.

Why this file exists: `Base.metadata.create_all` creates tables that are MISSING, but it never changes a
table that already exists. R1 adds the table `caregivers` and the column `elders.caregiver_id`. A database
made by the R2 build already has an `elders` table without that column, so it must be upgraded by hand.

The rules of every upgrade here:
  * It NEVER deletes or recreates anything, and never touches the rows of any table.
  * It looks first (PRAGMA table_info) and only adds what is missing, so running it twice does nothing.
  * It does everything in one transaction: if a step fails, nothing is half-done.

`upgrade(engine)` is called by init_db() every time the app starts.
"""

import logging

from sqlalchemy import Engine, text

from app.models import Caregiver

logger = logging.getLogger(__name__)


def _columns(connection, table: str) -> set[str]:
    return {row[1] for row in connection.execute(text(f"PRAGMA table_info({table})"))}


def upgrade(target_engine: Engine) -> list[str]:
    """Bring an older database up to date. Returns what was changed (an empty list means: nothing to do)."""
    changes: list[str] = []
    with target_engine.begin() as connection:
        # 1. the caregivers table (create_all normally made it already; checkfirst makes this safe either way)
        Caregiver.__table__.create(connection, checkfirst=True)

        # 2. the owner column on elders (an R2 database does not have it)
        if "caregiver_id" not in _columns(connection, "elders"):
            connection.execute(text("ALTER TABLE elders ADD COLUMN caregiver_id INTEGER REFERENCES caregivers(id)"))
            changes.append("added elders.caregiver_id")

        # 3. the index that makes "this caregiver's elders" fast (the name matches what the model declares)
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_elders_caregiver_id ON elders (caregiver_id)"))
    for change in changes:
        logger.info("Database upgrade: %s", change)
    return changes

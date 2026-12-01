"""The front door of the app. Start it from the project folder with:

    uvicorn app.main:app --reload
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, settings
from app.db import SessionLocal, init_db
from app.routes import elders, health, pages, reminders, voice
from app.services import demo_data, dialler

logger = logging.getLogger(__name__)


async def dialler_loop() -> None:
    """The automatic dialler: every few seconds, create today's reminders and record calls nobody answered.

    The database work runs in a helper thread so the web server stays responsive. One failed round is
    logged and the loop carries on; it never stops the app."""
    while True:
        await asyncio.sleep(settings.dialler_tick_seconds)
        try:
            outcome = await asyncio.to_thread(dialler.run_once, SessionLocal)
            if outcome.expired:
                logger.info("Dialler: no answer recorded for %s", outcome.expired)
        except Exception:
            logger.exception("Dialler round failed; trying again next time")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once when the server starts: make sure the database tables exist.

    With SEED_DEMO_DATA=1 (set in docker-compose.yml) a fictional demo elder is added when the app has
    no elder yet, so the voice phone works right after `docker compose up`. No secret key is needed."""
    init_db()
    if os.getenv("SEED_DEMO_DATA", "").strip().lower() in ("1", "true", "yes"):
        try:
            with SessionLocal() as db:
                demo_data.seed_demo_data(db)
                demo_data.ensure_today(db)
        except Exception:  # a demo-data problem must never stop the app from starting
            logger.exception("Could not add the demo data")
    task = asyncio.create_task(dialler_loop()) if settings.dialler_enabled else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

# Files in app/static (CSS now, the phone simulator's JavaScript later) are served under /static
app.mount("/static", StaticFiles(directory=BASE_DIR / "app" / "static"), name="static")

app.include_router(health.router)
app.include_router(pages.router)
app.include_router(elders.router)
app.include_router(reminders.router)
app.include_router(voice.router)

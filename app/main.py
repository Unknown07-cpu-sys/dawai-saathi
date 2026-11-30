"""The front door of the app. Start it from the project folder with:

    uvicorn app.main:app --reload
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, settings
from app.db import SessionLocal, init_db
from app.routes import elders, health, pages, reminders, voice
from app.services import demo_data

logger = logging.getLogger(__name__)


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
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

# Files in app/static (CSS now, the phone simulator's JavaScript later) are served under /static
app.mount("/static", StaticFiles(directory=BASE_DIR / "app" / "static"), name="static")

app.include_router(health.router)
app.include_router(pages.router)
app.include_router(elders.router)
app.include_router(reminders.router)
app.include_router(voice.router)

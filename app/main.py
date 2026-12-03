"""The front door of the app. Start it from the project folder with:

    uvicorn app.main:app --reload
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app import security
from app.config import BASE_DIR, settings
from app.db import SessionLocal, init_db
from app.routes import auth, elders, health, pages, reminders, voice
from app.services import demo_data, dialler, ownership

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
    """Runs once when the server starts: make sure the database tables exist (and upgrade an older database).

    With SEED_DEMO_DATA=1 (set in docker-compose.yml) a fictional demo elder is added when the app has no
    elder and no caregiver yet. It has no owner: the first caregiver who registers takes it over (R1).
    No secret key is needed for the demo; the login-cookie secret is explained in app/security.py."""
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


# The interactive API pages (/docs, /redoc, /openapi.json) are switched off: they would be public pages
# that list every address of the app, and nobody needs them.
app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
    # Checked on EVERY request: a POST/PUT/PATCH/DELETE without a valid CSRF token is refused (app/security.py).
    dependencies=[Depends(security.verify_csrf)],
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# The login cookie. resolve_session_secret() refuses to start the app in production without a strong SESSION_SECRET.
app.add_middleware(
    SessionMiddleware,
    **security.session_middleware_options(
        settings, security.resolve_session_secret(settings.app_env, settings.session_secret)
    ),
)

app.add_exception_handler(security.NotAuthenticated, security.handle_not_authenticated)
app.add_exception_handler(security.CsrfFailed, security.handle_csrf_failed)
app.add_exception_handler(ownership.NotOwned, security.handle_not_owned)


@app.middleware("http")
async def safe_headers(request: Request, call_next):
    """Headers that make browsers safer: no caching of signed-in pages, no framing, no content-type guessing."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if not request.url.path.startswith("/static"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


# Files in app/static (CSS and the phone simulator's JavaScript) are served under /static
app.mount("/static", StaticFiles(directory=BASE_DIR / "app" / "static"), name="static")

# PUBLIC: the health check and the sign-in pages. Everything else is protected by default:
# the router-level dependency below refuses anybody who is not a signed-in caregiver.
app.include_router(health.router)
app.include_router(auth.router)

_signed_in = [Depends(security.require_caregiver)]
app.include_router(pages.router, dependencies=_signed_in)
app.include_router(elders.router, dependencies=_signed_in)
app.include_router(reminders.router, dependencies=_signed_in)
app.include_router(voice.router, dependencies=_signed_in)

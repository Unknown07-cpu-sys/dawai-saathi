"""Sign in, create an account, sign out (R1).

    GET  /login      the sign-in form
    POST /login      check email + password, then start a session
    GET  /register   the "create a caregiver account" form
    POST /register   create the account (the very first account also takes over the elders made before accounts existed)
    POST /logout     end the session (and every other session of the same caregiver)

These are the ONLY public pages besides /health. Everything else needs a signed-in caregiver (app/main.py).
Messages after a redirect are chosen from the fixed lists below by a short code in the address, so nothing a person
typed can appear in an address.
"""

import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import security
from app.db import get_db
from app.services import auth
from app.templating import templates

router = APIRouter()
logger = logging.getLogger(__name__)

LOGIN_NOTICES = {"signed_out": "You have been signed out."}
GENERIC_LOGIN_ERROR = "The email or the password is not correct."
THROTTLED_ERROR = "Too many wrong attempts. Please wait about 15 minutes and try again."


def _text_fields(form) -> dict:
    """The plain-text fields of a submitted form (uploaded files are ignored)."""
    return {key: value for key, value in form.items() if isinstance(value, str)}


def _address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _login_page(request: Request, *, values=None, next_url="/", banner_error=None, notice=None, status_code=200):
    return templates.TemplateResponse(
        request,
        "login.html",
        {"values": values or {}, "next": next_url, "banner_error": banner_error, "notice": notice},
        status_code=status_code,
    )


def _register_page(request: Request, *, values=None, errors=None, banner_error=None, status_code=200):
    return templates.TemplateResponse(
        request,
        "register.html",
        {
            "values": values or {},
            "errors": errors or {},
            "banner_error": banner_error,
            "min_password": auth.MIN_PASSWORD_LENGTH,
        },
        status_code=status_code,
    )


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, next: str = "/", notice: str | None = None, db: Session = Depends(get_db)):
    destination = security.safe_next(next)
    if security.caregiver_from_session(request, db) is not None:
        return RedirectResponse(destination, status_code=303)  # already signed in
    return _login_page(request, next_url=destination, notice=LOGIN_NOTICES.get(notice or ""))


@router.post("/login", response_class=HTMLResponse)
async def login(request: Request, db: Session = Depends(get_db)):
    form = _text_fields(await request.form())
    email = auth.normalise_email(form.get("email"))
    destination = security.safe_next(form.get("next"))
    shown = {"email": email}
    address = _address(request)

    if auth.login_throttle.blocked(address, email):
        return _login_page(request, values=shown, next_url=destination, banner_error=THROTTLED_ERROR, status_code=429)

    caregiver = auth.authenticate(db, email, form.get("password"))
    if caregiver is None:
        auth.login_throttle.record_failure(address, email)
        logger.info("Failed sign-in attempt")  # no email, no password in the log
        return _login_page(request, values=shown, next_url=destination, banner_error=GENERIC_LOGIN_ERROR, status_code=401)

    auth.login_throttle.clear(address, email)
    security.start_session(request, caregiver)  # a brand-new session and CSRF token: the old ones are thrown away
    return RedirectResponse(destination, status_code=303)


@router.get("/register", response_class=HTMLResponse)
def register_form(request: Request, db: Session = Depends(get_db)):
    if security.caregiver_from_session(request, db) is not None:
        return RedirectResponse("/", status_code=303)
    return _register_page(request)


@router.post("/register", response_class=HTMLResponse)
async def register(request: Request, db: Session = Depends(get_db)):
    form = _text_fields(await request.form())
    clean, errors = auth.check_registration(
        form.get("email"), form.get("name"), form.get("password"), form.get("password_again")
    )
    shown = {"email": clean["email"], "name": clean["name"]}  # never send a password back
    if errors:
        return _register_page(
            request, values=shown, errors=errors, banner_error="Please fix the messages below. No account was created.",
            status_code=422,
        )
    try:
        registered = auth.register_caregiver(db, clean["email"], clean["name"], clean["password"])
    except auth.EmailTaken:
        return _register_page(
            request,
            values=shown,
            errors={"email": "That email cannot be used. If it is yours, please sign in instead."},
            banner_error="No account was created.",
            status_code=409,
        )
    except SQLAlchemyError:
        logger.exception("Creating an account failed")
        return _register_page(
            request, values=shown, banner_error="The database could not finish the job. Please try again.", status_code=503
        )

    security.start_session(request, registered.caregiver)
    return RedirectResponse("/?notice=claimed" if registered.claimed_elders else "/?notice=welcome", status_code=303)


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    caregiver = security.caregiver_from_session(request, db)
    if caregiver is not None:
        auth.end_all_sessions(db, caregiver)  # every cookie made so far for this caregiver stops working
    security.end_session(request)
    return RedirectResponse("/login?notice=signed_out", status_code=303)

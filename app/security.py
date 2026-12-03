"""Sign-in plumbing for the web app (R1): the login cookie, CSRF protection and "who is this caregiver?".

Four ideas, in plain words:

1. LOGIN COOKIE. After a correct password the server sets a cookie called `dawai_session`. The cookie is SIGNED
   with SESSION_SECRET (Starlette's SessionMiddleware + itsdangerous), so the browser can read it but cannot
   change it. It holds only: the caregiver's id, a counter (`epoch`), the login time and a CSRF token.
   It never holds a password, a hash or the secret. Signing out adds 1 to the caregiver's `session_epoch`
   in the database, so every older cookie of that caregiver stops working at once.

2. DEFAULT DENY. Every page and every /api/ address needs a signed-in caregiver, unless it is on the short
   public list in app/main.py (health check, login, register). The check is a "dependency" attached to
   whole groups of routes, so a new route cannot be forgotten by accident. A test walks through every
   route of the app to prove it.

3. CSRF. CSRF means: another website tricks your browser into sending a request to this app while you are
   signed in. Defence: every form (and every fetch() call) must carry a secret token that only a page of this app
   knows, and the Origin header must match this site. Requests that only read (GET) never change anything.

4. THE SECRET. SESSION_SECRET comes from the environment. It is never in the code, never printed, never logged.
   With APP_ENV=production the app refuses to start without a strong one. In development a random one is made
   each time the app starts (so logins end when the app restarts) and a warning says so.
"""

import hmac
import logging
import secrets
import time
from urllib.parse import urlencode, urlparse

from fastapi import Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Caregiver

logger = logging.getLogger(__name__)

SESSION_COOKIE = "dawai_session"
MIN_SECRET_LENGTH = 32
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
FORM_TYPES = ("application/x-www-form-urlencoded", "multipart/form-data")


class SecurityConfigError(RuntimeError):
    """The sign-in settings are not safe enough to start the app."""


class NotAuthenticated(Exception):
    """Raised by require_caregiver when nobody (valid) is signed in."""


class CsrfFailed(Exception):
    """Raised when a state-changing request has no valid CSRF token or comes from another site."""


# ---------------------------------------------------------------------------
# The signing secret
# ---------------------------------------------------------------------------
def resolve_session_secret(app_env: str, configured: str) -> str:
    """The secret that signs login cookies.

    production  : SESSION_SECRET must be set and at least 32 characters, or the app refuses to start.
    development : SESSION_SECRET if set; otherwise a random secret made now (never saved anywhere).
    The value is never logged."""
    configured = (configured or "").strip()
    if app_env == "production":
        if len(configured) < MIN_SECRET_LENGTH:
            raise SecurityConfigError(
                "APP_ENV=production needs SESSION_SECRET with at least 32 characters. "
                'Make one with:  python -c "import secrets; print(secrets.token_urlsafe(48))"  '
                "and put it in your environment (never in the code or on GitHub)."
            )
        return configured
    if configured:
        if len(configured) < MIN_SECRET_LENGTH:
            logger.warning("SESSION_SECRET is shorter than %s characters; use a longer one.", MIN_SECRET_LENGTH)
        return configured
    logger.warning(
        "SESSION_SECRET is not set: using a random secret for this run only. "
        "Everyone will have to sign in again after a restart. Set SESSION_SECRET in .env to keep logins."
    )
    return secrets.token_urlsafe(48)


# ---------------------------------------------------------------------------
# The login cookie
# ---------------------------------------------------------------------------
def session_middleware_options(app_settings, secret_key: str) -> dict:
    """How the login cookie is made. HttpOnly is always on (Starlette's default): JavaScript cannot read it.
    SameSite=Lax: other websites cannot make the browser send it with a form post. Secure: https only, when
    SESSION_COOKIE_SECURE is on (the default in production). max_age: the browser forgets it after SESSION_HOURS."""
    return {
        "secret_key": secret_key,
        "session_cookie": SESSION_COOKIE,
        "max_age": app_settings.session_hours * 3600,
        "same_site": "lax",
        "https_only": app_settings.session_cookie_secure,
    }


def start_session(request: Request, caregiver: Caregiver) -> None:
    """Sign this browser in as `caregiver`. The old cookie content (and its CSRF token) is thrown away."""
    request.session.clear()
    request.session["cid"] = caregiver.id
    request.session["epoch"] = caregiver.session_epoch or 0
    request.session["iat"] = int(time.time())
    request.session["csrf"] = secrets.token_urlsafe(32)


def end_session(request: Request) -> None:
    request.session.clear()


def caregiver_from_session(request: Request, db: Session) -> Caregiver | None:
    session = request.session
    cid, epoch, issued = session.get("cid"), session.get("epoch"), session.get("iat")
    if not (isinstance(cid, int) and isinstance(epoch, int) and isinstance(issued, int)) or isinstance(cid, bool):
        return None
    if time.time() - issued > settings.session_hours * 3600 or issued > time.time() + 300:
        session.clear()  # too old (or from the future): sign in again
        return None
    caregiver = db.get(Caregiver, cid)
    if caregiver is None or (caregiver.session_epoch or 0) != epoch:
        session.clear()  # the account is gone, or the caregiver signed out since this cookie was made
        return None
    return caregiver


def require_caregiver(request: Request, db: Session = Depends(get_db)) -> Caregiver:
    """The signed-in caregiver, or NotAuthenticated. Attached to every protected router (default deny)."""
    caregiver = caregiver_from_session(request, db)
    if caregiver is None:
        raise NotAuthenticated()
    request.state.caregiver_name = caregiver.name  # shown in the page header
    return caregiver


# ---------------------------------------------------------------------------
# CSRF
# ---------------------------------------------------------------------------
def csrf_token(request: Request) -> str:
    """The CSRF token of this browser's session. One is made on the first visit (the login page needs it too)."""
    token = request.session.get("csrf")
    if not isinstance(token, str) or not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


def _same_site_origin(request: Request) -> bool:
    """If the browser says where the request came from (Origin), it must be this very site."""
    origin = request.headers.get("origin")
    if origin is None:
        return True  # older browsers/tools may omit it; the token below is still required
    if origin == "null":
        return False
    return urlparse(origin).netloc.lower() == request.headers.get("host", "").lower()


def _same_token(expected: str, supplied: str) -> bool:
    return hmac.compare_digest(expected.encode("utf-8"), supplied.encode("utf-8"))


async def verify_csrf(request: Request) -> None:
    """Attached to the whole app. Only requests that can change something (POST, PUT, PATCH, DELETE) are checked.

    The token comes from the header X-CSRF-Token (our fetch() calls) or the form field csrf_token (our forms)."""
    if request.method in SAFE_METHODS:
        return
    if not _same_site_origin(request):
        raise CsrfFailed()
    expected = request.session.get("csrf")
    supplied = request.headers.get("x-csrf-token")
    if not supplied and request.headers.get("content-type", "").lower().startswith(FORM_TYPES):
        value = (await request.form()).get("csrf_token")
        supplied = value if isinstance(value, str) else None
    if not isinstance(expected, str) or not expected or not supplied or not _same_token(expected, supplied):
        raise CsrfFailed()


# ---------------------------------------------------------------------------
# Where to send people, and what to show when something is refused
# ---------------------------------------------------------------------------
def safe_next(target) -> str:
    """The page to return to after sign-in: only a path on this site, never another website."""
    if not isinstance(target, str) or not target.startswith("/") or target.startswith("//"):
        return "/"
    if "\\" in target or any(ord(c) < 32 for c in target):
        return "/"
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or parsed.path in ("/login", "/register", "/logout"):
        return "/"
    return target


def is_api(request: Request) -> bool:
    return request.url.path.startswith("/api/")


async def handle_not_authenticated(request: Request, exc: NotAuthenticated):
    if is_api(request):
        return JSONResponse({"detail": {"code": "not_signed_in", "message": "Please sign in."}}, status_code=401)
    destination = "/login"
    if request.method == "GET":
        path = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        destination += "?" + urlencode({"next": path})
    return RedirectResponse(destination, status_code=303)


async def handle_csrf_failed(request: Request, exc: CsrfFailed):
    message = "The security check failed. Please reload the page and try again."
    if is_api(request):
        return JSONResponse({"detail": {"code": "csrf_failed", "message": message}}, status_code=403)
    from app.templating import templates  # imported here: templating needs this module's csrf_token

    return templates.TemplateResponse(
        request, "error.html", {"title": "Request refused", "message": message}, status_code=403
    )


async def handle_not_owned(request: Request, exc):
    """A service refused because the record is not the caregiver's: answer exactly like "does not exist"."""
    if is_api(request):
        return JSONResponse({"detail": {"code": "not_found", "message": "Not found."}}, status_code=404)
    from app.templating import templates

    return templates.TemplateResponse(request, "error.html", {"title": "Not found", "message": "Not found."}, status_code=404)


def template_context(request: Request) -> dict:
    """Extra values every template can use: the CSRF token and the signed-in caregiver's name."""
    return {
        "csrf_token": csrf_token(request),
        "caregiver_name": getattr(request.state, "caregiver_name", None),
    }

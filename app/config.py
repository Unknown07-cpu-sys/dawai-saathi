"""Settings for Dawai Saathi, read from environment variables and the .env file.

Why a file just for settings? So no other file needs to know where a setting or a
secret comes from. Every other module simply does:

    from app.config import settings
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# The project folder: the one that contains app/, tests/ and data/
BASE_DIR = Path(__file__).resolve().parent.parent

# Read the .env file if it exists. A real environment variable wins over .env.
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    app_name: str
    database_url: str
    max_call_attempts: int
    sarvam_api_key: str
    # The automatic dialler (app/services/dialler.py). Off unless DIALLER_ENABLED=1.
    dialler_enabled: bool
    dialler_tick_seconds: int  # how often the background loop looks for calls to ring or expire
    ring_seconds: int  # how long a call rings before it counts as "no answer"
    retry_delay_seconds: int  # waiting time between the first call and the retry
    late_grace_seconds: int  # a call this much later than planned is skipped (the system was off), not faked
    # Sign-in (R1, app/security.py). The secret is read from the environment and is never written to a file,
    # a log or a page. An empty value is allowed only when app_env is not "production" (see resolve_session_secret).
    app_env: str  # "development" (default) or "production"
    session_secret: str  # SESSION_SECRET: signs the login cookie
    session_hours: int  # a login is valid for this many hours, then the caregiver must sign in again
    session_cookie_secure: bool  # True: the browser sends the login cookie over https only (needed in production)


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    """A whole number from an environment variable; a missing, empty or silly value gives the default."""
    try:
        value = int(os.getenv(name, "").strip())
    except ValueError:
        return default
    return value if value >= minimum else default


def _bool_env(name: str, default: bool) -> bool:
    """1/true/yes = True, 0/false/no = False; anything else (or empty) gives the default."""
    value = os.getenv(name, "").strip().lower()
    if value in ("1", "true", "yes"):
        return True
    if value in ("0", "false", "no"):
        return False
    return default


def load_settings() -> Settings:
    default_db_file = BASE_DIR / "data" / "dawai.db"
    return Settings(
        app_name="Dawai Saathi",
        # "or" (not a default argument) so an empty DATABASE_URL= line also falls back.
        # as_posix() writes forward slashes, which SQLAlchemy accepts on Windows too.
        database_url=os.getenv("DATABASE_URL") or f"sqlite:///{default_db_file.as_posix()}",
        # An initial attempt plus one retry: two attempts in total (project requirement).
        max_call_attempts=2,
        # Empty until Milestone 5. This value must never be printed or logged.
        sarvam_api_key=os.getenv("SARVAM_API_KEY", ""),
        dialler_enabled=os.getenv("DIALLER_ENABLED", "").strip().lower() in ("1", "true", "yes"),
        dialler_tick_seconds=_int_env("DIALLER_TICK_SECONDS", 10),
        ring_seconds=_int_env("RING_SECONDS", 60),
        retry_delay_seconds=_int_env("RETRY_DELAY_SECONDS", 300),
        late_grace_seconds=_int_env("LATE_GRACE_SECONDS", 1800),
        app_env="production" if os.getenv("APP_ENV", "").strip().lower() == "production" else "development",
        session_secret=os.getenv("SESSION_SECRET", ""),
        session_hours=_int_env("SESSION_HOURS", 8),
        # In production the cookie is https-only unless that is explicitly switched off; in development it is
        # off by default, because http://localhost has no https. SESSION_COOKIE_SECURE=1/0 overrides either way.
        session_cookie_secure=_bool_env("SESSION_COOKIE_SECURE", default=os.getenv("APP_ENV", "").strip().lower() == "production"),
    )


settings = load_settings()

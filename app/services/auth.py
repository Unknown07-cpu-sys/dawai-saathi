"""Caregiver accounts: password hashing, registration, sign-in and the login throttle (R1).

What is stored: only a salted scrypt HASH of the password. The password itself is never saved, never logged
and never put in a cookie. scrypt is in Python's standard library (hashlib), so no extra package and no cost.

Stored format of a hash:   scrypt$<n>$<r>$<p>$<salt, base64>$<hash, base64>
The cost numbers are stored inside every hash, so they can be raised later without locking anyone out.

Rules for the simple words:
    register_caregiver   make the account, and (for the very first account only) claim the old elders
    authenticate         check email + password; the answer never says WHICH of the two was wrong
    LoginThrottle        too many wrong passwords from one place in a short time are refused for a while
"""

import base64
import binascii
import hashlib
import hmac
import re
import secrets
import threading
import time
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Caregiver

# ---------------------------------------------------------------------------
# Password hashing (scrypt)
# ---------------------------------------------------------------------------
SCRYPT_N = 2**14  # CPU/memory cost (16 MiB of memory); a login takes a few dozen milliseconds
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_KEY_BYTES = 32
SALT_BYTES = 16
_SCRYPT_MAX_MEMORY = 64 * 1024 * 1024

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128  # a limit, so nobody can send a huge "password" to slow the server down
_OBVIOUS_PASSWORDS = frozenset(
    {
        "password", "password1", "password12", "password123", "1234567890", "12345678910",
        "qwertyuiop", "qwerty12345", "iloveyou123", "welcome123", "dawaisaathi", "admin12345",
    }
)  # fmt: skip

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_EMAIL_LENGTH = 254
MAX_NAME_LENGTH = 100


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int, length: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=length, maxmem=_SCRYPT_MAX_MEMORY)


def hash_password(password: str) -> str:
    """Turn a password into the text that is stored. A new random salt makes two equal passwords look different."""
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P, SCRYPT_KEY_BYTES)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    """True only if `password` matches the stored hash. A broken or unknown stored value is simply False."""
    try:
        scheme, n, r, p, salt_text, digest_text = stored.split("$")
        if scheme != "scrypt":
            return False
        n, r, p = int(n), int(r), int(p)
        salt = base64.b64decode(salt_text, validate=True)
        expected = base64.b64decode(digest_text, validate=True)
        # Refuse absurd cost numbers from a damaged row instead of letting them use all the memory.
        if not (2**10 <= n <= 2**20) or n & (n - 1) or not (1 <= r <= 16) or not (1 <= p <= 4) or not expected:
            return False
        actual = _scrypt(password, salt, n, r, p, len(expected))
    except (ValueError, binascii.Error, MemoryError):
        return False
    return hmac.compare_digest(actual, expected)


# A hash of a random password that nobody knows. Used so an unknown email takes as long to answer as a known one.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


# ---------------------------------------------------------------------------
# Checking what a person typed
# ---------------------------------------------------------------------------
def normalise_email(email) -> str:
    return email.strip().lower() if isinstance(email, str) else ""


def check_registration(email, name, password, password_again) -> tuple[dict, dict]:
    """Returns (clean values, errors). Errors are plain sentences for the form; nothing here touches the database."""
    errors: dict[str, str] = {}
    clean_email = normalise_email(email)
    if not clean_email or len(clean_email) > MAX_EMAIL_LENGTH or not _EMAIL_PATTERN.match(clean_email):
        errors["email"] = "Please enter a valid email address."

    clean_name = " ".join(name.split()) if isinstance(name, str) else ""
    if not clean_name:
        errors["name"] = "Please enter your name."
    elif len(clean_name) > MAX_NAME_LENGTH:
        errors["name"] = f"Please use at most {MAX_NAME_LENGTH} characters."

    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        errors["password"] = f"Please use a password of at least {MIN_PASSWORD_LENGTH} characters."
    elif len(password) > MAX_PASSWORD_LENGTH:
        errors["password"] = f"Please use at most {MAX_PASSWORD_LENGTH} characters."
    elif password.strip().lower() in _OBVIOUS_PASSWORDS or password.strip().lower() == clean_email:
        errors["password"] = "That password is too easy to guess. Please choose another."
    elif password != password_again:
        errors["password_again"] = "The two passwords are not the same."

    return {"email": clean_email, "name": clean_name, "password": password}, errors


# ---------------------------------------------------------------------------
# Registration and sign-in
# ---------------------------------------------------------------------------
@dataclass
class Registered:
    caregiver: Caregiver
    claimed_elders: int  # old (pre-account) elders that this account now owns


class EmailTaken(Exception):
    """That email already has an account."""


def register_caregiver(db: Session, email: str, name: str, password: str) -> Registered:
    """Create the account. Only the very first account ever created takes over the elders that existed before
    accounts did (they have no owner). The claim and the new account are saved together, or not at all."""
    caregiver = Caregiver(
        email=normalise_email(email),
        name=name,
        password_hash=hash_password(password),
        session_epoch=0,
    )
    try:
        db.add(caregiver)
        db.flush()  # gives the account its id; a duplicate email is refused here by the database
        claimed = db.execute(
            text(
                "UPDATE elders SET caregiver_id = :cid "
                "WHERE caregiver_id IS NULL AND :cid = (SELECT MIN(id) FROM caregivers)"
            ),
            {"cid": caregiver.id},
        ).rowcount
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise EmailTaken from error
    except Exception:
        db.rollback()
        raise
    return Registered(caregiver, claimed or 0)


def authenticate(db: Session, email, password) -> Caregiver | None:
    """The caregiver whose email and password match, or None. Takes about the same time either way."""
    clean = normalise_email(email)
    caregiver = db.scalar(select(Caregiver).where(Caregiver.email == clean)) if clean else None
    stored = caregiver.password_hash if caregiver else _DUMMY_HASH
    given = password if isinstance(password, str) and len(password) <= MAX_PASSWORD_LENGTH else ""
    matches = verify_password(given, stored)
    return caregiver if (caregiver is not None and matches) else None


def end_all_sessions(db: Session, caregiver: Caregiver) -> None:
    """Make every login cookie of this caregiver stop working (the cookie carries the epoch number)."""
    caregiver.session_epoch = (caregiver.session_epoch or 0) + 1
    db.commit()


# ---------------------------------------------------------------------------
# Login throttle
# ---------------------------------------------------------------------------
class LoginThrottle:
    """Remembers wrong passwords in memory. After `limit` failures inside `window` seconds, further tries are
    refused until the oldest failure is older than the window.

    Honest limits: it is per process (a restart forgets it) and it keys on (address, email), so one person
    cannot lock another person's account from a different address. It slows guessing; it is not a firewall."""

    MAX_REMEMBERED = 10_000

    def __init__(self, limit: int = 5, window_seconds: int = 15 * 60, per_address_limit: int = 20):
        self.limit = limit
        self.window = window_seconds
        self.per_address_limit = per_address_limit
        self._failures: dict[tuple[str, str], list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: tuple[str, str], now: float) -> list[float]:
        kept = [t for t in self._failures.get(key, []) if now - t < self.window]
        if kept:
            self._failures[key] = kept
        else:
            self._failures.pop(key, None)
        return kept

    def blocked(self, address: str, email: str, now: float | None = None) -> bool:
        moment = time.monotonic() if now is None else now
        with self._lock:
            if len(self._recent((address, email), moment)) >= self.limit:
                return True
            total = sum(len(self._recent(key, moment)) for key in list(self._failures) if key[0] == address)
            return total >= self.per_address_limit

    def record_failure(self, address: str, email: str, now: float | None = None) -> None:
        moment = time.monotonic() if now is None else now
        with self._lock:
            if len(self._failures) > self.MAX_REMEMBERED:  # a flood of made-up emails must not fill the memory
                for key in list(self._failures):
                    self._recent(key, moment)
                if len(self._failures) > self.MAX_REMEMBERED:
                    self._failures.clear()
            self._recent((address, email), moment)
            self._failures.setdefault((address, email), []).append(moment)

    def clear(self, address: str, email: str) -> None:
        with self._lock:
            self._failures.pop((address, email), None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


login_throttle = LoginThrottle()

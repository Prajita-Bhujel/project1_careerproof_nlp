"""Simple email + password authentication with signed, HttpOnly cookies.

* Passwords are hashed with PBKDF2-HMAC-SHA256 (standard library, random salt).
* The session cookie holds ``user id + expiry`` signed with HMAC-SHA256 using
  ``CAREERPROOF_AUTH_SECRET``. It is HttpOnly (not readable by page scripts),
  SameSite=Lax (not sent on cross-site POSTs) and Secure in deployments.
* Guests get a separate signed cookie holding a random guest id, which the
  server uses to enforce the one-CV guest limit.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from typing import Optional

from .config import Settings

log = logging.getLogger("careerproof.auth")

SESSION_COOKIE = "cp_session"
GUEST_COOKIE = "cp_guest"
GUEST_COOKIE_DAYS = 365
PBKDF2_ITERATIONS = 240_000
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
MIN_PASSWORD = 8
MAX_PASSWORD = 128

_dev_secret: Optional[bytes] = None


class AuthConfigError(Exception):
    pass


def secret_key(settings: Settings) -> bytes:
    global _dev_secret
    if settings.auth_secret:
        return settings.auth_secret.encode("utf-8")
    if settings.require_db:
        raise AuthConfigError("CAREERPROOF_AUTH_SECRET is not set in the server environment.")
    if _dev_secret is None:
        log.warning("CAREERPROOF_AUTH_SECRET is not set: using a random development secret (sessions end when the server restarts).")
        _dev_secret = secrets.token_bytes(32)
    return _dev_secret


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), _unb64(salt), int(iterations))
        return hmac.compare_digest(candidate, _unb64(digest))
    except (ValueError, TypeError):
        return False


# A hash used to spend the same time on unknown emails as on wrong passwords
# (created on first use, so it does not slow down cold starts).
_dummy_hash: Optional[str] = None


def burn_time(password: str) -> None:
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password(secrets.token_hex(8))
    verify_password(password, _dummy_hash)


def normalise_email(email: str) -> str:
    return (email or "").strip().lower()


def validate_registration(name: str, email: str, password: str) -> Optional[str]:
    if not (name or "").strip():
        return "Enter your name."
    if len(name.strip()) > 80:
        return "Your name can be at most 80 characters."
    if not EMAIL_RE.match(email) or len(email) > 254:
        return "Enter a valid email address."
    if len(password) < MIN_PASSWORD:
        return f"Use a password of at least {MIN_PASSWORD} characters."
    if len(password) > MAX_PASSWORD:
        return f"Use a password of at most {MAX_PASSWORD} characters."
    return None


# ---------------------------------------------------------------------------
# Signed tokens
# ---------------------------------------------------------------------------


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(payload: dict, settings: Settings) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    mac = hmac.new(secret_key(settings), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64(mac)}"


def unsign(token: Optional[str], settings: Settings) -> Optional[dict]:
    if not token or "." not in token or len(token) > 1024:
        return None
    body, mac = token.rsplit(".", 1)
    try:
        expected = hmac.new(secret_key(settings), body.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(mac)):
            return None
        payload = json.loads(_unb64(body))
    except (ValueError, TypeError, UnicodeError):
        return None
    if not isinstance(payload, dict) or payload.get("exp", 0) < time.time():
        return None
    return payload


def session_token(user_id: str, settings: Settings) -> str:
    return sign({"uid": user_id, "exp": int(time.time()) + settings.session_days * 86400}, settings)


def guest_token(guest_id: str, settings: Settings) -> str:
    return sign({"gid": guest_id, "exp": int(time.time()) + GUEST_COOKIE_DAYS * 86400}, settings)


def new_guest_id() -> str:
    return secrets.token_urlsafe(18)


def ip_fingerprint(ip: Optional[str], settings: Settings) -> Optional[str]:
    """A keyed hash of the client IP: lets the guest limit compare IPs without storing them."""
    if not ip:
        return None
    return hmac.new(secret_key(settings), f"ip:{ip}".encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def cookie_args(settings: Settings, days: int) -> dict:
    return {"max_age": days * 86400, "httponly": True, "samesite": "lax", "secure": settings.cookie_secure, "path": "/"}

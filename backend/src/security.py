"""Password hashing and the two kinds of token the backend issues.

Access token:  short-lived signed JWT, sent by the browser as "Authorization: Bearer".
Refresh token: long-lived random string kept in an httpOnly cookie. Only its SHA-256
               hash is stored (sessions table), so a leaked database cannot be replayed.
"""

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from .config import settings

ALGORITHM = "HS256"
# scrypt cost parameters: about 16 MB of memory and a few tens of milliseconds per hash
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 1


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(moment: datetime) -> datetime:
    """SQLite returns naive datetimes; they were written in UTC, so label them as such."""
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32)


def hash_password(password: str) -> str:
    """Return "scrypt$n$r$p$salt$hash", so the cost can be raised later without breaking logins."""
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    encoded = (base64.b64encode(part).decode() for part in (salt, digest))
    return "$".join(["scrypt", str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P), *encoded])


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest)
        actual = _scrypt(password, base64.b64decode(salt), int(n), int(r), int(p))
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


def create_access_token(user_id: int, session_id: int) -> str:
    issued = now()
    payload = {
        "sub": str(user_id),
        "sid": session_id,
        "iat": issued,
        "exp": issued + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> tuple[int, int] | None:
    """Return (user_id, session_id), or None if the token is invalid or expired."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM],
                             options={"require": ["sub", "sid", "exp"]})
        return int(payload["sub"]), int(payload["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

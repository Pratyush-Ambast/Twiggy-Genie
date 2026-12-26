"""Security utilities: password hashing, JWT tokens, CSPRNG confirmations, rate limiting, secret redaction."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from .config import get_settings
from .errors import AuthError

_PBKDF2_ITERATIONS = 120_000
_SECRET_REDACT_PATTERNS = [
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]+", re.IGNORECASE),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"),
    re.compile(r"(service_role_key|api_key|password|secret)[\"']?\s*[:=]\s*[\"']?[^\s\"',}]+", re.IGNORECASE),
]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iters_str, salt_hex, dk_hex = stored_hash.split("$")
        if algo != "pbkdf2_sha256":
            return False
        iters = int(iters_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user_id: str, email: str, is_eval: bool = False, expires_minutes: int | None = None) -> str:
    settings = get_settings()
    ttl = expires_minutes or settings.TOKEN_EXPIRE_MINUTES
    now = utcnow()
    payload = {
        "sub": str(user_id),
        "email": email,
        "is_eval": is_eval,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
        "jti": secrets.token_hex(16),
    }
    return jwt.encode(payload, settings.effective_secret_key, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    if not token:
        raise AuthError("Missing bearer token")
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.effective_secret_key, algorithms=["HS256"])
        if not payload.get("sub"):
            raise AuthError("Invalid token subject")
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Token has expired", code="TOKEN_EXPIRED") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError("Invalid authentication token", code="TOKEN_INVALID") from exc


def generate_confirmation_id() -> str:
    return f"cnf_{secrets.token_hex(24)}"


def generate_invite_token() -> str:
    return f"grp_{secrets.token_urlsafe(24)}"


def generate_order_number() -> str:
    return f"TWG-{secrets.token_hex(4).upper()}"


def hash_snapshot(payload_str: str) -> str:
    return hashlib.sha256(payload_str.encode("utf-8")).hexdigest()


def redact_secrets(text: str) -> str:
    if not text:
        return text
    redacted = text
    for pattern in _SECRET_REDACT_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int = 120, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits.get(key, [])
            bucket = [ts for ts in bucket if ts >= cutoff]
            if len(bucket) >= self.max_requests:
                self._hits[key] = bucket
                return False
            bucket.append(now)
            self._hits[key] = bucket
            return True

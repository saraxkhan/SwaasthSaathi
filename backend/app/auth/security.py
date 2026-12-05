"""Security primitives: Argon2id passwords, JWT access/refresh, OTP provider, Fernet at-rest encryption."""
import hashlib
import logging
import os
import secrets
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings

logger = logging.getLogger("swasthsaathi.auth")

_PH = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=1)
limiter = Limiter(key_func=get_remote_address, default_limits=[])


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_password(password: str) -> str:
    return _PH.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return _PH.verify(password_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(user_id: int) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_access_token(token: str) -> int | None:
    settings = get_settings()
    try:
        data = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        if data.get("type") != "access":
            return None
        return int(data["sub"])
    except Exception:
        return None


def generate_opaque_token(n_bytes: int = 32) -> str:
    return secrets.token_urlsafe(n_bytes)


def _get_fernet() -> Fernet | None:
    key = get_settings().field_encryption_key or os.environ.get("FIELD_ENCRYPTION_KEY", "")
    if not key:
        return None
    return Fernet(key.encode("utf-8") if isinstance(key, str) else key)


def encrypt_sensitive(value: str | None) -> str | None:
    if value is None or value == "":
        return value
    f = _get_fernet()
    if f is None:
        return value
    return "enc:" + f.encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_sensitive(value: str | None) -> str | None:
    if value is None or not value.startswith("enc:"):
        return value
    f = _get_fernet()
    if f is None:
        return value
    try:
        return f.decrypt(value[4:].encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


class OtpProvider(ABC):
    @abstractmethod
    def send_otp(self, identifier: str, code: str) -> None:
        """Deliver a one-time passcode via SMS/email/console."""


class ConsoleOtpProvider(OtpProvider):
    """Development OTP provider printing notice without exposing medical data."""

    def send_otp(self, identifier: str, code: str) -> None:
        # Only logs in non-production environments for developer convenience
        if get_settings().env != "production":
            logger.warning("DEV OTP generated for %s: %s", identifier[:3] + "***", code)


def get_otp_provider() -> OtpProvider:
    return ConsoleOtpProvider()

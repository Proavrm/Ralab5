"""PIN personnel de signature. Le secret n'est jamais stocké en clair."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

PIN_MIN_LENGTH = 4
PIN_MAX_LENGTH = 8
PIN_MAX_FAILURES = 5
PIN_LOCK_MINUTES = 15


def normalize_pin(value: object) -> str:
    return "" if value is None else str(value).strip()


def pin_is_acceptable(value: object) -> bool:
    pin = normalize_pin(value)
    return pin.isdigit() and PIN_MIN_LENGTH <= len(pin) <= PIN_MAX_LENGTH


def hash_pin(pin: str, salt: bytes | None = None) -> tuple[str, str]:
    raw_salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(normalize_pin(pin).encode("utf-8"), salt=raw_salt, n=2**14, r=8, p=1, dklen=32)
    return raw_salt.hex(), digest.hex()


def pin_matches(pin: str, salt_hex: str, digest_hex: str) -> bool:
    try:
        salt = bytes.fromhex(salt_hex or "")
        expected = bytes.fromhex(digest_hex or "")
    except ValueError:
        return False
    if not salt or not expected:
        return False
    _salt, digest = hash_pin(pin, salt)
    return hmac.compare_digest(bytes.fromhex(digest), expected)


def lock_deadline(now: datetime | None = None) -> str:
    moment = now or datetime.now(timezone.utc)
    return (moment + timedelta(minutes=PIN_LOCK_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")


def parse_lock(value: object) -> datetime | None:
    text = "" if value is None else str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc)


def lock_is_active(value: object, now: datetime | None = None) -> bool:
    deadline = parse_lock(value)
    if deadline is None:
        return False
    moment = now or datetime.now(timezone.utc)
    return moment < deadline

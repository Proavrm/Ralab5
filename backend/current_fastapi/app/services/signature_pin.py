"""PIN personnel de signature. Le secret n'est jamais stocké en clair."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

PIN_LEGACY_MIN_LENGTH = 4
PIN_LEGACY_MAX_LENGTH = 8
PIN_NEW_LENGTH = 6
PIN_MIN_LENGTH = PIN_LEGACY_MIN_LENGTH
PIN_MAX_LENGTH = PIN_LEGACY_MAX_LENGTH
PIN_MAX_FAILURES = 5
PIN_LOCK_MINUTES = 15


def normalize_pin(value: object) -> str:
    return "" if value is None else str(value).strip()


def _is_obviously_weak(pin: str) -> bool:
    if len(set(pin)) == 1:
        return True
    digits = [int(character) for character in pin]
    steps = [digits[index + 1] - digits[index] for index in range(len(digits) - 1)]
    if all(step == 1 for step in steps) or all(step == -1 for step in steps):
        return True
    half = len(pin) // 2
    if pin[:half] == pin[half:]:
        return True
    if pin[0] == pin[2] == pin[4] and pin[1] == pin[3] == pin[5]:
        return True
    return False


def pin_is_acceptable(value: object) -> bool:
    """Règle des nouveaux PIN. Un PIN déjà enregistré reste vérifiable tel quel."""
    pin = normalize_pin(value)
    return pin.isdigit() and len(pin) == PIN_NEW_LENGTH and not _is_obviously_weak(pin)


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

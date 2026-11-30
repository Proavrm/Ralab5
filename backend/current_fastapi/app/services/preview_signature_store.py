"""PIN d'essai d'une prévisualisation. Il ne remplace jamais le PIN du titulaire."""
from __future__ import annotations

from datetime import datetime, timezone

_PINS: dict[tuple[str, str], dict] = {}


def _key(actor_email: str, subject_email: str) -> tuple[str, str]:
    return (str(actor_email or "").strip().lower(), str(subject_email or "").strip().lower())


def clear_preview_pins() -> None:
    _PINS.clear()


def read_preview_pin(actor_email: str, subject_email: str) -> dict | None:
    found = _PINS.get(_key(actor_email, subject_email))
    return dict(found) if found else None


def store_preview_pin(actor_email: str, subject_email: str, salt: str, digest: str) -> None:
    _PINS[_key(actor_email, subject_email)] = {
        "signature_pin_salt": salt,
        "signature_pin_hash": digest,
        "signature_pin_failed_count": 0,
        "signature_pin_locked_until": None,
        "signature_pin_set_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    }


def register_preview_pin_failure(actor_email: str, subject_email: str, failures: int, locked_until: str | None) -> None:
    key = _key(actor_email, subject_email)
    current = dict(_PINS.get(key) or {})
    current["signature_pin_failed_count"] = int(failures)
    current["signature_pin_locked_until"] = locked_until
    _PINS[key] = current

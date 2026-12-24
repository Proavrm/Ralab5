"""Charge la personne connectée pour le rattachement des références."""
from __future__ import annotations

from fastapi import HTTPException

from app.repositories.security_repository import SecurityRepository
from app.services.identification_codes import IdentificationError

_SEC = SecurityRepository()


def load_actor(payload: dict) -> dict:
    email = str((payload or {}).get("sub") or "").strip().lower()
    user = _SEC.get_user_by_email(email) if email else None
    if user is None:
        raise HTTPException(status_code=401, detail="Compte introuvable.")
    return {
        "email": str(user["email"] or "").strip().lower(),
        "service_code": str(user["service_code"] or "").strip(),
        "employment_level_code": str(user["employment_level_code"] or "").strip(),
        "role_code": str(user["role_code"] or "").strip(),
    }


def identification_http_error(exc: IdentificationError) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


def require_lab_execution_actor(
    payload: dict,
    action_code: str = "sheet_create",
    labo_code: str | None = None,
) -> dict:
    from app.services.operational_access import require_operational_action

    return require_operational_action(payload, action_code, labo_code=labo_code)

"""Laboratoire effectif d'un matériel.

L'utilisateur distinct prime. Sinon le matériel reste vu par son propriétaire.
"""
from __future__ import annotations

from app.services.lab_geo_catalog import normalize_labo_code


def effective_labo_code(owner: str | None, user: str | None = None) -> str:
    user_code = normalize_labo_code(user)
    if user_code:
        return user_code
    return normalize_labo_code(owner)

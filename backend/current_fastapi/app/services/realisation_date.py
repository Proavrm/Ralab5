"""Date réelle de réalisation, commune au cycle de vie des essais.

La date prévisionnelle n'est jamais une date d'essai.
La date de feuille n'est une date réelle que pour les méthodologies
qui n'ont pas de champ opérationnel distinct.
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.services.feuille_rapport_validation_service import parse_resultats_payload

REALISATION_DATE_REQUIRED = "La date de réalisation de l'essai est obligatoire."

KIND_ESSAI = "essai"
KIND_FEUILLE = "feuille"
KIND_TV = "tv"

META_DATE_CODES = frozenset({"PMT", "DE"})
PAYLOAD_DATE_CODES = frozenset({"PL", "PLD", "WES", "FWD"})

PAYLOAD_COLUMN = {
    KIND_ESSAI: "resultats",
    KIND_FEUILLE: "resultats_json",
    KIND_TV: "validation_json",
}


def _text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _payload(kind: str, row: dict[str, Any]) -> dict[str, Any]:
    parsed = parse_resultats_payload(row.get(PAYLOAD_COLUMN.get(kind, "")))
    return parsed if isinstance(parsed, dict) else {}


def _meta(payload: dict[str, Any]) -> dict[str, Any]:
    meta = payload.get("meta")
    return meta if isinstance(meta, dict) else {}


def planned_date(payload: dict[str, Any] | None) -> str:
    source = payload if isinstance(payload, dict) else {}
    preparation = source.get("preparation") if isinstance(source.get("preparation"), dict) else {}
    return _text(preparation.get("date_prevue"))


def realisation_date(kind: str, row: dict[str, Any]) -> str:
    payload = _payload(kind, row)
    meta = _meta(payload)
    if kind == KIND_FEUILLE:
        code = _text(row.get("code_feuille")).upper()
        stored = _text(row.get("date_debut_reelle") or row.get("date_feuille"))
        if stored:
            return stored
        if code == "PMT":
            return _text(meta.get("date_essai"))
        if code in META_DATE_CODES:
            return _text(meta.get("date_essai"))
        if code in PAYLOAD_DATE_CODES:
            return _text(payload.get("date_essai") or meta.get("date_essai"))
        return _text(payload.get("date_essai") or meta.get("date_essai"))
    if kind == KIND_ESSAI:
        return _text(row.get("date_debut_reelle") or payload.get("date_essai") or row.get("date_debut"))
    if kind == KIND_TV:
        return _text(payload.get("date_essai") or row.get("date_prelevement"))
    return ""


def assert_realisation_date(kind: str, row: dict[str, Any]) -> str:
    value = realisation_date(kind, row)
    if not value:
        raise HTTPException(status_code=400, detail=REALISATION_DATE_REQUIRED)
    return value

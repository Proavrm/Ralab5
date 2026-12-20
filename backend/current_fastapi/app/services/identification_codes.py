"""Rattachement automatique des références de demande et d'exécution."""
from __future__ import annotations

from typing import Any

RST_POSTS = {
    "referent_scientifique_technique",
    "referent_scientifique_technique_adjoint",
}


class IdentificationError(ValueError):
    """Le rattachement de la personne ne permet pas d'attribuer un code."""


def normalize_code(value: object) -> str:
    return str(value or "").strip().upper()


def is_rst_post(employment_level_code: object) -> bool:
    return str(employment_level_code or "").strip().lower() in RST_POSTS


def is_rst_rattachement(code: object) -> bool:
    value = normalize_code(code)
    return value.startswith("RST") and len(value) > 3


def _row_value(row: Any, key: str, index: int = 0) -> str:
    if row is None:
        return ""
    if isinstance(row, dict):
        return str(row.get(key) or "")
    try:
        return str(row[key] or "")
    except Exception:
        return str(row[index] or "")


def laboratory_codes(conn) -> set[str]:
    rows = conn.execute("SELECT code FROM laboratoires").fetchall()
    return {normalize_code(_row_value(row, "code")) for row in rows if normalize_code(_row_value(row, "code"))}


def laboratory_region(conn, labo_code: str) -> str:
    row = conn.execute(
        "SELECT region FROM laboratoires WHERE upper(code) = ?",
        (normalize_code(labo_code),),
    ).fetchone()
    return normalize_code(_row_value(row, "region"))


def known_region_codes(conn) -> set[str]:
    rows = conn.execute(
        "SELECT DISTINCT region FROM laboratoires WHERE coalesce(region, '') <> ''"
    ).fetchall()
    return {normalize_code(_row_value(row, "region")) for row in rows if normalize_code(_row_value(row, "region"))}


def region_for_user(conn, user: dict) -> str:
    service = normalize_code(user.get("service_code") or user.get("service"))
    if not service:
        return ""
    if service in known_region_codes(conn):
        return service
    if service in laboratory_codes(conn):
        return laboratory_region(conn, service)
    return ""


def demande_code_for_user(conn, user: dict) -> str:
    """Code de demande : RST + région, ou code du laboratoire de la personne."""
    if is_rst_post(user.get("employment_level_code")):
        region = region_for_user(conn, user)
        if not region:
            raise IdentificationError("Région RST introuvable pour cette personne.")
        return f"RST{region}"
    service = normalize_code(user.get("service_code") or user.get("service"))
    labs = laboratory_codes(conn)
    if service in labs:
        return service
    raise IdentificationError("Laboratoire de rattachement introuvable pour cette personne.")


def executing_lab_for_user(conn, user: dict, requested_lab: object = None) -> str:
    """Laboratoire créateur d'une intervention, d'un prélèvement ou d'une campagne."""
    labs = laboratory_codes(conn)
    requested = normalize_code(requested_lab)
    if is_rst_post(user.get("employment_level_code")):
        if requested in labs:
            return requested
        raise IdentificationError("Indiquez le laboratoire d'exécution.")
    service = normalize_code(user.get("service_code") or user.get("service"))
    if service in labs:
        return service
    if requested in labs:
        return requested
    raise IdentificationError("Laboratoire créateur introuvable pour cette personne.")


def lab_from_reference(reference: object) -> str:
    text = normalize_code(reference)
    parts = text.split("-")
    if len(parts) >= 3:
        return parts[1]
    return ""

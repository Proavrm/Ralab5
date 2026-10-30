"""Rôle d'une référence déjà enregistrée. Ne crée aucune norme."""
from __future__ import annotations

import re
import sqlite3

ROLE_LABELS = {
    "norme": "Norme",
    "amendement": "Amendement",
    "annexe_nationale": "Annexe nationale",
    "consolidee": "Présentation consolidée",
}

_SEPARATOR = r"(?:\s*[/+\-]\s*|\s+)"
_MARKERS = (
    ("consolidee", re.compile(rf"(?i){_SEPARATOR}COMPIL\s*1\s*$")),
    ("consolidee", re.compile(rf"(?i){_SEPARATOR}COMPIL\s*$")),
    ("consolidee", re.compile(rf"(?i){_SEPARATOR}IN\s*1\s*$")),
    ("annexe_nationale", re.compile(rf"(?i){_SEPARATOR}NA\s*$")),
    ("annexe_nationale", re.compile(rf"(?i){_SEPARATOR}CN\s*$")),
    ("amendement", re.compile(rf"(?i){_SEPARATOR}A\s*[123]\s*$")),
)


def classify_reference(code: str | None) -> dict:
    """Lit le code canonique. Un nom de PDF ne passe pas par ici."""
    text = str(code or "").strip()
    for role, pattern in _MARKERS:
        match = pattern.search(text)
        if match is None:
            continue
        parent = text[: match.start()].strip(" -+/")
        if not parent:
            break
        return {"role": role, "parent_reference": parent}
    return {"role": "norme", "parent_reference": None}


def refresh_reference_links(connection: sqlite3.Connection) -> dict:
    """Classe les références existantes et les relie quand la principale existe."""
    from app.repositories.norme_referentiel_repository import normalize_reference

    rows = connection.execute("SELECT id, canonical_code, reference_role, parent_reference, parent_norme_id FROM qualite_normes").fetchall()
    by_key: dict[str, list[int]] = {}
    for row in rows:
        by_key.setdefault(normalize_reference(row["canonical_code"]), []).append(int(row["id"]))
    updated = 0
    for row in rows:
        classified = classify_reference(row["canonical_code"])
        parent_id = None
        parent_reference = classified["parent_reference"]
        if parent_reference:
            matches = [
                item for item in by_key.get(normalize_reference(parent_reference), [])
                if item != int(row["id"])
            ]
            if len(matches) == 1:
                parent_id = matches[0]
        role = classified["role"]
        if (
            (row["reference_role"] or "") == role
            and (row["parent_reference"] or None) == parent_reference
            and row["parent_norme_id"] == parent_id
        ):
            continue
        connection.execute(
            """
            UPDATE qualite_normes
            SET reference_role = ?, parent_reference = ?, parent_norme_id = ?
            WHERE id = ?
            """,
            (role, parent_reference, parent_id, int(row["id"])),
        )
        updated += 1
    return {"updated": updated, "norms": len(rows)}

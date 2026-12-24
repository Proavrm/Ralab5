"""Références d'essais labo / terrain rattachés à la table ``essais``.

Format canonique (aligné DE / SC / feuilles terrain) :
    YYYY-LABO-{CODE}{id:04d}
ex. 2026-AUV-CA1059, 2026-AUV-DE0042
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Mapping, Optional


_REF_YEAR_LABO = re.compile(r"^(\d{4})-([A-Z0-9]+)-", re.IGNORECASE)


def _execution_lab(code: str) -> str:
    labo = _clean(code).upper()
    if not labo or labo.startswith("RST"):
        return ""
    return labo


def _clean(value: Any) -> str:
    return str(value or "").strip()


def resolve_essai_year_labo(
    *,
    demande_reference: str = "",
    echantillon_reference: str = "",
    intervention_reference: str = "",
    labo_code: str = "",
    annee: Optional[int] = None,
) -> tuple[int, str]:
    year = int(annee) if annee else datetime.now().year
    for candidate in (intervention_reference, echantillon_reference, demande_reference):
        match = _REF_YEAR_LABO.match(_clean(candidate).upper())
        if match:
            year = int(match.group(1))
            labo = _execution_lab(match.group(2))
            if labo:
                return year, labo

    labo = _execution_lab(labo_code)
    if not labo:
        raise ValueError("Laboratoire d'origine manquant pour l'essai.")
    return year, labo


def build_essai_reference(
    *,
    essai_id: int,
    essai_code: str = "",
    demande_reference: str = "",
    echantillon_reference: str = "",
    intervention_reference: str = "",
    labo_code: str = "",
    annee: Optional[int] = None,
) -> str:
    """Construit la référence affichée d'un essai (table ``essais``)."""
    uid = int(essai_id)
    code = _clean(essai_code).upper()
    if not code:
        return f"ESSAI-{uid:04d}"

    try:
        year, labo = resolve_essai_year_labo(
            demande_reference=demande_reference,
            echantillon_reference=echantillon_reference,
            intervention_reference=intervention_reference,
            labo_code=labo_code,
            annee=annee,
        )
    except ValueError:
        return f"ESSAI-{uid:04d}"
    return f"{year}-{labo}-{code}{uid:04d}"


def build_essai_reference_from_row(row: Mapping[str, Any]) -> str:
    """Helper pour dict / sqlite3.Row déjà enrichis (joins demande / éch / interv)."""
    data = dict(row)
    essai_id = data.get("uid") if data.get("uid") is not None else data.get("id")
    return build_essai_reference(
        essai_id=int(essai_id or 0),
        essai_code=str(data.get("essai_code") or data.get("code_essai") or ""),
        demande_reference=str(
            data.get("demande_reference")
            or data.get("demande_ref")
            or ""
        ),
        echantillon_reference=str(
            data.get("echantillon_reference")
            or data.get("ech_ref")
            or ""
        ),
        intervention_reference=str(
            data.get("intervention_reference")
            or data.get("intervention_ref")
            or data.get("intervention_reelle_reference")
            or ""
        ),
        labo_code=str(data.get("labo_code") or ""),
        annee=data.get("annee"),
    )

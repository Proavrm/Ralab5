"""
Valeur technique traçable — aucune grandeur métier sans unité ni origine.

source_type : measured | ftp | catalog | normative | user_input | assumed | legacy | to_confirm | to_verify | document | document_reference | project_reference | structure_snapshot | calculated | provisional | external_calculation
status      : measured | ftp | catalog | normative | user_input | assumed | legacy | to_confirm | to_verify | document | document_reference | project_reference | structure_snapshot | calculated | provisional
"""

from __future__ import annotations

from typing import Any


SOURCE_TYPES = (
    "measured",
    "ftp",
    "catalog",
    "normative",
    "user_input",
    "assumed",
    "legacy",
    "to_confirm",
    "to_verify",
    "document",
    "document_reference",
    "project_reference",
    "structure_snapshot",
    "calculated",
    "provisional",
    "external_calculation",
)

SOURCE_LABELS_FR = {
    "measured": "Mesuré",
    "ftp": "FTP",
    "catalog": "Catalogue",
    "normative": "Normatif",
    "user_input": "Saisie",
    "assumed": "Hypothèse",
    "legacy": "Legacy",
    "to_confirm": "À confirmer",
    "to_verify": "À vérifier",
    "document": "Document",
    "document_reference": "Référence documentaire",
    "project_reference": "Référence projet",
    "structure_snapshot": "Snapshot structure",
    "calculated": "Calculé",
    "provisional": "Provisoire",
    "external_calculation": "Calcul externe",
}


def traced(
    value: Any,
    unit: str,
    *,
    source_type: str = "assumed",
    source_reference: str = "",
    status: str | None = None,
    formule: str | None = None,
    details: dict[str, Any] | None = None,
    calculated_by: str | None = None,
) -> dict[str, Any]:
    kind = str(source_type or "assumed").strip().lower()
    if kind not in SOURCE_TYPES:
        kind = "assumed"
    st = str(status or kind).strip().lower()
    if st not in SOURCE_TYPES:
        st = kind
    out: dict[str, Any] = {
        "value": value,
        "unit": unit,
        "source_type": kind,
        "source_reference": source_reference or "",
        "status": st,
        "label_fr": SOURCE_LABELS_FR.get(kind, kind),
    }
    if formule:
        out["formule"] = formule
    if details:
        out["details"] = details
    if calculated_by:
        out["calculated_by"] = calculated_by
    return out


def traced_num(payload: Any) -> float | None:
    if payload is None or payload == "":
        return None
    if isinstance(payload, dict):
        payload = payload.get("value")
    try:
        return float(payload)
    except (TypeError, ValueError):
        return None

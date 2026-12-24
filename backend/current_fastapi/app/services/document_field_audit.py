"""Trace les modifications de correction ou de révision. Ce n'est pas une source métier."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from app.services.essai_lifecycle import (
    CORRECTION_REQUESTED_STATUS,
    KIND_FEUILLE,
    STATUS_BROUILLON,
    _insert_event,
    _now,
    lifecycle_status_from_row,
    load_subject,
)

SKIP_KEYS = {
    "document_signatures",
    "validation_history",
    "rapport_status",
    "validation_status",
    "report_status",
    "write_generation",
    "presentation_model",
    "updated_at",
    "created_at",
    "documentary",
    "resume",
}
GRAPHIC_KEYS = {
    "symbole", "couleur", "etat", "remplissage", "couleur_contour", "couleur_remplissage",
    "couleur_texte", "taille", "epaisseur", "rotation", "libelle_visible", "taille_texte",
    "position_libelle", "decalage_libelle", "rotation_texte", "taille_rapport",
    "epaisseur_rapport", "taille_texte_rapport", "decalage_libelle_rapport",
}
EMPTY = {"", "none", "null", "undefined", "—", "-"}


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _canonical(value: Any) -> str:
    text = _clean(value)
    if text.lower() in EMPTY:
        return ""
    candidate = text.replace(",", ".")
    try:
        number = Decimal(candidate)
    except (InvalidOperation, ValueError):
        return text
    normalized = format(number.normalize(), "f")
    if "." in normalized:
        normalized = normalized.rstrip("0").rstrip(".")
    return normalized or "0"


def _point_key(item: Any, index: int) -> str:
    if isinstance(item, dict):
        for key in ("id", "pmt_id", "uid"):
            raw = item.get(key)
            if raw not in (None, ""):
                return str(raw)
    return f"idx{index}"


def _flatten(value: Any, prefix: str = "") -> dict[str, str]:
    rows: dict[str, str] = {}
    if isinstance(value, dict):
        for key, item in value.items():
            name = str(key)
            if name in SKIP_KEYS or name in GRAPHIC_KEYS:
                continue
            if name == "observations" and "observation" in value:
                continue
            path = f"{prefix}.{name}" if prefix else name
            rows.update(_flatten(item, path))
        return rows
    if isinstance(value, list):
        if value and all(isinstance(item, dict) for item in value):
            for index, item in enumerate(value):
                rows.update(_flatten(item, f"{prefix}[{_point_key(item, index)}]"))
            return rows
        rows[prefix or "liste"] = _canonical(len(value))
        for index, item in enumerate(value[:40]):
            rows.update(_flatten(item, f"{prefix}[{index}]"))
        return rows
    rows[prefix or "valeur"] = _canonical(value)
    return rows


def documentary_audit_needed(status: str, working_revision: int) -> bool:
    normalized = _clean(status)
    if normalized == CORRECTION_REQUESTED_STATUS:
        return True
    return normalized == STATUS_BROUILLON and int(working_revision or 1) > 1


def _audit_context(payload: dict[str, Any], status: str, working: int) -> dict[str, Any]:
    correction = status == CORRECTION_REQUESTED_STATUS
    return {
        "working_revision": working,
        "correction": correction,
        "correction_requested_at": _clean(payload.get("correction_requested_at")),
        "correction_requested_by": _clean(payload.get("correction_requested_by")),
        "revision_reason": _clean(payload.get("revision_reason") or payload.get("unlock_reason") or ""),
        "recorded_at": _now(),
    }


def record_documentary_field_changes(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    before: Any,
    after: Any,
    actor_email: str,
    actor_label: str,
    motif: str = "",
) -> int:
    row = load_subject(conn, kind, subject_id)
    status = lifecycle_status_from_row(kind, row)
    working = int(row.get("working_revision") or 1)
    if not documentary_audit_needed(status, working):
        return 0
    previous = _flatten(before if isinstance(before, dict) else {})
    current = _flatten(after if isinstance(after, dict) else {})
    changes = []
    for path in sorted(set(previous) | set(current)):
        old = previous.get(path, "")
        new = current.get(path, "")
        if old == new:
            continue
        changes.append({"field": path, "previous": old, "next": new})
        if len(changes) >= 80:
            break
    if not changes:
        return 0
    payload = before if isinstance(before, dict) else {}
    context = _audit_context(payload, status, working)
    recorded_at = context["recorded_at"]
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type="documentary_edit",
        from_status=status,
        to_status=status,
        reason=motif or ("Correction documentaire" if context["correction"] else "Révision documentaire"),
        reason_codes=["correction"] if context["correction"] else ["revision"],
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=row.get("current_immutable_revision_id"),
        new_revision_id=None,
        working_revision=working,
        details={
            "changes": changes,
            "working_revision": working,
            "correction": context["correction"],
            "correction_requested_at": context["correction_requested_at"],
            "correction_requested_by": context["correction_requested_by"],
            "revision_reason": context["revision_reason"],
            "actor_email": _clean(actor_email).lower(),
            "actor_label": _clean(actor_label),
            "recorded_at": recorded_at,
        },
    )
    return len(changes)


def record_feuille_documentary_edit(conn: Any, feuille_id: int, before: Any, after: Any, actor_email: str, actor_label: str) -> int:
    return record_documentary_field_changes(
        conn,
        KIND_FEUILLE,
        int(feuille_id),
        before=before,
        after=after,
        actor_email=actor_email,
        actor_label=actor_label,
    )

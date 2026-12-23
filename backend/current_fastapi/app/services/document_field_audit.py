"""Trace les modifications de correction ou de révision. Ce n'est pas une source métier."""
from __future__ import annotations

from typing import Any

from app.services.essai_lifecycle import (
    CORRECTION_REQUESTED_STATUS,
    KIND_FEUILLE,
    STATUS_BROUILLON,
    _insert_event,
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
}


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _flatten(value: Any, prefix: str = "") -> dict[str, str]:
    rows: dict[str, str] = {}
    if isinstance(value, dict):
        for key, item in value.items():
            name = str(key)
            if name in SKIP_KEYS:
                continue
            path = f"{prefix}.{name}" if prefix else name
            rows.update(_flatten(item, path))
        return rows
    if isinstance(value, list):
        rows[prefix or "liste"] = str(len(value))
        for index, item in enumerate(value[:40]):
            rows.update(_flatten(item, f"{prefix}[{index}]"))
        return rows
    rows[prefix or "valeur"] = _clean(value)
    return rows


def documentary_audit_needed(status: str, working_revision: int) -> bool:
    normalized = _clean(status)
    if normalized == CORRECTION_REQUESTED_STATUS:
        return True
    return normalized == STATUS_BROUILLON and int(working_revision or 1) > 1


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
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type="documentary_edit",
        from_status=status,
        to_status=status,
        reason=motif or "Modification documentaire",
        reason_codes=["correction"] if status == CORRECTION_REQUESTED_STATUS else ["revision"],
        actor_email=actor_email,
        actor_label=actor_label,
        previous_revision_id=row.get("current_immutable_revision_id"),
        new_revision_id=None,
        working_revision=working,
        details={
            "changes": changes,
            "working_revision": working,
            "correction": status == CORRECTION_REQUESTED_STATUS,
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

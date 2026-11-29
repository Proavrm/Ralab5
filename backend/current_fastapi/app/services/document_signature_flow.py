"""Enregistre les actes de signature sur le cycle commun, sans identité imposée par le client."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from app.repositories.security_repository import SecurityRepository
from app.services.document_signatures import (
    DECLARATIONS,
    EVENT_BY_RESPONSIBILITY,
    RESPONSIBILITIES,
    applicable_signatures,
    content_hashes,
    public_signature,
    signer_in_scope,
)
from app.services.essai_lifecycle import (
    KIND_ESSAI,
    KIND_FEUILLE,
    STATUS_BROUILLON,
    SUBJECT_PAYLOAD_COLUMN,
    _insert_event,
    _json_dump,
    _now,
    _payload_from_row,
    _table_columns,
    lifecycle_status_from_row,
    list_events,
    load_subject,
    validate_subject,
)
from app.services.signature_pin import (
    PIN_MAX_FAILURES,
    hash_pin,
    lock_deadline,
    lock_is_active,
    normalize_pin,
    pin_is_acceptable,
    pin_matches,
)

_SECURITY = SecurityRepository()


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _row_value(row: Any, key: str) -> str:
    if row is None:
        return ""
    if isinstance(row, dict):
        return _clean(row.get(key))
    try:
        return _clean(row[key])
    except (KeyError, IndexError, TypeError):
        return ""


def document_lab_code(conn: Any, kind: str, row: dict) -> str:
    if kind == KIND_FEUILLE:
        found = conn.execute(
            """
            SELECT d.labo_code AS labo_code
            FROM feuilles_terrain f
            LEFT JOIN demandes d ON d.id = f.demande_id
            WHERE f.id = ?
            """,
            (int(row["id"]),),
        ).fetchone()
        lab = _row_value(found, "labo_code")
        if lab:
            return lab.upper()
    return _clean(row.get("labo_code")).upper()


def _signature_records(conn: Any, kind: str, subject_id: int) -> list[dict]:
    records = []
    for event in reversed(list_events(conn, kind, subject_id)):
        if event.get("event_type") not in EVENT_BY_RESPONSIBILITY.values():
            continue
        details = event.get("details") if isinstance(event.get("details"), dict) else {}
        signature = details.get("signature") if isinstance(details.get("signature"), dict) else None
        if signature:
            signature = dict(signature)
            signature["event_id"] = event.get("id")
            records.append(signature)
    return records


def attach_document_signatures(conn: Any, kind: str, subject_id: int, payload: dict) -> dict:
    hashes = content_hashes(payload)
    grouped = applicable_signatures(_signature_records(conn, kind, subject_id), hashes)
    redacteur = payload.get("redacteur") if isinstance(payload.get("redacteur"), dict) else {}
    payload["document_signatures"] = {
        "applicable": grouped,
        "redacteur": {
            "email": _clean(redacteur.get("email")).lower(),
            "display_name": _clean(redacteur.get("display_name")),
        },
        "hashes": hashes,
        "visa_kind": "visa_graphique",
    }
    return payload


def _write_payload(conn: Any, kind: str, row: dict, payload: dict) -> None:
    column = SUBJECT_PAYLOAD_COLUMN[kind]
    table = {"essai": "essais", "feuille": "feuilles_terrain", "tv": "echantillons"}[kind]
    conn.execute(
        f"UPDATE {table} SET {column} = ? WHERE id = ?",
        (_json_dump(payload), int(row["id"])),
    )


def _profile_signature(email: str, display_name: str) -> dict:
    profile = _SECURITY.get_user_profile(email)
    name = _row_value(profile, "signature_display_name") or display_name or email
    function_name = _row_value(profile, "signature_role_title") or _row_value(profile, "professional_title")
    return {
        "signature_display_name": name,
        "signature_role_title": function_name,
        "signature_image_data": _row_value(profile, "signature_image_data"),
        "signature_scale_percent": int(_row_value(profile, "signature_scale_percent") or 100),
        "signature_offset_x": int(_row_value(profile, "signature_offset_x") or 0),
        "signature_offset_y": int(_row_value(profile, "signature_offset_y") or 0),
    }


def verify_signature_pin(email: str, pin: str) -> None:
    record = _SECURITY.read_signature_pin(email)
    digest = _row_value(record, "signature_pin_hash")
    salt = _row_value(record, "signature_pin_salt")
    if not digest or not salt:
        raise HTTPException(status_code=409, detail="Définissez d'abord votre code PIN de signature.")
    if lock_is_active(_row_value(record, "signature_pin_locked_until")):
        raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez plus tard.")
    if pin_matches(pin, salt, digest):
        _SECURITY.register_signature_pin_failure(email, 0, None)
        return
    failures = int(_row_value(record, "signature_pin_failed_count") or 0) + 1
    locked = lock_deadline() if failures >= PIN_MAX_FAILURES else None
    _SECURITY.register_signature_pin_failure(email, failures, locked)
    if locked:
        raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez plus tard.")
    raise HTTPException(status_code=403, detail="Code PIN incorrect.")


def configure_signature_pin(
    *,
    email: str,
    identity_email: str,
    pin: str,
    confirmation: str,
    current_pin: str = "",
    reset: bool = False,
) -> dict:
    if _clean(identity_email).lower() != _clean(email).lower():
        raise HTTPException(status_code=403, detail="La confirmation d'identité ne correspond pas à la session.")
    if not pin_is_acceptable(pin) or normalize_pin(pin) != normalize_pin(confirmation):
        raise HTTPException(status_code=400, detail="Le PIN doit être confirmé et contenir 4 à 8 chiffres.")
    existing = _SECURITY.read_signature_pin(email)
    has_pin = bool(_row_value(existing, "signature_pin_hash"))
    if has_pin and not reset:
        verify_signature_pin(email, current_pin)
    if has_pin and reset and lock_is_active(_row_value(existing, "signature_pin_locked_until")):
        raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez plus tard.")
    salt, digest = hash_pin(pin)
    _SECURITY.store_signature_pin(email, salt, digest, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))
    return {"ok": True, "configured": True}


def pin_status(email: str) -> dict:
    record = _SECURITY.read_signature_pin(email)
    profile = _profile_signature(email, "")
    return {
        "configured": bool(_row_value(record, "signature_pin_hash")),
        "signature_display_name": profile["signature_display_name"],
        "signature_role_title": profile["signature_role_title"],
        "signature_image_data": profile["signature_image_data"],
        "signature_scale_percent": profile["signature_scale_percent"],
        "signature_offset_x": profile["signature_offset_x"],
        "signature_offset_y": profile["signature_offset_y"],
    }


def designate_redacteur(conn: Any, kind: str, subject_id: int, *, actor_email: str, redacteur_email: str, redacteur_name: str) -> dict:
    row = load_subject(conn, kind, subject_id, for_update=True)
    payload = _payload_from_row(kind, row)
    payload["redacteur"] = {
        "email": _clean(redacteur_email).lower(),
        "display_name": _clean(redacteur_name),
        "designated_by": _clean(actor_email).lower(),
        "designated_at": _now(),
    }
    _write_payload(conn, kind, row, payload)
    return payload["redacteur"]


def sign_document(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    responsibility: str,
    actor_email: str,
    actor_label: str,
    service_code: str,
    scope_code: str,
    full_control: bool,
    pin: str,
    resolved: dict,
) -> dict:
    if responsibility not in RESPONSIBILITIES:
        raise HTTPException(status_code=400, detail="Responsabilité de signature inconnue.")
    row = load_subject(conn, kind, subject_id, for_update=True)
    lab = document_lab_code(conn, kind, row)
    if not signer_in_scope(scope_code, service_code, lab, full_control=full_control):
        raise HTTPException(status_code=403, detail="Ce document est hors de votre périmètre.")
    action = "validate" if responsibility == "validation" else "submit"
    from app.services.essai_lifecycle import assert_lifecycle_permission

    assert_lifecycle_permission(resolved, kind, action)
    verify_signature_pin(actor_email, pin)
    payload = _payload_from_row(kind, row)
    if responsibility == "redaction":
        expected = _clean((payload.get("redacteur") or {}).get("email") if isinstance(payload.get("redacteur"), dict) else "").lower()
        if not expected or expected != _clean(actor_email).lower():
            raise HTTPException(status_code=403, detail="Seul le rédacteur désigné peut signer la rédaction.")
    hashes = content_hashes(payload)
    existing = applicable_signatures(_signature_records(conn, kind, subject_id), hashes).get(responsibility) or []
    if any(_clean(item.get("email")).lower() == _clean(actor_email).lower() for item in existing):
        raise HTTPException(status_code=409, detail="Cette signature est déjà enregistrée pour le contenu actuel.")
    profile = _profile_signature(actor_email, actor_label)
    signed_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    signature = {
        "responsibility": responsibility,
        "email": _clean(actor_email).lower(),
        "signed_at": signed_at,
        "hashes": hashes,
        "declaration": DECLARATIONS[responsibility],
        "visa_kind": "visa_graphique",
        **profile,
    }
    status = lifecycle_status_from_row(kind, row) or STATUS_BROUILLON
    event_id = _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type=EVENT_BY_RESPONSIBILITY[responsibility],
        from_status=status,
        to_status=status,
        reason=DECLARATIONS[responsibility],
        reason_codes=[],
        actor_email=_clean(actor_email).lower(),
        actor_label=profile["signature_display_name"],
        previous_revision_id=row.get("current_immutable_revision_id"),
        new_revision_id=None,
        working_revision=int(row.get("working_revision") or 1),
        details={"signature": signature, "document_reference": _clean(row.get("reference"))},
    )
    signature["event_id"] = event_id
    attach_document_signatures(conn, kind, subject_id, payload)
    _write_payload(conn, kind, row, payload)
    if responsibility == "realisation" and kind == KIND_FEUILLE and "statut" in _table_columns(conn, "feuilles_terrain"):
        conn.execute(
            "UPDATE feuilles_terrain SET statut = ? WHERE id = ? AND COALESCE(lifecycle_status, '') NOT IN ('Validé technique', 'Émis')",
            ("Terminé", int(row["id"])),
        )
    result = {"ok": True, "responsibility": responsibility, "signature": public_signature(signature)}
    if responsibility == "validation":
        validated = validate_subject(
            conn,
            kind,
            subject_id,
            actor_email=_clean(actor_email).lower(),
            actor_label=profile["signature_display_name"],
            comment="",
        )
        result["revision_no"] = validated.get("revision_no")
        result["status"] = validated.get("status")
    return result

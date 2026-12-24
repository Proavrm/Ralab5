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
    missing_prior_signature,
    official_operator_emails,
    public_signature,
    signer_in_scope,
)
from app.services.preview_signature_store import (
    read_preview_pin,
    register_preview_pin_failure,
    store_preview_pin,
)
from app.services.essai_lifecycle import (
    KIND_ESSAI,
    KIND_FEUILLE,
    KIND_TV,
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
    normalize_presentation_model,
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

PIN_NOT_CONFIGURED = "Définissez d'abord votre code PIN de signature."
PIN_INCORRECT = "Code PIN incorrect."
SIGNATURE_ALREADY_RECORDED = "Cette signature est déjà enregistrée pour le contenu actuel."
SUBMIT_SIGNATURE_REQUIRED = (
    "La soumission exige une signature de rédaction valide portant sur le contenu effectivement soumis."
)
CONTENT_CHANGED_BEFORE_SIGNATURE = (
    "Le document a été modifié depuis l'ouverture du formulaire. Rechargez avant de signer."
)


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
            SELECT COALESCE(NULLIF(i.labo_code, ''), NULLIF(d.labo_code, '')) AS labo_code
            FROM feuilles_terrain f
            LEFT JOIN demandes d ON d.id = f.demande_id
            LEFT JOIN interventions i ON i.id = f.intervention_id
            WHERE f.id = ?
            """,
            (int(row["id"]),),
        ).fetchone()
        lab = _row_value(found, "labo_code")
        if lab:
            return lab.upper()
    if kind == KIND_ESSAI:
        found = conn.execute(
            """
            SELECT COALESCE(ech.labo_code, i.labo_code, d.labo_code) AS labo_code
            FROM essais e
            LEFT JOIN echantillons ech ON ech.id = e.echantillon_id
            LEFT JOIN interventions i ON i.id = e.intervention_id
            LEFT JOIN demandes d ON d.id = COALESCE(ech.demande_id, i.demande_id)
            WHERE e.id = ?
            """,
            (int(row["id"]),),
        ).fetchone()
        lab = _row_value(found, "labo_code")
        if lab:
            return lab.upper()
    if kind == KIND_TV:
        found = conn.execute(
            """
            SELECT COALESCE(ech.labo_code, d.labo_code) AS labo_code
            FROM echantillons ech
            LEFT JOIN demandes d ON d.id = ech.demande_id
            WHERE ech.id = ?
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
    records = _signature_records(conn, kind, subject_id)
    redacteur = payload.get("redacteur") if isinstance(payload.get("redacteur"), dict) else {}
    table = {"essai": "essais", "feuille": "feuilles_terrain", "tv": "echantillons"}[kind]
    columns = _table_columns(conn, table)
    selected = [name for name in ("lifecycle_status", "statut", "working_revision") if name in columns]
    status_row = conn.execute(
        f"SELECT {', '.join(selected) or 'id'} FROM {table} WHERE id = ?",
        (int(subject_id),),
    ).fetchone() if selected else None
    status = _row_value(status_row, "lifecycle_status")
    operational = _row_value(status_row, "statut").lower()
    try:
        working = int(_row_value(status_row, "working_revision") or 1) or 1
    except (TypeError, ValueError):
        working = 1
    preserve = (
        status not in {"", STATUS_BROUILLON}
        or working > 1
        or operational in {"terminé", "termine", "terminée", "terminee"}
    )
    invalid_before = _clean(payload.get("redaction_invalid_before"))
    payload["document_signatures"] = {
        "applicable": applicable_signatures(
            records, hashes, preserve_realisation=preserve, redaction_invalid_before=invalid_before
        ),
        "preview_applicable": applicable_signatures(
            records, hashes, preview=True, preserve_realisation=preserve, redaction_invalid_before=invalid_before
        ),
        "redacteur": {
            "email": _clean(redacteur.get("email")).lower(),
            "display_name": _clean(redacteur.get("display_name")),
        },
        "hashes": hashes,
        "visa_kind": "visa_graphique",
    }
    return payload


def _write_payload(conn: Any, kind: str, row: dict, payload: dict) -> None:
    if kind == KIND_FEUILLE and str(row.get("code_feuille") or "").strip().upper() == "PMT":
        from app.services.pmt_relational import store_pmt_operational_payload

        store_pmt_operational_payload(conn, int(row["id"]), payload, "PMT")
        return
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


def _preview_pin(actor_email: str, subject_email: str) -> bool:
    actor = _clean(actor_email).lower()
    subject = _clean(subject_email).lower()
    return bool(actor and subject and actor != subject)


def verify_signature_pin(email: str, pin: str, *, preview_actor: str = "") -> None:
    preview = _preview_pin(preview_actor, email)
    record = read_preview_pin(preview_actor, email) if preview else _SECURITY.read_signature_pin(email)
    digest = _row_value(record, "signature_pin_hash")
    salt = _row_value(record, "signature_pin_salt")
    if not digest or not salt:
        raise HTTPException(status_code=409, detail=PIN_NOT_CONFIGURED)
    if lock_is_active(_row_value(record, "signature_pin_locked_until")):
        raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez plus tard.")
    if pin_matches(pin, salt, digest):
        if preview:
            register_preview_pin_failure(preview_actor, email, 0, None)
        else:
            _SECURITY.register_signature_pin_failure(email, 0, None)
        return
    failures = int(_row_value(record, "signature_pin_failed_count") or 0) + 1
    locked = lock_deadline() if failures >= PIN_MAX_FAILURES else None
    if preview:
        register_preview_pin_failure(preview_actor, email, failures, locked)
    else:
        _SECURITY.register_signature_pin_failure(email, failures, locked)
        from app.services.pin_security import note_pin_failure

        note_pin_failure(email, locked is not None)
    if locked:
        raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez plus tard.")
    raise HTTPException(status_code=403, detail=PIN_INCORRECT)


def configure_signature_pin(
    *,
    email: str,
    identity_email: str,
    pin: str,
    confirmation: str,
    current_pin: str = "",
    reset: bool = False,
    preview_actor: str = "",
    auth_mode: str = "",
    proxy_identity: str = "",
    activation_code: str = "",
) -> dict:
    if _clean(identity_email).lower() != _clean(email).lower():
        raise HTTPException(status_code=403, detail="La confirmation d'identité ne correspond pas à la session.")
    from app.services.pin_security import (
        assert_write_allowed,
        authorization_block_reason,
        consume_reset,
        decide_pin_write,
        note_pin_defined,
        public_pin_security,
    )

    preview = _preview_pin(preview_actor, email)
    account = _clean(email).lower()
    security = {} if preview else public_pin_security(account)
    pending = bool(security.get("reset_pending"))
    existing = read_preview_pin(preview_actor, email) if preview else _SECURITY.read_signature_pin(email)
    has_pin = bool(_row_value(existing, "signature_pin_hash"))
    if not preview and not has_pin and not pending and security.get("schema_ready"):
        from app.services.pin_security import _store

        latest = _store().latest_authorization(account)
        if latest is not None and authorization_block_reason(latest) not in {"", "missing"}:
            raise HTTPException(status_code=409, detail="L'autorisation de réinitialisation n'est plus utilisable.")
    current_ok = True
    if has_pin and not pending and not reset:
        verify_signature_pin(email, current_pin, preview_actor=preview_actor)
    elif has_pin and not pending and reset:
        current_ok = False
    new_ok = pin_is_acceptable(pin) and normalize_pin(pin) == normalize_pin(confirmation)
    action = decide_pin_write(
        has_pin=has_pin and not pending,
        pending=pending and not preview,
        reset_flag=bool(reset),
        auth_mode="" if preview else auth_mode,
        identity_fresh=False,
        current_ok=current_ok,
        new_ok=new_ok,
        opening_allowed=preview,
    )
    assert_write_allowed(action)
    salt, digest = hash_pin(pin)
    set_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    if preview:
        store_preview_pin(preview_actor, email, salt, digest)
    elif action == "consume_authorization":
        consume_reset(account, salt, digest, set_at, "" if preview else activation_code, pin)
    else:
        _SECURITY.store_signature_pin(account, salt, digest, set_at)
        note_pin_defined(account, action == "create")
    return {"ok": True, "configured": True, "preview": preview}


def pin_status(email: str, *, preview_actor: str = "") -> dict:
    preview = _preview_pin(preview_actor, email)
    record = read_preview_pin(preview_actor, email) if preview else _SECURITY.read_signature_pin(email)
    profile = _profile_signature(email, "")
    from app.services.pin_security import public_pin_security

    security = {} if preview else public_pin_security(_clean(email).lower())
    locked = lock_is_active(_row_value(record, "signature_pin_locked_until"))
    return {
        "configured": bool(_row_value(record, "signature_pin_hash")),
        "set_at": "" if preview else _row_value(record, "signature_pin_set_at"),
        "locked": locked,
        "locked_until": _row_value(record, "signature_pin_locked_until") if locked else "",
        "preview": preview,
        **security,
        "signature_display_name": profile["signature_display_name"],
        "signature_role_title": profile["signature_role_title"],
        "signature_image_data": profile["signature_image_data"],
        "signature_scale_percent": profile["signature_scale_percent"],
        "signature_offset_x": profile["signature_offset_x"],
        "signature_offset_y": profile["signature_offset_y"],
    }


def assert_redaction_signature_for_submit(conn: Any, kind: str, subject_id: int) -> None:
    row = load_subject(conn, kind, subject_id, for_update=True)
    payload = _payload_from_row(kind, row)
    attach_document_signatures(conn, kind, subject_id, payload)
    redacteur = payload.get("redacteur") if isinstance(payload.get("redacteur"), dict) else {}
    redacteur_email = _clean(redacteur.get("email")).lower()
    applicable = (payload.get("document_signatures") or {}).get("applicable") or {}
    signed = applicable.get("redaction") or []
    if not redacteur_email or not any(_clean(item.get("email")).lower() == redacteur_email for item in signed):
        raise HTTPException(status_code=409, detail=SUBMIT_SIGNATURE_REQUIRED)
    if not (applicable.get("realisation") or []):
        raise HTTPException(status_code=409, detail=SUBMIT_SIGNATURE_REQUIRED)


def designate_redacteur(conn: Any, kind: str, subject_id: int, *, actor_email: str, redacteur_email: str, redacteur_name: str) -> dict:
    row = load_subject(conn, kind, subject_id, for_update=True)
    from app.services.essai_lifecycle import is_locked_status

    if is_locked_status(lifecycle_status_from_row(kind, row)):
        raise HTTPException(status_code=409, detail="Le rédacteur ne peut plus être modifié après la soumission.")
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
    preview_actor: str = "",
    competence_ack: str = "",
    write_generation: int | None = None,
) -> dict:
    if responsibility not in RESPONSIBILITIES:
        raise HTTPException(status_code=400, detail="Responsabilité de signature inconnue.")
    account = _SECURITY.get_user_by_email(_clean(actor_email).lower())
    if account is None or int(account["is_active"]) != 1:
        raise HTTPException(status_code=401, detail="Compte inactif. Aucune nouvelle signature officielle n'est possible.")
    row = load_subject(conn, kind, subject_id, for_update=True)
    if write_generation is not None:
        current_generation = int(row.get("write_generation") or 1)
        if current_generation != int(write_generation):
            raise HTTPException(status_code=409, detail=CONTENT_CHANGED_BEFORE_SIGNATURE)
    lab = document_lab_code(conn, kind, row)
    if not signer_in_scope(scope_code, service_code, lab, full_control=full_control):
        raise HTTPException(status_code=403, detail="Ce document est hors de votre périmètre.")
    action = "validate" if responsibility == "validation" else "submit"
    from app.services.essai_lifecycle import assert_lifecycle_permission

    assert_lifecycle_permission(resolved, kind, action)
    preview = _preview_pin(preview_actor, actor_email)
    verify_signature_pin(actor_email, pin, preview_actor=preview_actor)
    payload = _payload_from_row(kind, row)
    redacteur_email = _clean((payload.get("redacteur") or {}).get("email") if isinstance(payload.get("redacteur"), dict) else "").lower()
    if responsibility == "redaction" and (not redacteur_email or redacteur_email != _clean(actor_email).lower()):
        raise HTTPException(status_code=403, detail="Seul le rédacteur désigné peut signer la rédaction.")
    if responsibility == "realisation" and _clean(actor_email).lower() not in official_operator_emails(payload):
        raise HTTPException(status_code=403, detail="Seul un opérateur réel identifié peut signer sa propre participation.")
    from app.services.realisation_date import assert_realisation_date

    assert_realisation_date(kind, row)
    status = lifecycle_status_from_row(kind, row) or STATUS_BROUILLON
    operational = _clean(row.get("statut")).lower()
    working = int(row.get("working_revision") or 1)
    realisation_closed = (
        status not in {"", STATUS_BROUILLON}
        or working > 1
        or operational in {"terminé", "termine", "terminée", "terminee"}
    )
    if responsibility == "realisation" and realisation_closed:
        raise HTTPException(
            status_code=409,
            detail="La signature de réalisation est close. Une correction ou une révision ne la rouvre pas.",
        )
    if responsibility == "redaction" and status not in {"", STATUS_BROUILLON, "Correction demandée"}:
        raise HTTPException(status_code=409, detail="La rédaction ne peut être signée que depuis le brouillon ou une correction demandée.")
    if responsibility == "validation" and status not in {"À valider", "Brouillon", ""}:
        raise HTTPException(status_code=409, detail="La validation technique exige un rapport à valider.")
    hashes = content_hashes(payload)
    records = _signature_records(conn, kind, subject_id)
    preserve = realisation_closed
    applicable = applicable_signatures(
        records,
        hashes,
        preview=preview,
        preserve_realisation=preserve,
        redaction_invalid_before=_clean(payload.get("redaction_invalid_before")),
    )
    blocked = missing_prior_signature(responsibility, applicable, redacteur_email)
    if blocked:
        raise HTTPException(status_code=409, detail=blocked)
    existing = applicable.get(responsibility) or []
    if any(_clean(item.get("email")).lower() == _clean(actor_email).lower() for item in existing):
        raise HTTPException(status_code=409, detail=SIGNATURE_ALREADY_RECORDED)
    profile = _profile_signature(actor_email, actor_label)
    signed_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")
    signature = {
        "responsibility": responsibility,
        "email": _clean(actor_email).lower(),
        "signed_at": signed_at,
        "hashes": hashes,
        "declaration": (
            DECLARATIONS["redaction_correction"]
            if responsibility == "redaction" and status == "Correction demandée"
            else DECLARATIONS["redaction_revision"]
            if responsibility == "redaction" and working > 1
            else DECLARATIONS[responsibility]
        ),
        "role": (
            "reviseur"
            if responsibility == "redaction" and working > 1
            else responsibility
        ),
        "visa_kind": "visa_graphique",
        "preview": preview,
        "preview_actor": _clean(preview_actor).lower() if preview else "",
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
    if (
        responsibility == "realisation"
        and not preview
        and kind == KIND_FEUILLE
        and "statut" in _table_columns(conn, "feuilles_terrain")
    ):
        conn.execute(
            "UPDATE feuilles_terrain SET statut = ? WHERE id = ? AND COALESCE(lifecycle_status, '') NOT IN ('Validé technique', 'Émis')",
            ("Terminé", int(row["id"])),
        )
    result = {
        "ok": True,
        "preview": preview,
        "persisted": not preview,
        "responsibility": responsibility,
        "signature": public_signature(signature),
        "message": "Acte de test enregistré. Il ne devient pas une signature officielle." if preview else "",
    }
    if responsibility == "redaction" and not preview:
        from app.services.essai_lifecycle import STATUS_A_VALIDER, complete_corrections_subject, set_preparing_status

        if status == "Correction demandée":
            submitted = complete_corrections_subject(
                conn,
                kind,
                subject_id,
                actor_email=_clean(actor_email).lower(),
                actor_label=profile["signature_display_name"],
                comment="",
            )
        else:
            submitted = set_preparing_status(
                conn,
                kind,
                subject_id,
                status=STATUS_A_VALIDER,
                actor_email=_clean(actor_email).lower(),
                actor_label=profile["signature_display_name"],
                comment="",
                action="submit",
            )
        result["status"] = submitted.get("status") or STATUS_A_VALIDER
        result["submitted"] = True
        ack = _clean(competence_ack)
        if ack:
            _insert_event(
                conn,
                kind=kind,
                subject_id=int(subject_id),
                event_type="competence_ack",
                from_status=status,
                to_status=result["status"],
                reason=ack,
                reason_codes=["competence"],
                actor_email=_clean(actor_email).lower(),
                actor_label=profile["signature_display_name"],
                previous_revision_id=row.get("current_immutable_revision_id"),
                new_revision_id=None,
                working_revision=working,
                details={"confirmed": True, "warnings": ack},
            )
    if responsibility == "validation" and not preview:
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


def remember_presentation_model(conn: Any, kind: str, subject_id: int, model: str) -> str:
    """Phase de comparaison : le modèle affiché ne modifie pas le contenu signé."""
    del conn, kind, subject_id
    chosen = normalize_presentation_model(model)
    if chosen not in {"actuel", "concept03", "concept04"}:
        raise HTTPException(status_code=400, detail="Modèle de rapport inconnu.")
    return chosen


def record_preview_circuit(
    conn: Any,
    kind: str,
    subject_id: int,
    *,
    session_email: str,
    preview_actor: str,
    action: str,
    requested_status: str = "",
) -> dict:
    """Trace un essai de circuit sans changer le statut ni créer de révision officielle."""
    row = load_subject(conn, kind, subject_id, for_update=True)
    status = lifecycle_status_from_row(kind, row) or STATUS_BROUILLON
    _insert_event(
        conn,
        kind=kind,
        subject_id=int(subject_id),
        event_type="preview_circuit",
        from_status=status,
        to_status=status,
        reason="Acte de prévisualisation",
        reason_codes=[],
        actor_email=_clean(session_email).lower(),
        actor_label=_clean(session_email).lower(),
        previous_revision_id=row.get("current_immutable_revision_id"),
        new_revision_id=None,
        working_revision=int(row.get("working_revision") or 1),
        details={
            "preview": True,
            "preview_actor": _clean(preview_actor).lower(),
            "action": _clean(action),
            "requested_status": _clean(requested_status),
        },
    )
    return {
        "ok": True,
        "preview": True,
        "persisted": False,
        "status": status,
        "action": _clean(action),
        "message": "Acte de test enregistré. Le circuit officiel et les signatures officielles restent inchangés.",
    }

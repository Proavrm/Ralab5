"""Décision opérationnelle : droit d'action, périmètre laboratoire, héritage."""
from __future__ import annotations

from fastapi import HTTPException

from app.repositories.laboratoires_repository import LaboratoiresRepository
from app.repositories.security_repository import SecurityRepository
from app.services.identification_codes import (
    IdentificationError,
    is_rst_rattachement,
    laboratory_codes,
    normalize_code,
)
from app.services.laboratoire_org_catalog import (
    org_region_for_lab,
    user_service_matches_lab,
)
from app.services.post_authorizations import (
    cell_allowed,
    cell_record,
    resolve_authorizations,
)

_SEC = SecurityRepository()


def resolve_user_authorizations(user_row) -> dict:
    email = str(user_row["email"] or "").strip().lower()
    overrides = [
        {
            "module_code": item["module_code"],
            "action_code": item["action_code"],
            "allowed": bool(item["allowed"]),
        }
        for item in _SEC.list_user_authorization_overrides(email)
    ]
    perimeter = _SEC.user_authorization_perimeter(email)
    return resolve_authorizations(
        user_row["employment_level_code"],
        email,
        overrides,
        _SEC.saved_post_authorizations(),
        user_lab_scope=perimeter.get("lab_scope_code") or None,
        user_lab_codes=perimeter.get("lab_codes"),
        user_action_scopes=perimeter.get("action_scopes") or None,
    )


def resolve_payload_authorizations(payload: dict) -> tuple[dict, dict]:
    email = str((payload or {}).get("sub") or "").strip().lower()
    user = _SEC.get_user_by_email(email) if email else None
    if user is None:
        raise HTTPException(status_code=401, detail="Compte introuvable.")
    actor = {
        "email": str(user["email"] or "").strip().lower(),
        "service_code": str(user["service_code"] or "").strip(),
        "employment_level_code": str(user["employment_level_code"] or "").strip(),
        "role_code": str(user["role_code"] or "").strip(),
    }
    return actor, resolve_user_authorizations(user)


def _lab_records():
    return [
        record
        for record in LaboratoiresRepository().list_all()
        if normalize_code(record.code)
    ]


def _known_labs() -> set[str]:
    return {normalize_code(record.code) for record in _lab_records()}


def _lab_region(labo_code: str) -> str:
    wanted = normalize_code(labo_code)
    for record in _lab_records():
        if normalize_code(record.code) == wanted:
            return normalize_code(record.region) or normalize_code(org_region_for_lab(wanted))
    return normalize_code(org_region_for_lab(wanted))


def authorized_labs_for_action(resolved: dict, actor: dict, module_code: str, action_code: str) -> set[str]:
    if not cell_allowed(resolved, module_code, action_code):
        return set()
    cell = cell_record(resolved, module_code, action_code) or {}
    scope = str(cell.get("lab_scope_code") or resolved.get("lab_scope_code") or "none")
    labs = _known_labs()
    if scope == "none":
        return set()
    if scope == "all_labs":
        return set(labs)
    service = normalize_code(actor.get("service_code"))
    if scope == "own_lab":
        return {service} if service in labs else set()
    selected = {normalize_code(code) for code in (resolved.get("lab_codes") or []) if normalize_code(code)}
    if selected:
        return selected & labs
    # Sans liste enregistrée, « laboratoires sélectionnés » reprend le
    # périmètre organisationnel déjà déclaré, sans élargir les droits.
    org_scope = str(resolved.get("scope_code") or "")
    if org_scope == "own_lab":
        return {service} if service in labs else set()
    matched = set()
    for lab in labs:
        if org_scope == "own_region":
            from app.services.laboratoire_org_catalog import is_org_region_code

            region = service if is_org_region_code(service) else (_lab_region(service) or org_region_for_lab(service))
            if region and _lab_region(lab) == normalize_code(region):
                matched.add(lab)
        elif user_service_matches_lab(service, lab):
            matched.add(lab)
    return matched


def lab_in_perimeter(resolved: dict, actor: dict, module_code: str, action_code: str, labo_code: str) -> bool:
    lab = normalize_code(labo_code)
    if not lab or is_rst_rattachement(lab):
        return False
    return lab in authorized_labs_for_action(resolved, actor, module_code, action_code)


def require_operational_action(
    payload: dict,
    action_code: str,
    *,
    module_code: str = "laboratoire",
    labo_code: str | None = None,
) -> dict:
    actor, resolved = resolve_payload_authorizations(payload)
    if not cell_allowed(resolved, module_code, action_code):
        raise HTTPException(
            status_code=403,
            detail="Cette action n'est pas ouverte pour votre poste.",
        )
    if labo_code:
        if is_rst_rattachement(labo_code) or normalize_code(labo_code) not in _known_labs():
            raise HTTPException(
                status_code=403,
                detail="Le laboratoire d'exécution n'est pas autorisé.",
            )
        if not lab_in_perimeter(resolved, actor, module_code, action_code, labo_code):
            raise HTTPException(
                status_code=403,
                detail="Ce laboratoire est hors du périmètre autorisé.",
            )
    actor["authorizations"] = resolved
    return actor


def filter_rows_by_lab(payload: dict, rows: list, lab_key: str = "labo_code", action_code: str = "view") -> list:
    actor, resolved = resolve_payload_authorizations(payload)
    allowed = authorized_labs_for_action(resolved, actor, "laboratoire", action_code)
    filtered = []
    for row in rows:
        lab = ""
        if isinstance(row, dict):
            lab = normalize_code(row.get(lab_key))
        else:
            try:
                lab = normalize_code(row[lab_key])
            except Exception:
                lab = ""
        if not lab or lab in allowed:
            filtered.append(row)
    return filtered


def resolve_executing_laboratory(
    conn,
    user: dict,
    requested_lab: object = None,
    *,
    inherited_lab: object = None,
    demande_lab: object = None,
    action_code: str = "intervention_create",
) -> str:
    """Laboratoire d'exécution. Une relation déjà définie prime sur le client."""
    labs = laboratory_codes(conn)
    inherited = normalize_code(inherited_lab)
    demande = normalize_code(demande_lab)
    requested = normalize_code(requested_lab)

    chosen = ""
    if inherited and inherited in labs and not is_rst_rattachement(inherited):
        chosen = inherited
    elif demande and demande in labs and not is_rst_rattachement(demande):
        chosen = demande
    elif requested:
        chosen = requested

    email = str(user.get("email") or "").strip().lower()
    actor_row = _SEC.get_user_by_email(email) if email else None
    if actor_row is None:
        # Sans compte résolu, seul un service déjà laboratoire peut créer.
        # Un code demandé hors de ce laboratoire est refusé.
        service = normalize_code(user.get("service_code") or user.get("service"))
        if service not in labs:
            raise IdentificationError("Laboratoire créateur introuvable pour cette personne.")
        if chosen and chosen != service:
            raise IdentificationError("Laboratoire d'exécution hors rattachement.")
        if inherited and inherited != service:
            raise IdentificationError("Laboratoire d'exécution hors rattachement.")
        return service

    actor, resolved = resolve_payload_authorizations({"sub": actor_row["email"]})
    if not cell_allowed(resolved, "laboratoire", action_code) and not cell_allowed(resolved, "laboratoire", "create"):
        raise HTTPException(status_code=403, detail="Cette action n'est pas ouverte pour votre poste.")

    allowed = authorized_labs_for_action(resolved, actor, "laboratoire", action_code)
    if not allowed:
        allowed = authorized_labs_for_action(resolved, actor, "laboratoire", "create")

    if chosen:
        if is_rst_rattachement(chosen) or chosen not in labs:
            raise IdentificationError("RSTARS n'est pas un laboratoire d'exécution.")
        if chosen not in allowed:
            raise HTTPException(status_code=403, detail="Ce laboratoire est hors du périmètre autorisé.")
        return chosen

    if len(allowed) == 1:
        return next(iter(allowed))
    service = normalize_code(actor.get("service_code"))
    if service in allowed:
        return service
    raise IdentificationError("Laboratoire d'exécution à choisir parmi les laboratoires autorisés.")

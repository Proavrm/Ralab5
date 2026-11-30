"""Actes de signature communs. Les images figées ne sont pas relues depuis le profil."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from app.services.laboratoire_org_catalog import (
    is_org_region_code,
    normalize_labo_code,
    normalize_org_code,
    org_region_for_lab,
    user_service_matches_lab,
)

RESPONSIBILITIES = ("realisation", "redaction", "validation")
EVENT_BY_RESPONSIBILITY = {
    "realisation": "signature_realisation",
    "redaction": "signature_redaction",
    "validation": "signature_validation",
}
DECLARATIONS = {
    "realisation": "Je confirme avoir réalisé les mesures et observations enregistrées.",
    "redaction": "Je confirme la rédaction du rapport finalisé.",
    "validation": "Je valide l'intégralité du rapport, pages d'implantation comprises.",
}


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _meta(payload: dict) -> dict:
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    return meta


def content_hashes(payload: dict | None) -> dict[str, str]:
    source = payload if isinstance(payload, dict) else {}
    meta = _meta(source)
    preparation = source.get("preparation") if isinstance(source.get("preparation"), dict) else {}
    technical = {
        "points_rows": source.get("points_rows") or [],
        "constats": source.get("constats") or meta.get("constats") or [],
        "observations": meta.get("observations") or "",
        "operateurs": meta.get("operateurs") or meta.get("operateur") or "",
        "date_essai": meta.get("date_essai") or "",
        "equipement": meta.get("equipement_utilise") or source.get("equipment") or [],
    }
    documentary = {
        "conclusion": meta.get("conclusion_courte") or meta.get("conclusion") or "",
        "commentaires": meta.get("commentaires") or "",
        "presentation_model": source.get("presentation_model") or meta.get("presentation_model") or "",
        "redacteur_email": _redacteur_email(source),
    }
    implantation = {
        "plans": source.get("implantation_pages") or preparation.get("plans") or preparation.get("plan_uid") or "",
    }
    return {
        "technical": _digest(technical),
        "documentary": _digest(documentary),
        "implantation": _digest(implantation),
        "document": _digest({"technical": technical, "documentary": documentary, "implantation": implantation}),
    }


def _redacteur_email(payload: dict) -> str:
    redacteur = payload.get("redacteur")
    if isinstance(redacteur, dict):
        return str(redacteur.get("email") or "").strip().lower()
    meta = _meta(payload)
    return str(meta.get("redacteur_email") or "").strip().lower()


def invalidated_responsibilities(previous: dict | None, current: dict | None) -> set[str]:
    before = previous or {}
    after = current or {}
    if not before:
        return set()
    if before.get("technical") != after.get("technical"):
        return set(RESPONSIBILITIES)
    if before.get("documentary") != after.get("documentary") or before.get("implantation") != after.get("implantation"):
        return {"redaction", "validation"}
    if before.get("document") != after.get("document"):
        return {"redaction", "validation"}
    return set()


def signature_applies(record: dict, hashes: dict) -> bool:
    responsibility = str(record.get("responsibility") or "")
    signed = record.get("hashes") if isinstance(record.get("hashes"), dict) else {}
    if responsibility == "realisation":
        return signed.get("technical") == hashes.get("technical")
    if responsibility == "redaction":
        return signed.get("technical") == hashes.get("technical") and signed.get("documentary") == hashes.get("documentary") and signed.get("implantation") == hashes.get("implantation")
    if responsibility == "validation":
        return signed.get("document") == hashes.get("document")
    return False


def public_signature(record: dict) -> dict:
    return {
        "responsibility": record.get("responsibility") or "",
        "email": record.get("email") or "",
        "signature_display_name": record.get("signature_display_name") or "",
        "signature_role_title": record.get("signature_role_title") or "",
        "signed_at": record.get("signed_at") or "",
        "signature_image_data": record.get("signature_image_data") or "",
        "signature_scale_percent": record.get("signature_scale_percent") or 100,
        "signature_offset_x": record.get("signature_offset_x") or 0,
        "signature_offset_y": record.get("signature_offset_y") or 0,
        "content_sha256": (record.get("hashes") or {}).get("document") or "",
        "event_id": record.get("event_id"),
    }


def official_operator_emails(payload: dict | None) -> set[str]:
    """Opérateurs réels déjà identifiés. Un nom historique ou un externe ne devient pas un compte."""
    source = payload if isinstance(payload, dict) else {}
    meta = source.get("meta") if isinstance(source.get("meta"), dict) else {}
    rows: list[Any] = []
    for candidate in (meta.get("operateur_identites"), source.get("operateur_identites")):
        if isinstance(candidate, list):
            rows.extend(candidate)
    emails: set[str] = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        email = str(item.get("email") or "").strip().lower()
        origin = str(item.get("source") or "").strip().lower()
        if origin == "externe" or not email:
            continue
        if origin in {"", "officiel"}:
            emails.add(email)
    return emails


def missing_prior_signature(responsibility: str, applicable: dict | None, redacteur_email: str = "") -> str:
    """Ordre du circuit officiel. Une liste vide signifie que l'acte peut être signé."""
    current = applicable if isinstance(applicable, dict) else {}
    if responsibility == "redaction" and not current.get("realisation"):
        return "La signature de rédaction exige au moins une signature de réalisation applicable."
    if responsibility == "validation":
        if not current.get("realisation"):
            return "La validation exige une signature de réalisation applicable."
        expected = str(redacteur_email or "").strip().lower()
        if not expected:
            return "Désignez d'abord le rédacteur."
        signed = current.get("redaction") or []
        if not any(str(item.get("email") or "").strip().lower() == expected for item in signed):
            return "La validation exige la signature applicable du rédacteur désigné."
    return ""


def reset_matches_proxy_identity(*, auth_mode: str, proxy_identity: str, email: str) -> bool:
    """Le mode proxy relit l'identité déjà fournie. Les autres modes n'ont pas de second secret."""
    if str(auth_mode or "").strip().lower() != "proxy":
        return True
    return str(proxy_identity or "").strip().lower() == str(email or "").strip().lower()


def applicable_signatures(records: list[dict], hashes: dict, *, preview: bool = False) -> dict[str, list[dict]]:
    grouped = {key: [] for key in RESPONSIBILITIES}
    seen = set()
    for record in records:
        if bool(record.get("preview")) != preview:
            continue
        if not signature_applies(record, hashes):
            continue
        identity = (record.get("responsibility"), str(record.get("email") or "").lower())
        if identity in seen:
            continue
        seen.add(identity)
        responsibility = str(record.get("responsibility") or "")
        if responsibility in grouped:
            grouped[responsibility].append(public_signature(record))
    return grouped


def signer_in_scope(scope_code: str, service_code: str, lab_code: str, *, full_control: bool = False) -> bool:
    if full_control or scope_code == "all_regions":
        return True
    lab = normalize_labo_code(lab_code)
    service = normalize_org_code(service_code)
    if not lab or not service:
        return False
    if scope_code == "own_region":
        user_region = service if is_org_region_code(service) else org_region_for_lab(service)
        return bool(user_region) and normalize_org_code(user_region) == normalize_org_code(org_region_for_lab(lab))
    if scope_code == "own_labs":
        return user_service_matches_lab(service, lab)
    if scope_code == "own_lab":
        return normalize_labo_code(service) == lab
    return False

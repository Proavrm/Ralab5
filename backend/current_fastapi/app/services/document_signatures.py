"""Actes de signature communs. Les images figées ne sont pas relues depuis le profil."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from app.services.point_metier import identity_token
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
    "redaction": (
        "Je confirme avoir vérifié les données, les résultats et les conclusions "
        "du présent rapport et en assume la responsabilité en qualité de rédacteur."
    ),
    "redaction_correction": (
        "Je confirme avoir effectué les corrections demandées et vérifié l'ensemble "
        "des informations et résultats présentés dans le rapport. Cette opération "
        "engage ma responsabilité en qualité de rédacteur."
    ),
    "redaction_revision": (
        "Je confirme avoir révisé les données, les résultats et les conclusions "
        "du présent rapport et en assume la responsabilité en qualité de réviseur."
    ),
    "validation": "Je valide l'intégralité du rapport, pages d'implantation comprises.",
}


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


_GRAPHIC_KEYS = (
    "symbole", "couleur", "etat", "remplissage", "couleur_contour", "couleur_remplissage",
    "couleur_texte", "taille", "epaisseur", "rotation", "libelle_visible", "taille_texte",
    "position_libelle", "decalage_libelle", "rotation_texte", "taille_rapport",
    "epaisseur_rapport", "taille_texte_rapport", "decalage_libelle_rapport",
)


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _whole(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _measure(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return round(number, 4)


def _ignored_key(key: str) -> bool:
    token = str(key or "").strip().lower()
    if "zoom" in token:
        return True
    return token in {
        "prepared_at", "created_at", "updated_at", "saved_at", "horodatage",
        "created_by", "updated_by", "write_version", "figee",
    }


def _stable(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): _stable(value[key])
            for key in sorted(value, key=lambda item: str(item))
            if not _ignored_key(str(key))
        }
    if isinstance(value, list):
        return [_stable(item) for item in value]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return _measure(value)
    if isinstance(value, str):
        return value.strip()
    return _text(value)


def _mapping(source: Any) -> dict:
    return _stable(source) if isinstance(source, dict) else {}


def _annotations(value: Any) -> list:
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if not isinstance(value, list):
        return []
    items = []
    for item in value:
        if isinstance(item, dict):
            kept = _mapping(item)
            if kept:
                items.append(kept)
        else:
            text = _text(item)
            if text:
                items.append(text)
    return items


def _point_document(point: dict) -> dict:
    association = point.get("association") if isinstance(point.get("association"), dict) else {}
    coordinates = point.get("coordonnees") if isinstance(point.get("coordonnees"), dict) else point
    representation = point.get("representation") if isinstance(point.get("representation"), dict) else point
    identification = point.get("identification") or point.get("identification_permanente") or ""
    graphic = {key: representation.get(key) for key in _GRAPHIC_KEYS if key in representation}
    if "couleur" in graphic:
        graphic["couleur"] = _text(graphic["couleur"]).lower()
    if "symbole" in graphic:
        graphic["symbole"] = _text(graphic["symbole"]).lower()
    for key, value in list(graphic.items()):
        if key in {"remplissage", "libelle_visible"}:
            graphic[key] = None if value is None else bool(value)
        elif isinstance(value, bool) or value is None:
            graphic[key] = value
        elif isinstance(value, (int, float)):
            graphic[key] = _measure(value)
        elif isinstance(value, str):
            graphic[key] = value.strip()
    return {
        "association": {
            "point_id": _whole(association.get("point_id", point.get("point_id", point.get("id")))),
            "ligne": _text(association.get("ligne", point.get("ligne"))),
        },
        "identification_permanente": identity_token(identification),
        "coordonnees": {"x": _measure(coordinates.get("x")), "y": _measure(coordinates.get("y"))},
        "representation": {**graphic, "libelle": _text(identification)},
        "annotations": _annotations(point.get("annotations", representation.get("annotations"))),
    }


def _view_document(view: dict, index: int) -> dict:
    points = [
        _point_document(point)
        for point in (view.get("points") or [])
        if isinstance(point, dict)
    ]
    points.sort(key=_canonical)
    reserved = {"ordre", "orientation", "cadrage", "legende", "points", "annotations"}
    composition = _mapping({key: value for key, value in view.items() if key not in reserved})
    return {
        "ordre": int(view.get("ordre") or index + 1),
        "orientation": _text(view.get("orientation")),
        "cadrage": _mapping(view.get("cadrage")),
        "legende": _mapping(view.get("legende")),
        "composition": composition,
        "points": points,
    }


def canonical_restitution(document: Any) -> dict | None:
    """Document préparé destiné au rapport. L'horodatage et le zoom de consultation n'y entrent pas."""
    if not isinstance(document, dict):
        return None
    views = document.get("vues")
    if not isinstance(views, list) or not views:
        return None
    publication = document.get("publication") if isinstance(document.get("publication"), dict) else {}
    normalized = [_view_document(view, index) for index, view in enumerate(views) if isinstance(view, dict)]
    if not normalized:
        return None
    normalized.sort(key=lambda item: (item["ordre"], item["orientation"], _canonical(item)))
    return {
        "publication": {
            "representation_id": _whole(publication.get("representation_id")),
            "revision_id": _whole(publication.get("revision_id")),
        },
        "vues": normalized,
    }


def restitution_from_records(*, representation_id: Any, revision_id: Any, records: list, orientation: str = "", cadrage: Any = None, legende: Any = None, composition: Any = None) -> dict | None:
    points = []
    for record in records:
        if not isinstance(record, dict):
            continue
        points.append({
            "point_id": record.get("point_id", record.get("id")),
            "identification": record.get("identification") or "",
            "x": record.get("x"),
            "y": record.get("y"),
            "annotations": record.get("annotations") or [],
            **{key: record.get(key) for key in _GRAPHIC_KEYS if key in record},
        })
    view = {
        "ordre": 1,
        "orientation": orientation,
        "cadrage": cadrage or {},
        "legende": legende or {},
        "points": points,
    }
    if isinstance(composition, dict):
        view.update(composition)
    return canonical_restitution({
        "publication": {"representation_id": representation_id, "revision_id": revision_id},
        "vues": [view],
    })


def _localisation(document: dict) -> list:
    rows = []
    for view in document["vues"]:
        for point in view["points"]:
            rows.append({
                "ordre": view["ordre"],
                "association": point["association"],
                "identification_permanente": point["identification_permanente"],
                "coordonnees": point["coordonnees"],
            })
    return rows


def merge_prepared_restitution(payload: dict | None, previous: Any, prepared: Any) -> dict:
    """N'écrit la restitution préparée que si son contenu documentaire change."""
    source = payload if isinstance(payload, dict) else {}
    before = canonical_restitution(previous)
    after = canonical_restitution(prepared)
    if before == after:
        return source
    current = canonical_restitution(source.get("implantation_documentaire"))
    if current == after:
        return source
    updated = dict(source)
    updated["implantation_documentaire"] = after
    return updated


def retain_prepared_restitution(previous: Any, incoming: Any) -> Any:
    """Une sauvegarde de la feuille ne retire pas la restitution préparée qu'elle ignore."""
    if not isinstance(incoming, dict):
        return incoming
    if not isinstance(previous, dict):
        return incoming
    if "implantation_documentaire" in incoming:
        return incoming
    retained = previous.get("implantation_documentaire")
    if not isinstance(retained, dict):
        return incoming
    kept = dict(incoming)
    kept["implantation_documentaire"] = retained
    return kept


RESTITUTION_PUBLICATION_OBSOLETE = (
    "La restitution préparée ne correspond plus à la publication sélectionnée. "
    "Préparez-la à nouveau avant la validation technique."
)
RESTITUTION_POINTS_OBSOLETE = (
    "La restitution préparée ne correspond plus aux points ou aux associations. "
    "Préparez-la à nouveau avant la validation technique."
)
RESTITUTION_PUBLICATION_CLOSED = (
    "La restitution ne peut pas être figée : la publication sélectionnée n'est plus ouvrable."
)


def restitution_obsolete_detail(
    *,
    absent: bool = False,
    selection_differs: bool = False,
    points_differ: bool = False,
    publication_closed: bool = False,
    missing_layers: list | None = None,
) -> str | None:
    if absent:
        return None
    if selection_differs:
        return RESTITUTION_PUBLICATION_OBSOLETE
    if points_differ:
        return RESTITUTION_POINTS_OBSOLETE
    if publication_closed:
        return RESTITUTION_PUBLICATION_CLOSED
    names = [str(item) for item in (missing_layers or []) if str(item).strip()]
    if names:
        return "La restitution ne peut pas être figée : le fond graphique n'est plus disponible (" + ", ".join(names) + ")."
    return None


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
    plans = source.get("implantation_pages") or preparation.get("plans") or preparation.get("plan_uid") or ""
    restitution = canonical_restitution(source.get("implantation_documentaire"))
    implantation = {"plans": plans} if restitution is None else {"plans": plans, "restitution": restitution}
    return {
        "technical": _digest(technical),
        "documentary": _digest(documentary),
        "implantation": _digest(implantation),
        "localisation": "" if restitution is None else _digest(_localisation(restitution)),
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
    signed_location = str(before.get("localisation") or "")
    current_location = str(after.get("localisation") or "")
    if signed_location and current_location and signed_location != current_location:
        return set(RESPONSIBILITIES)
    if before.get("documentary") != after.get("documentary") or before.get("implantation") != after.get("implantation"):
        return {"redaction", "validation"}
    if before.get("document") != after.get("document"):
        return {"redaction", "validation"}
    return set()


def signature_applies(record: dict, hashes: dict, *, preserve_realisation: bool = False) -> bool:
    responsibility = str(record.get("responsibility") or "")
    signed = record.get("hashes") if isinstance(record.get("hashes"), dict) else {}
    if responsibility == "realisation":
        if preserve_realisation:
            return True
        if signed.get("technical") != hashes.get("technical"):
            return False
        signed_location = str(signed.get("localisation") or "")
        current_location = str(hashes.get("localisation") or "")
        if signed_location and current_location and signed_location != current_location:
            return False
        return True
    if responsibility == "redaction":
        return signed.get("technical") == hashes.get("technical") and signed.get("documentary") == hashes.get("documentary") and signed.get("implantation") == hashes.get("implantation")
    if responsibility == "validation":
        return signed.get("document") == hashes.get("document")
    return False


def public_signature(record: dict) -> dict:
    return {
        "responsibility": record.get("responsibility") or "",
        "role": record.get("role") or record.get("responsibility") or "",
        "declaration": record.get("declaration") or "",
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


def redaction_is_invalidated(record: dict, invalid_before: str = "") -> bool:
    if str(record.get("responsibility") or "") != "redaction":
        return False
    cutoff = str(invalid_before or "").strip()
    signed_at = str(record.get("signed_at") or "").strip()
    return bool(cutoff and signed_at and signed_at <= cutoff)


def applicable_signatures(
    records: list[dict],
    hashes: dict,
    *,
    preview: bool = False,
    preserve_realisation: bool = False,
    redaction_invalid_before: str = "",
) -> dict[str, list[dict]]:
    grouped = {key: [] for key in RESPONSIBILITIES}
    seen = set()
    for record in records:
        if bool(record.get("preview")) != preview:
            continue
        if redaction_is_invalidated(record, redaction_invalid_before):
            continue
        if not signature_applies(record, hashes, preserve_realisation=preserve_realisation):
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

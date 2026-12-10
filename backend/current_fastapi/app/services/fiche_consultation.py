"""Consultation commune des fiches d'essai, laboratoire et terrain.

Le code de méthode choisit la présentation. L'objet ouvert est toujours
``essai:{id}`` ou ``feuille:{id}``. Une feuille SC ou SO est une coupe.
Les autres feuilles sont des essais de terrain. Les lignes de
``resultats_json`` (``points_rows``, sinon ``points``) sont des points de
mesure. ``points_terrain`` reste les points d'implantation ou de sondage.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from app.core.essai_reference import build_essai_reference_from_row
from app.services.terrain_preparation import count_pmt_realized, pmt_plan_from_payload

COUPE_METHOD_CODES = frozenset({"SC", "SO"})


def parse_payload(raw: Any) -> dict:
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def measurement_rows(payload: Any) -> Optional[list]:
    """Collection de mesures déjà enregistrée, sans recalcul.

    Une seule collection est retenue, dans cet ordre : ``points_rows``,
    ``points``, puis ``rows`` lorsque ses éléments sont des objets.
    """
    if not isinstance(payload, dict):
        return None
    for key in ("points_rows", "points", "rows"):
        value = payload.get(key)
        if not isinstance(value, list):
            continue
        if key == "rows" and any(not isinstance(item, dict) for item in value):
            continue
        return value
    return None


def method_role(code: Any) -> str:
    normalized = str(code or "").strip().upper()
    if normalized in COUPE_METHOD_CODES:
        return "coupe"
    return "essai"


def _readable_result(value: Any) -> Optional[str]:
    if isinstance(value, (dict, list)):
        return None
    text = str(value or "").strip()
    if not text:
        return None
    if text[:1] in "{[":
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return _display_number(value)
        if isinstance(parsed, (dict, list)):
            return None
    return _display_number(value)


def stored_synthese(principal: Any, label: Any, unit: Any, payload: Any) -> Optional[str]:
    readable = _readable_result(principal)
    if readable:
        bits = []
        if str(label or "").strip():
            bits.append(str(label).strip())
        bits.append(readable)
        if str(unit or "").strip():
            bits.append(str(unit).strip())
        return " ".join(bits)
    sources = _stored_result_sources(payload)
    parts = []
    seen = set()
    for source in sources:
        for key, readable, result_unit in LABELED_STORED_RESULTS:
            if key in seen or key not in source:
                continue
            value = source.get(key)
            if value is None or str(value).strip() == "" or value == 0:
                continue
            seen.add(key)
            parts.append(f"{readable} {_display_number(value)} {result_unit}".strip())
    return " · ".join(parts) if parts else None


LABELED_STORED_RESULTS = (
    ("profondeur_macrotexture_generale_mm", "Profondeur moyenne", "mm"),
    ("profondeur_moyenne_historique_mm", "Profondeur moyenne historique", "mm"),
    ("profondeur_moyenne_mm", "Profondeur moyenne", "mm"),
    ("w_moyen", "Teneur en eau moyenne", "%"),
)


def _display_number(value: Any) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        text = f"{value:.4f}".rstrip("0").rstrip(".")
        return text.replace(".", ",")
    return str(value).strip()


def _stored_result_sources(payload: Any) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    sources = []
    resume = payload.get("resume")
    if isinstance(resume, dict):
        sources.append(resume)
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    provenance = meta.get("provenance") if isinstance(meta.get("provenance"), dict) else {}
    stats = provenance.get("statistiques_historiques")
    if isinstance(stats, dict) and stats.get("profondeur_moyenne_mm") not in (None, ""):
        sources.append({"profondeur_moyenne_historique_mm": stats.get("profondeur_moyenne_mm")})
    return sources


def _date_only(value: Any) -> str:
    text = str(value or "").strip()
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return text[:10]
    return ""


def _first_date(*values: Any) -> str:
    for value in values:
        found = _date_only(value)
        if found:
            return found
    return ""


def _as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def recorded_fiche_dates(data: dict, payload: Any) -> dict:
    """Dates prévues et réalisées déjà enregistrées.

    La programmation explicite vient de la préparation. Sans elle, la date
    réelle sert à l'affichage, sans écrire de préparation. Une fin identique
    au début ne crée pas de période.
    """
    record = _as_dict(payload)
    preparation = _as_dict(record.get("preparation"))
    meta = _as_dict(record.get("meta"))
    header = _as_dict(record.get("header"))
    planned = _date_only(preparation.get("date_prevue"))
    planned_end = _date_only(preparation.get("date_fin_prevue"))
    heure_debut = str(preparation.get("heure_debut") or "").strip()
    heure_fin = str(preparation.get("heure_fin") or "").strip()
    explicit = bool(planned or planned_end or heure_debut or heure_fin)
    if planned_end == planned:
        planned_end = ""
    heritage = meta.get("valeurs_heritees") if isinstance(meta.get("valeurs_heritees"), list) else []
    own_date = "" if "date_essai" in heritage else meta.get("date_essai")
    realized = _first_date(
        own_date,
        record.get("date_essai"),
        header.get("test_date"),
        header.get("date_essai"),
        data.get("date_debut"),
        meta.get("date_debut"),
        record.get("date_debut"),
    )
    realized_end = _first_date(
        data.get("date_fin"),
        meta.get("date_fin"),
        record.get("date_fin"),
        header.get("date_fin"),
    )
    if not realized and not explicit:
        realized = _date_only(data.get("date_feuille"))
    if realized_end == realized:
        realized_end = ""
    return {
        "date_prevue": planned,
        "date_fin_prevue": planned_end,
        "heure_debut_prevue": heure_debut,
        "heure_fin_prevue": heure_fin,
        "programmation_explicite": explicit,
        "date_realisee": realized,
        "date_realisee_fin": realized_end,
        "created_at": str(data.get("created_at") or "").strip(),
        "updated_at": str(data.get("updated_at") or "").strip(),
    }


def present_terrain_feuille(data: dict) -> dict:
    payload = parse_payload(data.get("resultats_json"))
    rows = measurement_rows(payload)
    code = str(data.get("code_feuille") or data.get("code") or "").strip().upper()
    presented = {key: value for key, value in data.items() if key != "resultats_json"}
    uid = int(data["uid"])
    if code == "PMT":
        mesures_count = count_pmt_realized(rows) if rows is not None else None
        prevu_count, _pmt_planned = pmt_plan_from_payload(payload)
    else:
        mesures_count = len(rows) if rows is not None else None
        prevu_count = None
    selection = _surface_selection(payload) if code == "PMT" else None
    presented.update({
        "uid": uid,
        "identity": f"feuille:{uid}",
        "subject_kind": "feuille",
        "objet": method_role(code),
        "code": code,
        "code_feuille": code,
        "designation": str(data.get("label") or data.get("designation") or "").strip(),
        "chrono": str(data.get("reference") or "").strip(),
        "date_essai": str(data.get("date_feuille") or data.get("date_essai") or "").strip(),
        "prevu_count": prevu_count,
        "representation_id": None if selection is None else selection["representation_id"],
        "revision_id": None if selection is None else selection["revision_id"],
        **recorded_fiche_dates(data, payload),
        "technicien": str(data.get("operateur") or data.get("technicien") or "").strip(),
        "mesures_count": mesures_count,
        "synthese": stored_synthese(
            data.get("resultat_principal"),
            data.get("resultat_label"),
            data.get("resultat_unite"),
            payload,
        ),
    })
    return presented


def present_laboratoire_essai(data: dict) -> dict:
    payload = parse_payload(data.get("resultats"))
    rows = measurement_rows(payload)
    code = str(data.get("essai_code") or data.get("code_essai") or data.get("code") or "").strip().upper()
    presented = {key: value for key, value in data.items() if key != "resultats"}
    uid = int(data["uid"])
    date_essai = str(data.get("date_debut") or data.get("date_fin") or data.get("date_essai") or "").strip()
    chrono = build_essai_reference_from_row({**data, "uid": uid, "essai_code": code})
    presented.update({
        "uid": uid,
        "identity": f"essai:{uid}",
        "subject_kind": "essai",
        "objet": "essai",
        "code": code,
        "essai_code": code,
        "code_essai": code,
        "designation": str(data.get("type_essai") or data.get("designation") or "").strip(),
        "chrono": chrono,
        "reference": chrono,
        "date_essai": date_essai,
        **recorded_fiche_dates(data, payload),
        "technicien": str(data.get("operateur") or data.get("technicien") or "").strip(),
        "mesures_count": len(rows) if rows is not None else None,
        "synthese": stored_synthese(
            data.get("resultat_principal"),
            data.get("resultat_label"),
            data.get("resultat_unite"),
            payload,
        ),
        "source_label": str(data.get("source_label") or "").strip(),
    })
    return presented


def _surface_selection(payload: dict) -> dict | None:
    preparation = payload.get("preparation") if isinstance(payload.get("preparation"), dict) else {}
    surfaces = preparation.get("surfaces")
    if not isinstance(surfaces, list):
        return None
    for surface in surfaces:
        if not isinstance(surface, dict):
            continue
        try:
            representation_id = int(surface.get("representation_id") or 0)
            revision_id = int(surface.get("revision_id") or 0)
        except (TypeError, ValueError):
            continue
        if representation_id > 0 and revision_id > 0:
            return {"representation_id": representation_id, "revision_id": revision_id}
    return None


def intervention_counters(
    feuilles: list[dict],
    essais: list[dict],
    points_terrain: list[dict],
    couches: list[dict],
    prelevements: list[dict],
    echantillons: list[dict],
    implantation: dict | None = None,
) -> dict:
    essai_count = 0
    coupe_count = 0
    mesures = 0
    for feuille in feuilles:
        role = feuille.get("objet") or method_role(feuille.get("code_feuille") or feuille.get("code"))
        if role == "coupe":
            coupe_count += 1
        else:
            essai_count += 1
        count = feuille.get("mesures_count")
        if isinstance(count, int):
            mesures += count
    essai_count += len(essais)
    for essai in essais:
        count = essai.get("mesures_count")
        if isinstance(count, int):
            mesures += count
    prevus = 0
    for feuille in feuilles:
        planned = feuille.get("prevu_count")
        if isinstance(planned, int):
            prevus += planned
    implanted = len(points_terrain) if implantation is None else int(implantation.get("metier") or 0)
    result = {
        "essais": essai_count,
        "coupes": coupe_count,
        "points_mesure": mesures,
        "points_implantation": implanted,
        "couches": len(couches),
        "prelevements": len(prelevements),
        "echantillons": len(echantillons),
    }
    if implantation is not None:
        result["points_mesure_prevus"] = prevus
        result["points_mesure_renseignes"] = mesures
        result["points_metier_implantes"] = implanted
        result["implantations_libres"] = int(implantation.get("libres") or 0)
    return result

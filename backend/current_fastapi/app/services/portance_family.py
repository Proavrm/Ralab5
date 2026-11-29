"""Famille Portance et déformabilité des plates-formes.

Trois essais indépendants. Aucune conversion entre EV2, module Dynaplaque et Kw.
La version portance-descriptif-1 ne contient que des statistiques descriptives.
"""
from __future__ import annotations

import json

FAMILY = "Portance et déformabilité des plates-formes"
CALCUL_VERSION = "portance-descriptif-1"

METHODS: tuple[dict[str, str], ...] = (
    {
        "code": "PL",
        "label": "Plaque statique",
        "type_essai": "Essai à la plaque statique",
        "norme": "NF P 94-117-1",
        "grandeur": "ev2",
        "grandeur_label": "EV2",
        "unite": "MPa",
        "feuille": "/modeles/pl",
        "rapport": "/rapports/pl/view",
        "equipment_role": "plaque_statique",
    },
    {
        "code": "PLD",
        "label": "Dynaplaque",
        "type_essai": "Essai à la Dynaplaque",
        "norme": "NF P 94-117-2",
        "grandeur": "module_dynaplaque",
        "grandeur_label": "Module Dynaplaque",
        "unite": "MPa",
        "feuille": "/modeles/pld",
        "rapport": "/rapports/pld/view",
        "equipment_role": "plaque_dynamique",
    },
    {
        "code": "WES",
        "label": "Westergaard",
        "type_essai": "Essai Westergaard",
        "norme": "NF P 94-117-3",
        "grandeur": "kw",
        "grandeur_label": "Kw",
        "unite": "MPa/m",
        "feuille": "/modeles/wes",
        "rapport": "/rapports/wes/view",
        "equipment_role": "westergaard",
    },
)

BY_CODE = {item["code"]: item for item in METHODS}


def method(code: str) -> dict[str, str] | None:
    return BY_CODE.get(str(code or "").strip().upper())


POINT_STATUTS = ("previsionnel", "execute", "supplementaire", "deplace", "non_realise")


def _text(value: object) -> str:
    return str(value or "").strip()


def _object(value: object) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            loaded = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return loaded if isinstance(loaded, dict) else {}
    return {}


def normalize_point_statut(value: object) -> str:
    token = _text(value).lower().replace("é", "e").replace("è", "e")
    aliases = {
        "previsionnel": "previsionnel",
        "execute": "execute",
        "supplementaire": "supplementaire",
        "deplace": "deplace",
        "non realise": "non_realise",
        "non_realise": "non_realise",
    }
    return aliases.get(token, "previsionnel")


def preparation_document(source: dict | None, code: str) -> dict | None:
    """Copie figée des informations déjà saisies. Aucun seuil n'est inventé."""
    normalized = _text(code).upper()
    if normalized not in BY_CODE:
        return None
    record = source if isinstance(source, dict) else {}
    observations = _object(record.get("observations"))
    preparation = _object(observations.get("portance_preparation"))
    criteres = preparation.get("criteres") if isinstance(preparation.get("criteres"), dict) else {}
    method_criteria = criteres.get(normalized) if isinstance(criteres.get(normalized), dict) else {}
    zones: list[dict] = []
    for index, item in enumerate(preparation.get("zones") or []):
        if not isinstance(item, dict):
            continue
        method_code = _text(item.get("methode")).upper()
        if method_code != normalized:
            continue
        points = []
        for point_index, point in enumerate(item.get("points") or []):
            if not isinstance(point, dict):
                continue
            points.append({
                "id": _text(point.get("id")) or f"p{index + 1}-{point_index + 1}",
                "code": _text(point.get("code")) or str(point_index + 1),
                "statut": normalize_point_statut(point.get("statut")),
            })
        zones.append({
            "id": _text(item.get("id")) or f"z{index + 1}",
            "identification": _text(item.get("identification")),
            "partie_ouvrage": _text(item.get("partie_ouvrage")),
            "couche": _text(item.get("couche")),
            "nature_materiau": _text(item.get("nature_materiau")),
            "epaisseur": _text(item.get("epaisseur")),
            "methode": method_code or normalized,
            "objectif": _text(item.get("objectif")),
            "rapport_ev2_ev1_max": _text(item.get("rapport_ev2_ev1_max")),
            "critere_reference": _text(item.get("critere_reference")),
            "frequence": _text(item.get("frequence")),
            "nb_points_prevus": _text(item.get("nb_points_prevus")),
            "plan_uid": _text(item.get("plan_uid")),
            "plan_reference": _text(item.get("plan_reference")),
            "observations": _text(item.get("observations")),
            "points": points,
        })
    equipment = preparation.get("equipements_prevus") if isinstance(preparation.get("equipements_prevus"), dict) else {}
    planned = equipment.get(normalized) if isinstance(equipment.get(normalized), dict) else None
    return {
        "code": normalized,
        "famille": FAMILY,
        "norme": BY_CODE[normalized]["norme"],
        "grandeur": BY_CODE[normalized]["grandeur"],
        "unite": BY_CODE[normalized]["unite"],
        "affaire_reference": _text(record.get("affaire_reference")),
        "demande_reference": _text(record.get("demande_reference")),
        "chantier": _text(record.get("chantier")),
        "campagne_id": record.get("campagne_id"),
        "campagne_reference": _text(record.get("campagne_reference")),
        "campagne_designation": _text(record.get("campagne_designation") or record.get("campaign_designation")),
        "campagne_zone": _text(record.get("campagne_zone") or record.get("campaign_zone")),
        "campagne_criteres_texte": _text(record.get("campagne_criteres_texte") or record.get("campaign_criteres")),
        "campagne_essais": _text(record.get("campagne_essais") or record.get("campaign_essais")),
        "intervention_id": record.get("intervention_id") or record.get("id"),
        "intervention_reference": _text(record.get("intervention_reference") or record.get("reference")),
        "technicien_prevu": _text(record.get("technicien")),
        "validateur_prevu": _text(observations.get("responsable_referent")),
        "criteres": method_criteria,
        "zones": zones,
        "equipement_prevu": planned,
        "conditions_particulieres": _text(observations.get("prep_contraintes_acces")),
    }

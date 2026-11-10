"""Familles de structures et critères εz — NF P 98-086:2019, chapitre 8.

Le solveur n'est pas recalibré. epsZ_calc reste la déformation au sommet du
demi-espace. Lorsqu'une couche de forme existe, la plate-forme du § 3.1.6
est la surface de cette couche, lue au point « surface_plateforme ».
"""

from __future__ import annotations

from typing import Any

from app.services.alize_granular import D1_SOUPLE, is_gnt_family, is_machefer_layer
from app.services.alize_reglementaire import (
    compute_eps_z_adm,
    fatigue_role_applies,
    is_bituminous_layer,
    is_platform_layer,
)
from app.services.alize_validation import thickness_to_cm


NE_GNT_EXEMPT_MAX = 250_000.0
NE_BASE_20_CM = 100_000.0
SOUPLE_BITUME_MAX_CM = 12.0
SOUPLE_GNT_MIN_CM = 15.0
EDITION = "NF P98-086:2019"


def _cm(layer: dict) -> float:
    ep, _errors = thickness_to_cm(layer.get("epaisseur"), layer.get("unite") or "cm")
    if ep is None or ep <= 0:
        return 0.0
    return float(ep)


def classify_structure(layers: list[dict] | None) -> dict[str, Any]:
    """§ 3.1.11 : bitume total ≤ 12 cm sur GNT totale ≥ 15 cm, sans assise liée."""
    bitume_cm = 0.0
    gnt_cm = 0.0
    forme = False
    assise_liee = False
    for layer in layers or []:
        if is_platform_layer(layer):
            continue
        if is_bituminous_layer(layer):
            bitume_cm += _cm(layer)
            if fatigue_role_applies(layer):
                assise_liee = True
        elif is_gnt_family(layer):
            gnt_cm += _cm(layer)
        elif is_machefer_layer(layer):
            forme = True
    souple = (
        0.0 < bitume_cm <= SOUPLE_BITUME_MAX_CM
        and gnt_cm >= SOUPLE_GNT_MIN_CM
        and not assise_liee
    )
    if souple:
        famille = "souple"
        reference = "NF P98-086:2019 §3.1.11 et §8.3"
    elif assise_liee:
        famille = "bitumineuse"
        reference = "NF P98-086:2019 §3.1.12 et §8.4"
    else:
        famille = "non_classee"
        reference = "NF P98-086:2019 §3.1 — famille non reconnue par ces deux définitions"
    return {
        "famille": famille,
        "reference": reference,
        "bitume_cm": round(bitume_cm, 3),
        "gnt_cm": round(gnt_cm, 3),
        "couche_de_forme": forme,
        "assise_liee": assise_liee,
    }


def gnt_vertical_check_required(*, famille: str, ne: float, has_gnt: bool) -> dict[str, Any]:
    """§ 8.2 et § 8.3.2 : les GNT d'une chaussée souple sont exemptées seulement si NE ≤ 250 000."""
    if not has_gnt:
        return {
            "requis": False,
            "reference": "NF P98-086:2019 §8.2",
            "motif": "Aucune couche de GNT.",
        }
    if famille == "souple" and float(ne) <= NE_GNT_EXEMPT_MAX:
        return {
            "requis": False,
            "reference": "NF P98-086:2019 §8.2 et §8.3.2",
            "motif": "Chaussée souple et NE ≤ 250 000 : pas de critère εz sur la GNT.",
        }
    return {
        "requis": True,
        "reference": "NF P98-086:2019 §8.2 et §8.3.2",
        "motif": (
            "εz maximale au sommet de chaque couche de GNT, "
            "comparée à l'équation 28 ou 29 selon NE."
        ),
    }


def _peak(points: list[dict], role: str) -> dict | None:
    rows = [p for p in points if p.get("role") == role and p.get("composante") == "eps_z"]
    if not rows:
        return None
    return max(rows, key=lambda p: float(p["valeur_udef"]))


def _rate(calc: float, adm: float) -> dict[str, Any]:
    taux = 100.0 * float(calc) / float(adm)
    if taux > 100.05:
        avis = "NON CONFORME"
    elif taux > 95.0:
        avis = "FAVORABLE, marge faible"
    else:
        avis = "FAVORABLE"
    return {"taux_pct": round(taux, 1), "avis": avis}


def evaluate_vertical_criteria(
    *,
    layers: list[dict],
    points: list[dict],
    ne: float,
) -> dict[str, Any]:
    """Taux sur les points déjà calculés. Ne modifie aucune déformation."""
    family = classify_structure(layers)
    adm = compute_eps_z_adm(ne=float(ne))
    adm_value = float(adm["valeur_admissible"])
    gnt_rule = gnt_vertical_check_required(
        famille=family["famille"],
        ne=float(ne),
        has_gnt=family["gnt_cm"] > 0,
    )
    platform_point = _peak(points, "surface_plateforme")
    platform_level = "surface de la couche de forme (§ 3.1.6)"
    if platform_point is None:
        platform_point = _peak(points, "sommet_plateforme")
        platform_level = "sommet du demi-espace, confondu avec la plate-forme en l'absence de couche de forme"
    arase_point = _peak(points, "sommet_plateforme")
    gnt_point = _peak(points, "sommet_gnt")

    def pack(point: dict | None, *, requis: bool, reference: str, niveau: str) -> dict[str, Any]:
        if not requis:
            return {"requis": False, "reference": reference, "niveau": niveau, "taux_pct": None, "avis": "NON REQUIS"}
        if point is None:
            return {
                "requis": True,
                "reference": reference,
                "niveau": niveau,
                "valeur_udef": None,
                "taux_pct": None,
                "avis": "NON CALCULABLE",
                "motif": "Point absent de la sortie mécanique.",
            }
        rated = _rate(float(point["valeur_udef"]), adm_value)
        return {
            "requis": True,
            "reference": reference,
            "niveau": niveau,
            "materiau": point.get("materiau"),
            "z_mm": point.get("z_mm"),
            "position": point.get("position"),
            "valeur_udef": point.get("valeur_udef"),
            "valeur_admissible_udef": adm_value,
            "equation": adm["details"]["equation"],
            **rated,
        }

    return {
        "famille": family,
        "admissible": adm,
        "plateforme": pack(
            platform_point,
            requis=True,
            reference="NF P98-086:2019 §8.1",
            niveau=platform_level,
        ),
        "gnt": pack(
            gnt_point,
            requis=bool(gnt_rule["requis"]),
            reference=gnt_rule["reference"],
            niveau="sommet de la GNT",
        ),
        "gnt_regle": gnt_rule,
        "arase_mecanique": None
        if arase_point is None
        else {
            "valeur_udef": arase_point.get("valeur_udef"),
            "z_mm": arase_point.get("z_mm"),
            "position": arase_point.get("position"),
            "role": "référence mécanique du demi-espace — critère §8.1 seulement s'il n'y a pas de couche de forme",
        },
    }


def epaisseur_base_conventionnelle_cm(ne: float) -> dict[str, Any]:
    """§ 8.3.1 : épaisseur de base fixée pour dimensionner la fondation. Pas une géométrie imposée."""
    cm = 15.0 if float(ne) <= NE_BASE_20_CM else 20.0
    return {
        "edition": EDITION,
        "reference": "NF P98-086:2019 §8.3.1",
        "epaisseur_cm": cm,
        "seuil_ne": NE_BASE_20_CM,
        "appliquee": False,
        "motif": (
            "Hypothèse de calcul : la base est fixée, puis la fondation en GNT est dimensionnée. "
            "Elle ne remplace pas l'épaisseur d'une structure déjà définie."
        ),
    }


def _gnt_layers(layers: list[dict] | None) -> list[dict]:
    return [layer for layer in layers or [] if is_gnt_family(layer) and not is_platform_layer(layer)]


def trace_modele_souple(
    layers: list[dict] | None,
    *,
    ne: float,
    module_gnt_retenu_mpa: float | None = None,
) -> dict[str, Any]:
    """Compare la géométrie réelle au modèle conventionnel. Ne modifie aucune couche."""
    family = classify_structure(layers)
    gnt_layers = _gnt_layers(layers)
    forme_layers = [layer for layer in layers or [] if is_machefer_layer(layer)]
    base = epaisseur_base_conventionnelle_cm(ne)
    emax_cg3 = D1_SOUPLE["CG3"]["emax"]
    module = None if module_gnt_retenu_mpa is None else float(module_gnt_retenu_mpa)
    if module is None and len(gnt_layers) == 1:
        from app.services.alize_reglementaire import _num
        module = _num(gnt_layers[0].get("module"))
    return {
        "edition": EDITION,
        "famille": family,
        "geometrie_reelle": {
            "gnt_cm": family["gnt_cm"],
            "nb_couches_gnt": len(gnt_layers),
            "role_gnt": "couche de base unique" if family["gnt_cm"] > 0 and not family["assise_liee"] else "selon les rôles saisis",
            "couche_de_forme": [layer.get("materiau") for layer in forme_layers],
            "forme_distincte_de_la_gnt": bool(forme_layers) and all(not is_gnt_family(layer) for layer in forme_layers),
        },
        "modele_conventionnel_83": {
            **base,
            "fondation": (
                "Sous-couches de 25 cm au plus, E = min(k × E précédent, Emax), "
                "depuis la plate-forme. Réservé à une fondation en GNT à dimensionner."
            ),
            "base_souple": "Tableau D.2 : en couche de base de chaussée souple, E = Emax. Pas de progression en k.",
            "comparaison_alize": (
                "Aucune sortie Alizé indépendante du sommet de GNT ni de la surface de forme "
                "n'est disponible. Seule l'arase a une référence externe."
            ),
        },
        "module_gnt": {
            "retenu_mpa": module,
            "loi_appliquee": "valeur conventionnelle conservée",
            "correspondance_d1": (
                f"Emax CG3 d'une base de chaussée souple = {emax_cg3:g} MPa. "
                "La catégorie n'est pas saisie : cette coïncidence ne reclasse pas la GNT et ne recalcule pas E."
                if module is not None and abs(module - emax_cg3) < 0.51
                else "Le module retenu n'est pas recalculé par le tableau D.1."
            ),
            "progression_k": False,
        },
        "couche_de_forme": {
            "statut": "couche de forme, hors annexe D.1",
            "subdivision": False,
            "plateforme": "surface de cette couche (§ 3.1.6), distincte de l'arase",
        },
    }

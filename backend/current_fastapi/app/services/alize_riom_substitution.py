"""Comparaison DCE / variante NGE. N'altère pas les épaisseurs de la variante."""

from __future__ import annotations

import copy
from typing import Any

from app.services.alize_familles import epaisseur_base_conventionnelle_cm, evaluate_vertical_criteria
from app.services.alize_granular import D1_SOUPLE
from app.services.alize_mecanique import compute_mecanical_strains
from app.services.alize_riom_case import (
    riom_dce_layers,
    riom_layers,
    riom_params,
    riom_platform,
    riom_plateforme_equivalente_layers,
)
from app.services.alize_riom_planche import cbr_modulus_estimates


def hypothese_eeq_depuis_cbr() -> dict[str, Any]:
    rows = cbr_modulus_estimates()
    powell = [row["e_powell_1984_mpa"] for row in rows]
    naasra = [row["e_naasra_mpa"] for row in rows]
    return {
        "estimations": rows,
        "powell_mpa": {"min": min(powell), "max": max(powell)},
        "naasra_mpa": {"min": min(naasra), "max": max(naasra)},
        "heukelom_retenu": False,
        "eeq_150_mpa": {
            "nature": "hypothese de calcul",
            "dans_l_intervalle_powell": min(powell) <= 150.0 <= max(powell),
            "mesure": False,
        },
        "borne_prudente_powell_mpa": min(powell),
        "motif": (
            "150 MPa est à l'intérieur de l'intervalle Powell des trois CBR immergés "
            "et proche de la valeur NAASRA au CBR 47. Ce n'est pas une mesure. "
            "Heukelom à ces CBR n'est pas retenu : la relation vise des sols fins de faible portance."
        ),
    }


def module_fondation_d2(*, e_support_mpa: float, categorie: str) -> dict[str, Any]:
    """Scénario D.2. La catégorie n'est pas dans le dossier : le résultat n'est pas appliqué seul."""
    row = D1_SOUPLE[categorie]
    e_value = min(float(row["k"]) * float(e_support_mpa), float(row["emax"]))
    return {
        "categorie": categorie,
        "hypothese": True,
        "k": row["k"],
        "emax_mpa": row["emax"],
        "e_support_mpa": float(e_support_mpa),
        "e_fondation_mpa": round(e_value, 1),
        "reference": "NF P98-086:2019 tableaux D.1 et D.2 — fondation de chaussée souple, une sous-couche car 18 cm < 25 cm",
        "support": "module du mâchefer sous la fondation, pas l'arase",
    }


def _platform_with_e(e_mpa: float) -> dict:
    platform = copy.deepcopy(riom_platform())
    platform["arase"]["E"] = float(e_mpa)
    platform["arase"]["module"] = float(e_mpa)
    return platform


NPL_50_PL_20_ANS = 50.0 * 365.0 * 20.0

CAS_TRAFIC = (
    {
        "cas": "A",
        "origine": "G2 PRO, partie Voiries, structure souple — CAM non confirmé dans le CCTP du dossier",
        "cam": 0.2,
        "ne": 73_000.0,
    },
    {
        "cas": "B",
        "origine": "Note indice B — hypothèse conservatrice de vérification, distincte de la G2 PRO",
        "cam": 1.0,
        "ne": 365_000.0,
    },
)


def _line(mech: dict, layers: list[dict], *, ne: float = 365000.0) -> dict[str, Any]:
    verdict = evaluate_vertical_criteria(layers=layers, points=mech["points_calcul"], ne=ne)
    gnt_rows = [
        p for p in mech["points_calcul"]
        if p.get("role") == "sommet_gnt" and p.get("composante") == "eps_z" and p.get("point_critique") != "non"
    ]
    if not gnt_rows:
        gnt_rows = [p for p in mech["points_calcul"] if p.get("role") == "sommet_gnt"]
    by_z: dict[float, dict] = {}
    for row in gnt_rows:
        current = by_z.get(row["z_mm"])
        if current is None or row["valeur_udef"] > current["valeur_udef"]:
            by_z[row["z_mm"]] = row
    adm = verdict["admissible"]["valeur_admissible"]
    arase = verdict["arase_mecanique"]
    if arase and arase.get("valeur_udef") is not None:
        forme = str(verdict["plateforme"].get("niveau") or "").startswith("surface de la couche de forme")
        arase = {
            **arase,
            "taux_pct": round(100.0 * float(arase["valeur_udef"]) / float(adm), 1),
            "avis": (
                "référence mécanique de l'arase, distincte du critère § 8.1 porté par la surface de forme"
                if forme
                else "en l'absence de couche de forme, ce demi-espace est le niveau du critère § 8.1"
            ),
        }
    gnt_requis = bool(verdict["gnt"]["requis"])
    granular = []
    for z in sorted(by_z):
        row = by_z[z]
        granular.append(
            {
                "z_mm": row["z_mm"],
                "position": row["position"],
                "valeur_udef": row["valeur_udef"],
                "taux_pct": round(100.0 * float(row["valeur_udef"]) / float(adm), 1),
                "statut": "reglementaire" if gnt_requis else "informatif",
            }
        )
    return {
        "NE": float(ne),
        "equation": verdict["admissible"]["details"]["equation"],
        "A": verdict["admissible"]["details"]["A"],
        "eps_z_adm": round(float(adm), 1),
        "base_conventionnelle_cm": epaisseur_base_conventionnelle_cm(ne),
        "H_mm": list(mech["stack"]["H_mm"]),
        "E_mpa": list(mech["stack"]["E_mpa"]),
        "epsT_udef": mech["epsT_calc"],
        "epsT_statut": "informatif — fatigue du BBME3 non applicable",
        "z_eps_t_mm": mech["depths"]["z_eps_t_mm"],
        "granulaire": granular,
        "plateforme": verdict["plateforme"],
        "arase": arase,
        "gnt_critere": verdict["gnt"],
        "fatigue_bbme": "non_applicable",
    }


def calculer_structure(layers: list[dict], *, e_arase_mpa: float = 30.0, ne: float = 365000.0) -> dict[str, Any]:
    mech = compute_mecanical_strains(
        layers=layers,
        platform=_platform_with_e(e_arase_mpa),
        params=riom_params(),
    )
    return _line(mech, layers, ne=ne)


def comparaison_cam(*, eeq_values: list[float] | None = None) -> dict[str, Any]:
    """Deux hypothèses de trafic sur les mêmes déformations. Le solveur n'est pas modifié."""
    values = eeq_values or [142.7, 150.0, 219.3]
    mecanique = {
        "variante": {
            eeq: compute_mecanical_strains(
                layers=riom_layers(eeq_mpa=eeq),
                platform=_platform_with_e(30.0),
                params=riom_params(),
            )
            for eeq in values
        },
        "dce": {
            eeq: compute_mecanical_strains(
                layers=riom_dce_layers(eeq_mpa=eeq, e_fondation_mpa=200.0),
                platform=_platform_with_e(30.0),
                params=riom_params(),
            )
            for eeq in values
        },
    }
    cas = []
    for traffic in CAS_TRAFIC:
        ne = float(traffic["ne"])
        if abs(ne - NPL_50_PL_20_ANS * float(traffic["cam"])) > 0.5:
            raise ValueError("NE incohérent avec 50 PL/j, 20 ans et le CAM du cas")
        variante = []
        dce = []
        for eeq in values:
            variante.append(
                {
                    "Eeq_mpa": eeq,
                    **_line(mecanique["variante"][eeq], riom_layers(eeq_mpa=eeq), ne=ne),
                }
            )
            dce.append(
                {
                    "Eeq_mpa": eeq,
                    "E_fondation_mpa": 200.0,
                    **_line(
                        mecanique["dce"][eeq],
                        riom_dce_layers(eeq_mpa=eeq, e_fondation_mpa=200.0),
                        ne=ne,
                    ),
                }
            )
        cas.append({**traffic, "npl": NPL_50_PL_20_ANS, "variante": variante, "dce": dce})
    return {
        "hypotheses_communes": "50 PL/j, 20 ans, croissance 0 %, essieu 130 kN, risque 5 %",
        "modules_mpa": {"BBME3": 11728, "GNT": 200, "machefer": values, "arase": 30},
        "sources": {
            "cam_0_2": (
                "G2 PRO-ind0, dossier E25jpe5854B_G2PRO-ind0, pages 42 à 44 : "
                "30 à 50 PL/j, 20 ans, croissance 0 %, CAM = 0,2 pour une chaussée souple. "
                "Le PDF n'est pas dans l'arborescence RaLab. Le CCTP du dossier ne confirme pas ce CAM."
            ),
            "cam_1_0": (
                "Hypothèse conservatrice de la note indice B, pour la vérification à 20 ans. "
                "Elle n'efface pas le CAM de la G2 PRO."
            ),
            "gnt_15_cm": (
                "Le plan de marché 05.PL.07 et la note NT0002 §2.2 prescrivent 15 cm de GNT 0/31,5 en couche de base, "
                "plus 18 cm en fondation. Aucun article de CCTP fixant l'épaisseur de mise en œuvre n'est dans le dossier."
            ),
        },
        "cas": cas,
    }


def comparaison_dce_variante(*, eeq_values: list[float] | None = None) -> dict[str, Any]:
    """Même trafic et même chargement. La fondation DCE est à 200 MPa, hypothèse explicite."""
    values = eeq_values or [142.7, 150.0, 219.3]
    variante = []
    dce = []
    for eeq in values:
        variante.append({"Eeq_mpa": eeq, **calculer_structure(riom_layers(eeq_mpa=eeq))})
        dce.append(
            {
                "Eeq_mpa": eeq,
                "E_fondation_mpa": 200.0,
                **calculer_structure(riom_dce_layers(eeq_mpa=eeq, e_fondation_mpa=200.0)),
            }
        )
    scenarios_fondation = []
    for categorie in ("CG3", "CG2", "CG1"):
        rule = module_fondation_d2(e_support_mpa=150.0, categorie=categorie)
        scenarios_fondation.append(
            {
                **rule,
                "resultat": calculer_structure(
                    riom_dce_layers(eeq_mpa=150.0, e_fondation_mpa=rule["e_fondation_mpa"])
                ),
            }
        )
    equivalent = calculer_structure(
        riom_plateforme_equivalente_layers(e_plateforme_mpa=80.0),
        e_arase_mpa=80.0,
    )
    return {
        "hypothese_cbr": hypothese_eeq_depuis_cbr(),
        "planche": {
            "norme": "NF P 94-117-2",
            "grandeur": "module dynamique Dynaplaque, pas un EV2 statique NF P 94-117-1",
            "j18_mpa": {"moyenne": 91.2, "min": 82.0, "max": 105.0},
            "epaisseur_m": 0.50,
            "inversion": (
                "Non réalisée. Il manque la déflexion, l'effort et le coefficient de l'appareil. "
                "Si le chiffre annoncé est un module équivalent de demi-espace et que l'arase est plus souple "
                "que le mâchefer, le module de couche est supérieur à cette lecture. "
                "Les 82 à 105 MPa ne sont donc pas un plafond d'Eeq. Ils ne désignent pas 150 MPa."
            ),
        },
        "modele_A_variante": variante,
        "modele_A_dce": dce,
        "fondation_d2_scenarios": scenarios_fondation,
        "modele_B_pf2qs_80_mpa": {
            "signification": (
                "Demi-espace à 80 MPa, module conventionnel d'une classe PF2qs. "
                "Ce n'est pas la Dynaplaque de 91,2 MPa et ce n'est pas un module d'Young identifié."
            ),
            "resultat": equivalent,
        },
        "representation_retenue": (
            "Modèle A, couches distinctes. Le modèle B efface la surface de la couche de forme, "
            "qui est le niveau du critère § 8.1."
        ),
        "coherence_fondation": (
            "Avec une base retenue à 200 MPa, seule l'hypothèse CG3 donne une fondation à 200 MPa, "
            "donc un module qui n'augmente pas vers le bas. "
            "CG1 et CG2 donneraient une fondation plus raide que la base : ce profil n'est pas celui du tableau D.2, "
            "qui fait croître le module vers le haut. Ces deux scénarios sont des sensibilités, pas des modules applicables."
        ),
    }

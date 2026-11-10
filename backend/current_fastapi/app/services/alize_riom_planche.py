"""
Planche d'essai RIOM (28/09/2026) et réponse VISA 03.

Mesures, estimations CBR et sensibilités mécaniques restent des grandeurs distinctes.
Aucun Eeq n'est identifié à partir de l'EV2 Dynaplaque : le projet n'a pas de modèle
de plaque, et le cœur élastique ne fournit pas de déplacement vertical.
"""

from __future__ import annotations

import copy
from typing import Any

from app.services.alize_gel import run_gel_payload
from app.services.alize_mecanique import compute_mecanical_strains
from app.services.alize_familles import evaluate_vertical_criteria
from app.services.alize_reglementaire import compute_eps_z_adm, fatigue_check_status, is_platform_layer, material_params
from app.services.alize_riom_case import riom_gel, riom_layers, riom_params, riom_platform


# Heukelom & Klomp (1962) : ordre de grandeur Es (MPa) ≈ 10 × CBR (%), sols fins.
# Powell, Potter, Mayhew et Nunn, TRRL LR 1132 (1984) : E = 17,6 × CBR^0,64, sols supports.
# NAASRA : E = 22,4 × √CBR, relation de sol support. Pas une loi de grave de mâchefer.
HEUKELOM_CBR_FACTOR = 10.0
POWELL_CBR_A = 17.6
POWELL_CBR_B = 0.64
NAASRA_CBR_FACTOR = 22.4

PLANCHE_DATE = "2026-09-28"
PLANCHE_EPAISSEUR_M = 0.50
STRUCTURE_EPAISSEUR_M = 0.52
OBJECTIF_PORTANCE_TETE_GNT_MPA = 80.0

# Synthèse de la note de planche. Valeurs mesurées, pas des modules d'Young.
PLANCHE_CAMPAGNES = (
    {"campagne": "J+3", "moyenne_mpa": 60.5, "min_mpa": 55.0, "max_mpa": 73.0},
    {"campagne": "J+7", "moyenne_mpa": 73.5, "min_mpa": 67.0, "max_mpa": 87.0},
    {"campagne": "J+9", "moyenne_mpa": 87.9, "min_mpa": 80.0, "max_mpa": 101.0},
    {"campagne": "J+11", "moyenne_mpa": 86.5, "min_mpa": 78.0, "max_mpa": 100.0},
    {"campagne": "J+14", "moyenne_mpa": 87.5, "min_mpa": 79.0, "max_mpa": 101.0},
    {"campagne": "J+18", "moyenne_mpa": 91.2, "min_mpa": 82.0, "max_mpa": 105.0},
)

CBR_IMMERGE = (
    {"w_pct": 15.05, "cbri": 26.3},
    {"w_pct": 19.49, "cbri": 47.0},
    {"w_pct": 21.85, "cbri": 51.5},
)

PROCTOR = {
    "w_opn_mesuree_pct": 21.85,
    "rho_d_opn_mesuree_t_m3": 1.565,
    "w_opn_corrigee_pct": 21.02,
    "rho_d_opn_corrigee_t_m3": 1.590,
    "ipi_optimum": 35,
    "nature": "mesure",
}


def inverse_capabilities() -> dict[str, Any]:
    """Constat sur le code existant. N'ajoute pas de modèle de plaque."""
    return {
        "calage_inverse": False,
        "source": "alize_sensibilite.run_sensibilite_payload — calage inverse non implémenté",
        "reponse_plaque": False,
        "deplacement_vertical_surface": False,
        "sorties_pymastic": ["Stress_Z", "Stress_R", "Stress_T", "Strain_Z", "Strain_R", "Strain_T"],
        "feuille_pld": {
            "norme": "NF P 94-117-2",
            "grandeur_enregistree": "EV2 (MPa)",
            "calcule": "moyenne, minimum, maximum et taux de points ≥ critère",
            "absents": ["déflexion", "force", "coefficient de l'appareil", "loi EV2 → E Young de couche"],
        },
        "facteur_ev2_vers_e": {
            "existe_dans_le_code": 2.0,
            "applique_ici": False,
            "motif": "Pas d'application automatique de k×EV2. L'EV2 Dynaplaque n'est pas Eeq.",
        },
        "parametres_manquants_pour_une_inversion": [
            "diamètre de plaque réellement utilisé sur la planche",
            "déflexion ou force de chaque point",
            "relation retenue par l'appareil entre la déflexion et l'EV2 annoncé",
            "coefficient de Poisson et nature souple/rigide de la plaque",
            "module d'Young de l'arase mesuré au droit de chaque point",
        ],
        "eeq_identifie_mpa": None,
        "statut": "sous-determine",
        "conclusion": (
            "Les EV2 Dynaplaque sont des portances composites de la planche "
            "(500 mm de mâchefer sur l'arase). Ils ne déterminent pas un module "
            "d'Young de couche. Deux inconnues au moins (E mâchefer, E arase) "
            "pour une seule grandeur, et le modèle de chargement n'est pas dans le projet."
        ),
    }


def cbr_modulus_estimates() -> list[dict[str, Any]]:
    """Estimations empiriques. Ce ne sont pas des modules mesurés ni des Eeq."""
    rows = []
    for item in CBR_IMMERGE:
        cbr = float(item["cbri"])
        rows.append(
            {
                "w_pct": item["w_pct"],
                "cbri": cbr,
                "nature_cbri": "mesure — CBR après immersion de 4 jours",
                "e_heukelom_klomp_mpa": round(HEUKELOM_CBR_FACTOR * cbr, 1),
                "e_powell_1984_mpa": round(POWELL_CBR_A * (cbr ** POWELL_CBR_B), 1),
                "e_naasra_mpa": round(NAASRA_CBR_FACTOR * (cbr ** 0.5), 1),
                "nature_module": "estimation",
                "limites": (
                    "Relations de sol support, pas de grave de mâchefer 0/40. "
                    "Heukelom et Klomp (1962) vise des sols fins de faible CBR : à CBR 26–52 elle sort de son domaine. "
                    "Powell et al. (TRRL LR 1132, 1984) et NAASRA (E = 22,4 × √CBR) sont aussi des corrélations de plateforme naturelle. "
                    "Le CBR immergé n'est pas le module de la planche Dynaplaque, ni un Eeq mesuré."
                ),
            }
        )
    return rows


def planche_mesures() -> dict[str, Any]:
    last = PLANCHE_CAMPAGNES[-1]
    return {
        "date": PLANCHE_DATE,
        "materiau": "Grave de mâchefer VERNEA 0/40, lot de mars 2026",
        "epaisseur_m": PLANCHE_EPAISSEUR_M,
        "epaisseur_structure_p2_m": STRUCTURE_EPAISSEUR_M,
        "surface_m2": 600,
        "geotextile": "classe 7",
        "compacteur": "BOMAG BW216D V5",
        "passes": 8,
        "vitesse_km_h": 2.5,
        "nb_points": 19,
        "norme_feuille_projet": "NF P 94-117-2",
        "grandeur": "EV2 Dynaplaque (MPa) — portance composite, pas un module d'Young",
        "campagnes": list(PLANCHE_CAMPAGNES),
        "j18_tous_points_ge_80": last["min_mpa"] >= OBJECTIF_PORTANCE_TETE_GNT_MPA,
        "proctor": PROCTOR,
        "evolution": (
            "La moyenne passe de 60,5 MPa à J+3 à 91,2 MPa à J+18. "
            "La portance de la planche n'est pas une constante élastique."
        ),
    }


def _clone_case(*, eeq_mpa: float, epaisseur_cm: float, e_arase_mpa: float) -> tuple[list[dict], dict]:
    layers = riom_layers(eeq_mpa=eeq_mpa)
    platform = riom_platform()
    for layer in layers:
        blob = str(layer.get("materiau") or "").lower().replace("â", "a")
        if "machefer" in blob:
            layer["epaisseur"] = float(epaisseur_cm)
        if is_platform_layer(layer):
            layer["module"] = float(e_arase_mpa)
    platform = copy.deepcopy(platform)
    platform["arase"]["E"] = float(e_arase_mpa)
    platform["arase"]["module"] = float(e_arase_mpa)
    return layers, platform


def _strain_row(mech: dict, *, eeq_mpa: float, epaisseur_cm: float, e_arase_mpa: float, ez_adm: float) -> dict[str, Any]:
    ez = float(mech["epsZ_calc"])
    et = float(mech["epsT_calc"])
    gnt = [
        p for p in mech.get("points_calcul") or []
        if p.get("role") == "sommet_gnt" and p.get("composante") == "eps_z"
    ]
    gnt_top = max(gnt, key=lambda p: p["valeur_udef"]) if gnt else None
    return {
        "Eeq_mpa": eeq_mpa,
        "epaisseur_machefer_cm": epaisseur_cm,
        "E_arase_mpa": e_arase_mpa,
        "epsZ_arase_udef": round(ez, 2),
        "z_arase_mm": mech["depths"]["z_eps_z_mm"],
        "epsZ_adm_udef": round(ez_adm, 2),
        "taux_arase_pct": round(100.0 * ez / ez_adm, 1),
        "epsT_base_udef": round(et, 2),
        "z_eps_t_mm": mech["depths"]["z_eps_t_mm"],
        "materiau_eps_t": mech["depths"]["materiau_eps_t"],
        "epsZ_sommet_gnt_udef": None if gnt_top is None else round(float(gnt_top["valeur_udef"]), 2),
        "z_sommet_gnt_mm": None if gnt_top is None else gnt_top.get("z_mm"),
        "H_mm": list(mech["stack"]["H_mm"]),
        "E_mpa": list(mech["stack"]["E_mpa"]),
        "nature": "calcul multicouche existant — hypothèse d'Eeq, pas un calage Dynaplaque",
    }


def mechanical_cases(
    *,
    eeq_values: list[float],
    epaisseurs_cm: list[float],
    e_arase_values: list[float],
) -> list[dict[str, Any]]:
    """Réponses du moteur actuel. Le chargement reste le jumelage de dimensionnement."""
    ez_adm = float(compute_eps_z_adm(ne=365000.0)["valeur_admissible"])
    params = riom_params()
    rows = []
    for eeq in eeq_values:
        for ep in epaisseurs_cm:
            for e_arase in e_arase_values:
                layers, platform = _clone_case(eeq_mpa=eeq, epaisseur_cm=ep, e_arase_mpa=e_arase)
                mech = compute_mecanical_strains(layers=layers, platform=platform, params=params)
                row = _strain_row(mech, eeq_mpa=eeq, epaisseur_cm=ep, e_arase_mpa=e_arase, ez_adm=ez_adm)
                row["criteres_verticaux"] = evaluate_vertical_criteria(
                    layers=layers,
                    points=mech["points_calcul"],
                    ne=365000.0,
                )
                rows.append(row)
    return rows


def fatigue_bbme_status() -> dict[str, Any]:
    layer = riom_layers()[0]
    conf = material_params("BBME3", layer, riom_params())
    status = fatigue_check_status(layer)
    return {
        "materiau": "BBME3",
        "formulation": "147.10B",
        "e_mecanique_mpa": conf.get("e_mecanique"),
        "e_mecanique_nature": "mesure de fiche produit, retenue dans le cas P2",
        "champs_absents_de_la_fiche": list(conf.get("_missing") or []),
        "eps_t_adm": None,
        "taux": None,
        "avis": status["statut"],
        "reference": status["reference"],
        "motif": status["motif"],
    }


def gel_comparison() -> dict[str, Any]:
    """Lit le moteur gel existant. Ne recale pas l'IA sur 116,9."""
    payload = run_gel_payload(riom_gel(), riom_layers())
    results = payload.get("results") or {}
    ia_simpl = (results.get("IA_calculee") or {}).get("value")
    alize_1d = results.get("alize_1d") if isinstance(results.get("alize_1d"), dict) else {}
    ia_1d = alize_1d.get("IA") if isinstance(alize_1d.get("IA"), dict) else {}
    qng = (results.get("Qng") or {}).get("value")
    return {
        "hypotheses": {"IR": 115.0, "hn_m": 0.52, "An": 12.0, "Qg": 0.0, "Qm": 0.0, "An_statut": "hypothese"},
        "Qng": qng,
        "IA_simplifiee_ralab": ia_simpl,
        "IA_1d": ia_1d.get("value"),
        "IA_1d_statut": alize_1d.get("status"),
        "IA_indice_B": 116.9,
        "IA_indice_B_nature": "calcul externe Alizé, conservé, non produit par le schéma simplifié",
        "verdict_simplifie": (results.get("verdict_simplifie_ralab") or {}).get("avis"),
        "verdict_externe": (results.get("verdict_externe") or {}).get("avis"),
        "marge_externe_ia_moins_ir": None if ia_simpl is None else round(116.9 - 115.0, 2),
        "origine_ecart": (
            "Le schéma simplifié calcule Qng = An × hn² / (hn + 0,10) avec hn = 0,52 m, "
            "puis IS à partir des seules couches au-dessus de la plateforme (BBME3 5 cm, a=0,8, b=6 ; "
            "GNT 15 cm, a=0,8, b=10, Tableau G.10) et IA = IS/0,7 + 10. "
            "Le mâchefer sert de hn non gélif : ses propriétés thermiques ne sont pas dans la colonne. "
            "L'IA 116,9 °C.j est le modèle numérique de l'indice B, pas cette formule. "
            "Les deux nombres ne sont pas interchangeables."
        ),
        "warnings": payload.get("warnings") or [],
        "conformite_declaree": False,
    }


def visa_03(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ref = next(
        (
            row for row in rows
            if row["Eeq_mpa"] == 150 and row["epaisseur_machefer_cm"] == 52 and row["E_arase_mpa"] == 30
        ),
        None,
    )
    thin = next(
        (
            row for row in rows
            if row["Eeq_mpa"] == 150 and row["epaisseur_machefer_cm"] == 50 and row["E_arase_mpa"] == 30
        ),
        None,
    )
    fatigue = fatigue_bbme_status()
    gel = gel_comparison()
    last = PLANCHE_CAMPAGNES[-1]
    return [
        {
            "point": 1,
            "observation": "Durée de dimensionnement de 20 ans",
            "hypotheses": "50 PL/j, croissance 0 %, CAM 1,0, risque 5 %",
            "methode": "NPL = MJA × 365 × durée ; NE = CAM × NPL ; εz,adm = 12 000 × NE^(-0,222)",
            "resultats": {"NPL": 365000, "NE": 365000, "epsZ_adm_udef": 698.8},
            "conclusion": "La durée de 20 ans est celle du cas. NE = 365 000 essieux. εz,adm arase = 698,8 µdéf.",
        },
        {
            "point": 2,
            "observation": "Recalage de Eeq après la planche d'essai",
            "hypotheses": (
                "Planche du 28/09/2026 : 500 mm de mâchefer, 19 points Dynaplaque, "
                "arase de calcul 30 MPa non mesurée point par point."
            ),
            "methode": (
                "Inspection du moteur inverse, de la feuille PLD et des sorties du cœur élastique. "
                "Pas d'inversion : données de chargement de plaque absentes et problème sous-déterminé."
            ),
            "resultats": {
                "j18_moyenne_ev2_mpa": last["moyenne_mpa"],
                "j18_min_ev2_mpa": last["min_mpa"],
                "j18_max_ev2_mpa": last["max_mpa"],
                "tous_points_j18_ge_80": True,
                "eeq_identifie_mpa": None,
                "estimations_cbr": cbr_modulus_estimates(),
            },
            "conclusion": (
                "Eeq n'est pas identifié. L'EV2 J+18 (moyenne 91,2 MPa, minimum 82 MPa) "
                "est une portance de planche, pas le module du modèle. "
                "Les corrélations CBR donnent une autre grandeur, estimée, et ne calent pas Eeq. "
                "Le cas mécanique de référence reste l'hypothèse Eeq = 150 MPa, statut à confirmer."
            ),
        },
        {
            "point": 3,
            "observation": "Vérification εz de la GNT et εT du BBME3",
            "hypotheses": "Structure P2 inchangée. GNT E = 200 MPa conventionnel. Eeq = 150 MPa, hypothèse, non calée.",
            "methode": "Moteur ralab_mecanique_v1, interfaces collées, jumelage FR.",
            "resultats": {"reference_150_mpa_52_cm": ref, "meme_module_50_cm": thin, "fatigue_bbme": fatigue},
            "conclusion": (
                "Famille : chaussée souple, NE > 250 000. "
                "Le § 8.1 compare εz à la surface de la couche de forme, pas à l'arase de 678,1 µdéf. "
                "Le § 8.2 compare εz au sommet de la GNT à l'équation 28. "
                "La fatigue du BBME3 en roulement n'est pas exigée (annexe D.3.4). "
                "Les taux sont ceux du bloc criteres_verticaux de la référence 150 MPa."
            ),
        },
        {
            "point": 4,
            "observation": "Gel/dégel, faible marge et hypothèse An",
            "hypotheses": "IR = 115 °C.j, hn = 0,52 m, An = 12 (hypothèse), Qg = 0, Qm = 0",
            "methode": (
                "Schéma simplifié RaLab conservé tel quel. "
                "IA indice B = 116,9 °C.j conservée comme calcul externe."
            ),
            "resultats": gel,
            "conclusion": (
                "L'écart 58 °C.j / 116,9 °C.j est un écart de méthode, pas une erreur à recaler. "
                "Sur le chiffre externe, la marge IA − IR est de 1,9 °C.j. "
                "An = 12 reste une hypothèse. Aucune conformité gel unique n'est déclarée."
            ),
        },
    ]


def build_report() -> dict[str, Any]:
    """Rapport vérifiable. N'écrit ni la base ni le solveur."""
    eeq_values = [60, 90, 120, 137.4, 140, 150, 180, 200]
    thickness_rows = mechanical_cases(
        eeq_values=eeq_values,
        epaisseurs_cm=[50, 52],
        e_arase_values=[30],
    )
    arase_rows = mechanical_cases(
        eeq_values=[120, 150],
        epaisseurs_cm=[52],
        e_arase_values=[20, 30, 50, 80],
    )
    # Le couple 150 MPa / 52 cm / 30 MPa est déjà dans thickness_rows.
    arase_rows = [row for row in arase_rows if not (row["Eeq_mpa"] == 150 and row["E_arase_mpa"] == 30)]
    rows = thickness_rows + arase_rows
    return {
        "identification": "SBA RIOM (63) — planche 28/09/2026 et VISA 03",
        "solveur_modifie": False,
        "inverse": inverse_capabilities(),
        "planche": planche_mesures(),
        "cbr": cbr_modulus_estimates(),
        "portance_tete_gnt": {
            "objectif_mpa": OBJECTIF_PORTANCE_TETE_GNT_MPA,
            "nature_objectif": "critère de réception, essai de portance applicable — pas le module E = 200 MPa de la GNT",
            "e_gnt_conventionnel_mpa": 200,
            "e_arase_calcul_mpa": 30,
            "eeq_machefer_mpa": None,
            "ev2_predit_mpa": None,
            "motif": (
                "Aucune loi du projet ne transforme les modules d'Young en EV2 Dynaplaque. "
                "La planche, sans GNT, a un minimum J+18 de 82 MPa. "
                "Ce n'est pas la portance prédite en tête de GNT de la structure définitive."
            ),
        },
        "mecanique": rows,
        "fatigue_bbme": fatigue_bbme_status(),
        "gel": gel_comparison(),
        "visa_03": visa_03(rows),
    }

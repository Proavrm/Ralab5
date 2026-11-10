"""
Cas de qualification RIOM (63) — Structure P2 voirie lourde.

Ce n'est pas un jeu de constantes magiques pour faire passer les tests :
ce sont les hypothèses de l'étude de référence, chacune traçable.
"""

from __future__ import annotations

from app.services.traced_value import traced


RIOM_IDENTIFICATION = {
    "affaire": "RIOM (63) — Agrandissement de la déchèterie SBA",
    "ouvrage": "Voirie lourde",
    "zone": "P2",
    "variante": "BBME3 / GNT / mâchefer homogène",
    "indice": "R0",
}

RIOM_TRAFFIC = {
    "mja_pl": 50,
    "duree_ans": 20,
    "croissance_pct": 0,
    "cam": 1.0,
    "risque": 5,
    "progression": "geometrique",
    "essieu_kn": 130,
}

# Table de sensibilité de l'étude manuelle (µdéf) — référence de comparaison, pas une cible forcée.
RIOM_SENSITIVITY_REF = {
    60.0: 867.4,
    90.0: 794.1,
    120.0: 730.6,
    137.4: 698.8,
    140.0: 694.3,
    150.0: 677.9,
    180.0: 633.9,
    200.0: 608.6,
}


def riom_layers(*, eeq_mpa: float = 150.0) -> list[dict]:
    return [
        {
            "ordre": 1,
            "fonction": "Roulement",
            "fonction_structurale": "roulement",
            "materiau": "BBME3",
            "famille": "bitumineux",
            "formulation": "147.10B",
            "epaisseur": 5,
            "unite": "cm",
            "module": 11728,
            "poisson": 0.35,
            "interface_inf": "collé",
            "lie": True,
            "justification": "Fiche produit 147.10B",
            "meta": {
                "epaisseur": traced(5, "cm", source_type="document", source_reference="Étude P2 RIOM"),
                "module": traced(11728, "MPa", source_type="measured", source_reference="Fiche produit 147.10B", status="measured"),
                "poisson": traced(0.35, "1", source_type="catalog", status="to_confirm", source_reference="NF P98-086"),
            },
        },
        {
            "ordre": 2,
            "fonction": "Assise granulaire",
            "fonction_structurale": "autre",
            "materiau": "GNT 0/31,5",
            "famille": "GNT/Sols",
            "epaisseur": 15,
            "unite": "cm",
            "module": 200,
            "poisson": 0.35,
            "interface_inf": "collé",
            "justification": "Module conventionnel GNT",
            "meta": {
                "epaisseur": traced(15, "cm", source_type="document", source_reference="Étude P2 RIOM"),
                "module": traced(200, "MPa", source_type="catalog", status="to_confirm", source_reference="Catalogue / NF P98-086 GNT"),
                "poisson": traced(0.35, "1", source_type="catalog", status="to_confirm", source_reference="NF P98-086"),
            },
        },
        {
            "ordre": 3,
            "fonction": "Couche de forme — mâchefer homogène",
            "fonction_structurale": "autre",
            "materiau": "Mâchefer 0/40",
            "famille": "MACHEFER",
            "material_family": "MACHEFER",
            "normative_model": None,
            "epaisseur": 52,
            "unite": "cm",
            "module": float(eeq_mpa),
            "poisson": 0.35,
            "interface_inf": "collé",
            "justification": "Eeq homogène — étude de sensibilité, à caler par planche d'essai. Pas une GNT NF EN 13285.",
            "meta": {
                "epaisseur": traced(52, "cm", source_type="document", source_reference="Étude P2 RIOM"),
                "module": traced(
                    float(eeq_mpa),
                    "MPa",
                    source_type="assumed",
                    source_reference="Étude de sensibilité Eeq (pas EV2, pas module PF)",
                    status="to_confirm",
                ),
                "poisson": traced(0.35, "1", source_type="catalog", status="to_confirm", source_reference="NF P98-086"),
            },
        },
        {
            "ordre": 4,
            "fonction": "Arase",
            "fonction_structurale": "non_structural",
            "materiau": "Arase PST2/AR1",
            "famille": "arase",
            "epaisseur": None,
            "module": 30,
            "poisson": 0.35,
            "justification": "Demi-espace E = 30 MPa (Young de calcul de l'arase, distinct de la classe PF visée)",
            "meta": {
                "module": traced(
                    30,
                    "MPa",
                    source_type="assumed",
                    source_reference="Arase PST2/AR1 — E Young = 30 MPa (≠ EV2)",
                    status="provisional",
                ),
                "poisson": traced(0.35, "1", source_type="catalog", status="to_confirm", source_reference="NF P98-086"),
            },
        },
    ]


def riom_dce_layers(*, eeq_mpa: float = 150.0, e_fondation_mpa: float = 200.0) -> list[dict]:
    """DCE : 5 cm BBME3, 15 cm GNT de base, 18 cm GNT de fondation, 40 cm de mâchefer.

    Les épaisseurs sont celles du DCE. E de la GNT de base reste 200 MPa.
    E de la fondation est un paramètre explicite, 200 MPa par défaut.
    """
    layers = riom_layers(eeq_mpa=eeq_mpa)
    base = layers[1]
    base["fonction"] = "Couche de base"
    base["justification"] = "GNT de base du DCE — module conventionnel 200 MPa conservé"
    forme = layers[2]
    forme["epaisseur"] = 40
    forme["justification"] = "Mâchefer 40 cm du DCE — Eeq hypothèse, pas une mesure"
    fondation = {
        "ordre": 3,
        "fonction": "Couche de fondation",
        "fonction_structurale": "autre",
        "materiau": "GNT 0/31,5",
        "famille": "GNT/Sols",
        "epaisseur": 18,
        "unite": "cm",
        "module": float(e_fondation_mpa),
        "poisson": 0.35,
        "interface_inf": "collé",
        "justification": (
            "GNT de fondation du DCE, 18 cm. Module passé explicitement. "
            "Le tableau D.2 ne s'applique que si une catégorie CG est retenue."
        ),
    }
    forme["ordre"] = 4
    layers[3]["ordre"] = 5
    return [layers[0], base, fondation, forme, layers[3]]


def riom_plateforme_equivalente_layers(*, e_plateforme_mpa: float) -> list[dict]:
    """BBME3 + GNT 15 cm sur un demi-espace. Le demi-espace n'est pas un Eeq de mâchefer."""
    layers = riom_layers()
    layers[1]["fonction"] = "Réglage supérieur"
    arase = layers[3]
    arase["module"] = float(e_plateforme_mpa)
    arase["materiau"] = "Plateforme équivalente"
    arase["justification"] = (
        "Demi-espace de sensibilité. Ce n'est pas le module Dynaplaque "
        "et ce n'est pas le mâchefer."
    )
    return [layers[0], layers[1], arase]


def riom_platform() -> dict:
    return {
        "arase": {
            "E": 30,
            "module": 30,
            "module_source": "explicit",
            "materiau": "PST2/AR1",
        },
        "couche_de_forme": {
            "materiau": "Mâchefer 0/40",
            "material_family": "MACHEFER",
            "normative_model": None,
            "epaisseur_cm": 52,
        },
        "plateforme": {
            "tete_plateforme": "sommet mâchefer",
            "niveau": "sommet mâchefer",
            "classe_plateforme": None,
            "classe_plateforme_visee": "PF2qs",
            "EV2_objectif": 80,
            "EV2_plateforme": None,
            "EV2_plateforme_mesure": None,
            "module_plateforme_calcul": None,
            "commentaire": "Classe visée en tête de forme — n'écrase pas E arase = 30 MPa.",
        },
        "module_source": "explicit",
        "poisson": 0.35,
        "commentaire": (
            "arase.E = 30 MPa (Young du demi-espace). "
            "couche_de_forme = mâchefer 52 cm. "
            "tête_plateforme = sommet mâchefer. "
            "classe_plateforme_visee = PF2qs, EV2_objectif = 80 MPa. "
            "EV2_plateforme_mesure = None, module_plateforme_calcul = None. "
            "Le 30 MPa n'est ni EV2 ni module PF2/PF2qs. "
            "Aliases deprecated (lecture seule) : module_pf, classe_visee, ev2_objectif."
        ),
    }


def riom_params() -> dict:
    return {
        "charge_type": "jumelage_fr",
        "norme": "NF P98-086",
        "sensibilite": {
            "enabled": True,
            "layer_match": "machefer",
            "eeq_values_mpa": [60, 90, 120, 140, 150, 180, 200],
            "eeq_retenu_mpa": 150,
        },
    }


def riom_gel() -> dict:
    return {
        "ir": traced(115, "°C.j", source_type="document", source_reference="Hiver de référence étude RIOM"),
        "support_sensibilite": "tres_gelif",
        "an": traced(
            12,
            "(°C.j)^0.5 / m",
            source_type="assumed",
            source_reference="Hypothèse de modélisation An = 12 — à confirmer",
            status="to_confirm",
        ),
        "hn_m": traced(0.52, "m", source_type="document", source_reference="Épaisseur mâchefer 52 cm"),
        "qg": traced(0, "(°C.j)^0.5", source_type="assumed", source_reference="Support très gélif — Qg = 0 retenu explicitement", status="assumed"),
        "qm": traced(0, "(°C.j)^0.5", source_type="assumed", source_reference="Qm = 0 retenu explicitement (non calculé)", status="assumed"),
        "sol_a_assumed": True,
        "methode_conformite_retenue": None,
        "thermal_layers": [
            {
                "materiau": "Enrobé BBME3",
                "epaisseur_m": traced(0.05, "m", source_type="document", source_reference="5 cm"),
                "rho_d": traced(2350, "kg/m³", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 — BB"),
                "w_pct": traced(1, "%", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 — BB"),
                "lambda_u": traced(2.0, "W/(m·K)", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 kng BB"),
                "lambda_f": traced(2.1, "W/(m·K)", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 kg BB"),
                "coeff_ab": "BB",
            },
            {
                "materiau": "GNT 0/31,5",
                "epaisseur_m": traced(0.15, "m", source_type="document", source_reference="15 cm"),
                "rho_d": traced(2200, "kg/m³", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 — GNT"),
                "w_pct": traced(4, "%", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 — GNT"),
                "lambda_u": traced(1.8, "W/(m·K)", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 kng GNT"),
                "lambda_f": traced(2.0, "W/(m·K)", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 kg GNT"),
                "coeff_ab": "GNT",
            },
            {
                "materiau": "Support thermique (demi-espace Sol A)",
                "epaisseur_m": None,
                "rho_d": traced(1300, "kg/m³", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 — Sol A"),
                "w_pct": traced(32, "%", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 — Sol A"),
                "lambda_u": traced(1.1, "W/(m·K)", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 kng Sol A"),
                "lambda_f": traced(1.8, "W/(m·K)", source_type="catalog", status="to_confirm", source_reference="NF P98-086 Tableau G.9 kg Sol A"),
                "halfspace": True,
            },
        ],
        "ia_etude": traced(
            116.9,
            "°C.j",
            source_type="external_calculation",
            source_reference="Étude manuelle RIOM — modèle thermique numérique (Alizé), non le schéma simplifié NF",
            status="document",
        ),
    }

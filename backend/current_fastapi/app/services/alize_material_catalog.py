"""Catalogue matériau réutilisable — hors moteur de calcul.

Ces valeurs ne sont PAS lues par le solveur. Elles alimentent la DB
`alize_material_properties` puis, si l'utilisateur sélectionne une fiche,
un snapshot dans le calcul.

status = to_confirm : grandeurs typiques, à valider avant usage réglementaire.

Aucune valeur n'est promue en normative/verified tant que le PDF
NF P98-086:2019 n'a pas été recoupé.
"""

from __future__ import annotations

# Ancien MATERIAL_DEFAULTS : externalisé. Plus aucune application silencieuse.
CATALOG_FATIGUE_SEED: tuple[dict[str, object], ...] = (
    {"code": "BBSG2", "famille": "bitumineux", "e": 7000.0, "e10": 7000.0, "eps6": 100.0, "b": -0.2, "kc": 1.0, "sn": 0.25, "epaisseur_typique": 5.0},
    {"code": "BBSG3", "famille": "bitumineux", "e": 7000.0, "e10": 7000.0, "eps6": 100.0, "b": -0.2, "kc": 1.0, "sn": 0.25, "epaisseur_typique": 5.0},
    {"code": "BBME2", "famille": "bitumineux", "e": 11000.0, "e10": 11000.0, "eps6": 100.0, "b": -0.2, "kc": 1.0, "sn": 0.25, "epaisseur_typique": 6.0},
    {"code": "BBME3", "famille": "bitumineux", "e": 11000.0, "e10": 11000.0, "eps6": 100.0, "b": -0.2, "kc": 1.0, "sn": 0.25, "epaisseur_typique": 6.0},
    {"code": "GB3", "famille": "bitumineux", "e": 9000.0, "e10": 9000.0, "ratio_E10_E15": 1.30, "eps6": 100.0, "b": -0.2, "kc": 1.3, "sn": 0.30, "epaisseur_typique": 10.0},
    {"code": "GB4", "famille": "bitumineux", "e": 11000.0, "e10": 11000.0, "ratio_E10_E15": 1.30, "eps6": 100.0, "b": -0.2, "kc": 1.3, "sn": 0.30, "epaisseur_typique": 8.0},
    {"code": "EME2", "famille": "bitumineux", "e": 14000.0, "e10": 14000.0, "eps6": 100.0, "b": -0.2, "kc": 1.0, "sn": 0.25, "epaisseur_typique": 8.0},
    {"code": "BBTM", "famille": "bitumineux", "e": 5500.0, "e10": 5500.0, "eps6": 100.0, "b": -0.2, "kc": 1.0, "sn": 0.25, "epaisseur_typique": 4.0},
)

# E conventionnel de classe PF — règle GTR/Cerema, pas une fatigue.
PF_CONVENTIONAL_E_SEED: tuple[dict[str, object], ...] = (
    {"code": "PF1", "e": 20.0},
    {"code": "PF2", "e": 50.0},
    {"code": "PF2+", "e": 80.0},
    {"code": "PF2qs", "e": 80.0},
    {"code": "PF3", "e": 120.0},
    {"code": "PF4", "e": 200.0},
)

# Dette documentaire — pas une valeur matériau.
NF_P98_086_2019_DOC_DEBT = (
    "Qualification NF P98-086:2019 — Annexe D / E / G à réaliser dès disponibilité du document."
)

UNITS = {
    "e": "MPa",
    "e10": "MPa",
    "e15": "MPa",
    "e_theta": "MPa",
    "ratio_E10_E15": "1",
    "eps6": "µdéf",
    "b": "1",
    "kc": "1",
    "sn": "1",
    "epaisseur_typique": "cm",
}

# Jeu normatif 2019. N'est pas semé en base et n'est pas lu tant que le mode n'est pas choisi.
# E15 et ε6 sont des bornes de classe, pas une valeur de calcul.
NORMATIVE_BITUMINOUS_2019: dict[str, dict[str, object]] = {
    "GB3": {
        "e15_min": 9000.0,
        "e15_max": 11000.0,
        "eps6_min": 90.0,
        "eps6_max": 100.0,
        "b": -0.2,
        "sn": 0.3,
        "kc": 1.3,
        "ratio_e10_e15": 1.32,
        "minimum_sans_essai_autorise": True,
        "source_forfait": "NF P98-086:2019 Tableau D.7 — valeurs forfaitaires",
        "source_ratio": "NF P98-086:2019 Tableau D.11",
        "conditions": (
            "GB3, Tableau D.7 : E(15 °C) de 9 000 à 11 000 MPa, ε6 de 90 à 100 µdéf. "
            "b = −0,2, SN = 0,30 et kc = 1,3 sont forfaitaires. "
            "Le minimum de classe n'est pas un résultat d'essai. "
            "D.3.1.2 permet de le retenir pour une GB de classe 3 seulement avec une formulation de niveau 2 "
            "et le module de richesse minimal, et seulement si ce choix est explicite."
        ),
        "refus_minimum": "",
    },
    "GB4": {
        "e15_min": 11000.0,
        "e15_max": 14000.0,
        "eps6_min": 100.0,
        "eps6_max": 115.0,
        "b": -0.2,
        "sn": 0.3,
        "kc": 1.3,
        "ratio_e10_e15": 1.30,
        "minimum_sans_essai_autorise": False,
        "source_forfait": "NF P98-086:2019 Tableau D.7 — valeurs forfaitaires",
        "source_ratio": "NF P98-086:2019 Tableau D.11",
        "conditions": (
            "GB4, Tableau D.7 : E(15 °C) de 11 000 à 14 000 MPa, ε6 de 100 à 115 µdéf. "
            "b = −0,2, SN = 0,30 et kc = 1,3 sont forfaitaires. "
            "D.3.1.2 n'autorise le repli sur les minima, en l'absence d'essais, que pour les GB de classe 2 et 3 "
            "et les BBSG. La classe 4 n'y figure pas : E15 et ε6 doivent être choisis dans l'intervalle "
            "ou mesurés. Le ratio D.11 E10/E15 = 1,30 ne s'applique que si θeq = 15 °C est sélectionné."
        ),
        "refus_minimum": (
            "GB4 : le minimum de classe n'est pas retenu. "
            "Le repli sans essai du § D.3.1.2 ne couvre pas la classe 4."
        ),
    },
    "BBSG3": {
        "e15_min": 7000.0,
        "e15_max": 11000.0,
        "eps6_min": 100.0,
        "eps6_max": 130.0,
        "b": -0.2,
        "sn": 0.25,
        "kc": 1.1,
        "ratio_e10_e15": 1.33,
        "minimum_sans_essai_autorise": True,
        "source_forfait": "NF P98-086:2019 Tableau D.9 — classe 2 et 3, valeurs forfaitaires",
        "source_ratio": "NF P98-086:2019 Tableau D.11",
        "conditions": (
            "BBSG classe 2 et 3, Tableau D.9 : E(15 °C) de 7 000 à 11 000 MPa, ε6 de 100 à 130 µdéf. "
            "b = −0,2, SN = 0,25 et kc = 1,1 sont forfaitaires. "
            "D.3.4 : la méthode ne vérifie pas en fatigue les couches de roulement et de liaison. "
            "Le minimum de classe n'est pas un résultat d'essai."
        ),
        "refus_minimum": "",
    },
}


def _catalog_code(value: object) -> str:
    return str(value or "").strip().upper().replace(" ", "").replace("-", "")


def prepare_characterization(layer: dict | None, params: dict | None, materiau: str = "") -> tuple[dict, list[str]]:
    """Applique un mode seulement s'il est choisi. Sans mode, la fiche n'est pas modifiée.

    conventionnel : forfaits D.7/D.9, ratio D.11 uniquement si θeq = 15 °C est explicite.
    laboratoire : aucune substitution.
    """
    params = params or {}
    mode = str(params.get("mode_caracterisation") or "").strip().lower()
    if mode in {"", "fiche", "existant", "legacy", "fiche_existante"}:
        return layer or {}, []
    if mode in {"laboratoire", "labo"}:
        return layer or {}, [
            "Mode laboratoire : seules les caractéristiques saisies sont utilisées. "
            "Aucun forfait D.7, D.9 ou D.11 n'est substitué."
        ]
    if mode not in {"conventionnel", "normatif"}:
        return layer or {}, [
            f"Mode de caractérisation « {mode} » non reconnu. Aucune valeur normative n'est appliquée."
        ]
    code = _catalog_code(materiau or (layer or {}).get("materiau"))
    record = NORMATIVE_BITUMINOUS_2019.get(code)
    if record is None:
        return layer or {}, [
            f"Mode conventionnel : {code or materiau} n'a pas de fiche D.7, D.9 ou D.11 dans ce jeu. "
            "Les champs absents restent absents."
        ]
    out = dict(layer or {})
    notes = [str(record["conditions"])]
    for field in ("b", "sn", "kc"):
        if out.get(field) in (None, ""):
            out[field] = record[field]
            notes.append(f"{field} = {record[field]} — {record['source_forfait']}.")
        else:
            notes.append(
                f"{field} saisi ({out.get(field)}) conservé. Le forfait du tableau est {record[field]}."
            )
    if params.get("retenir_minimum_classe") is True:
        if not record["minimum_sans_essai_autorise"]:
            notes.append(str(record["refus_minimum"]))
        else:
            if out.get("e15") in (None, ""):
                out["e15"] = record["e15_min"]
                notes.append(
                    f"E15 retenu au minimum de classe {record['e15_min']} MPa. Ce n'est pas un résultat d'essai."
                )
            if out.get("eps6") in (None, ""):
                out["eps6"] = record["eps6_min"]
                notes.append(
                    f"ε6 retenu au minimum de classe {record['eps6_min']} µdéf. Ce n'est pas un résultat d'essai."
                )
    theta = params.get("temperature_equivalente_c")
    try:
        theta_num = float(theta) if theta not in (None, "") else None
    except (TypeError, ValueError):
        theta_num = None
    explicit_15 = theta_num == 15.0 or params.get("theta_eq_15") is True
    if explicit_15:
        e15 = out.get("e15")
        if e15 in (None, "") and out.get("e_theta") not in (None, ""):
            e15 = out.get("e_theta")
        if e15 not in (None, ""):
            ratio = float(record["ratio_e10_e15"])
            if out.get("e10") in (None, ""):
                out["e10"] = float(e15) * ratio
                notes.append(
                    f"E10 = E15 × {ratio:g} ({record['source_ratio']}), "
                    "température équivalente 15 °C choisie explicitement."
                )
            if out.get("e_theta") in (None, ""):
                out["e_theta"] = float(e15)
                notes.append("Eθ = E15, hypothèse θeq = 15 °C choisie explicitement.")
        else:
            notes.append("θeq = 15 °C est choisi, mais E15 est absent : le ratio D.11 n'est pas appliqué.")
    else:
        notes.append("Température équivalente 15 °C non sélectionnée : le ratio D.11 n'est pas appliqué.")
    return out, notes

"""Vérification RIOM P2 : module minimal, portances et gel.

Les déformations viennent du moteur multicouche existant.
Les quantités de gel viennent des équations déjà codées.
Aucune propriété thermique de mâchefer n'est inventée.
"""

from __future__ import annotations

from typing import Any

from app.services.alize_familles import evaluate_vertical_criteria
from app.services.alize_gel import compute_ia_simplifiee, compute_qng
from app.services.alize_mecanique import compute_mecanical_strains
from app.services.alize_reglementaire import compute_eps_z_adm
from app.services.alize_riom_case import riom_layers, riom_params
from app.services.alize_riom_substitution import _platform_with_e
from app.services.alize_sensibilite import find_smallest_above_threshold
from app.services.frost_materials import library_properties
from app.services.frost_platform import compute_qpf, qg_configuration_b, qg_configuration_c
from app.services.frost_thermal_solver import propagate_frost


G2_PRO = {
    "document": "G2 PRO-ind0.pdf",
    "dossier": "E25jpe5854B_G2PRO-ind0",
    "pages": "42 à 44",
    "pdf_present_dans_ralab": False,
    "pl_par_jour": "30 à 50",
    "duree_ans": 20,
    "croissance_pct": 0,
    "cam_chaussee_souple": 0.2,
    "arase": "PST2/AR1",
    "ir_c_j": 115,
    "support": "très gélif",
    "machefers_couche_de_forme": True,
    "ia_structure_reference_enrobe_c_j": 133,
    "ia_variante_c_j": None,
    "statut": "donnée du document, non recalculée par RaLab",
}

# Grille lue dans SBA_Riom_Portances.xlsx. Ce n'est pas le rapport original
# ni le tableau « SBA Comparatif portances », absents de l'arborescence.
PORTANCES_CLASSEUR = {
    "source": "SBA_Riom_Portances.xlsx",
    "provenance": "non_verifie",
    "norme": "NF P 94-117-2",
    "grandeur": "module Dynaplaque",
    "critere_mpa": 80.0,
    "campagnes": ("J+3", "J+7", "J+9", "J+11", "J+14", "J+18"),
    "points": {
        "P01": (56, 70, 81, 80, 81, 82),
        "P02": (56, 71, 85, 82, 85, 86),
        "P03": (60, 73, 86, 87, 89, 91),
        "P04": (65, 79, 98, 96, 97, 99),
        "P05": (63, 76, 93, 92, 91, 94),
        "P06": (71, 87, 101, 98, 100, 105),
        "P07": (73, 85, 99, 100, 101, 104),
        "P08": (59, 71, 87, 84, 86, 89),
        "P09": (61, 70, 84, 81, 82, 85),
        "P10": (55, 67, 81, 78, 79, 83),
        "P11": (56, 67, 86, 83, 85, 87),
        "P12": (59, 73, 86, 85, 88, 92),
        "P13": (55, 70, 84, 82, 83, 88),
        "P14": (66, 80, 97, 95, 94, 99),
        "P15": (67, 79, 94, 95, 95, 100),
        "P16": (56, 69, 80, 80, 81, 86),
        "P17": (56, 70, 81, 80, 79, 87),
        "P18": (58, 70, 83, 83, 84, 86),
        "P19": (58, 70, 84, 82, 83, 89),
    },
}

SGP_PENTE = 0.4
IR_C_J = 115.0
# Coefficient des exemples déjà codés de l'équation 14 et du Qng. Ce n'est pas une mesure sur VERNEA.
AP_EXEMPLE_NORMATIF = 12.0
# Toute pente > 1 sélectionne la même branche. 1,5 n'est pas une pente mesurée.
PG_SGT = 1.5
PROVENANCES = ("mesure", "corrige", "interprete", "simule", "non_verifie")


def control_campaign(values: list[float | None], *, critere_mpa: float = 80.0) -> dict[str, Any]:
    """Moyenne, extrêmes et conformes. Les absences restent visibles."""
    present = [float(value) for value in values if value is not None]
    missing = len(values) - len(present)
    if not present:
        return {
            "n": len(values),
            "n_mesures": 0,
            "manquants": missing,
            "moyenne_mpa": None,
            "min_mpa": None,
            "max_mpa": None,
            "n_conformes": 0,
            "tous_conformes": False,
        }
    conformes = sum(1 for value in present if value >= critere_mpa)
    return {
        "n": len(values),
        "n_mesures": len(present),
        "manquants": missing,
        "moyenne_mpa": round(sum(present) / len(present), 1),
        "min_mpa": min(present),
        "max_mpa": max(present),
        "n_conformes": conformes,
        "tous_conformes": conformes == len(present) and missing == 0,
    }


def validation_chantier_autorisee(provenance: str) -> bool:
    """Seule une série mesurée et identifiée comme telle peut valider le chantier."""
    return provenance == "mesure"


def compare_portance_sources(sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare des grilles de mêmes points. Une simulation ne devient pas une mesure."""
    signatures: dict[tuple, list[str]] = {}
    series = []
    for source in sources:
        provenance = str(source.get("provenance") or "")
        if provenance not in PROVENANCES:
            raise ValueError(f"Provenance inconnue : {provenance}")
        points = source.get("points") or {}
        signature = tuple(
            (name, tuple(points[name]))
            for name in sorted(points)
        )
        signatures.setdefault(signature, []).append(str(source.get("source")))
        campaigns = []
        names = list(source.get("campagnes") or [])
        width = len(names)
        for index, campagne in enumerate(names):
            column = [row[index] if index < len(row) else None for row in points.values()]
            campaigns.append({"campagne": campagne, **control_campaign(column, critere_mpa=float(source.get("critere_mpa") or 80))})
        series.append(
            {
                "source": source.get("source"),
                "provenance": provenance,
                "validation_chantier": validation_chantier_autorisee(provenance),
                "campagnes": campaigns,
            }
        )
    identical = [names for names in signatures.values() if len(names) > 1]
    return {
        "series": series,
        "series_identiques": identical,
        "validation_chantier": any(row["validation_chantier"] for row in series),
    }


def portances_riom() -> dict[str, Any]:
    """Le classeur local est contrôlé. Il n'est pas promu au rang de mesure originale."""
    report = compare_portance_sources([PORTANCES_CLASSEUR])
    note = {
        "J+3": (60.5, 55.0, 73.0),
        "J+7": (73.5, 67.0, 87.0),
        "J+9": (87.9, 80.0, 101.0),
        "J+11": (86.5, 78.0, 100.0),
        "J+14": (87.5, 79.0, 101.0),
        "J+18": (91.2, 82.0, 105.0),
    }
    ecarts = []
    for row in report["series"][0]["campagnes"]:
        reference = note[row["campagne"]]
        ecarts.append(
            {
                "campagne": row["campagne"],
                "classeur": (row["moyenne_mpa"], row["min_mpa"], row["max_mpa"]),
                "note_arrondie": reference,
                "meme_serie_arrondie": (
                    round(row["moyenne_mpa"], 1) == reference[0]
                    and row["min_mpa"] == reference[1]
                    and row["max_mpa"] == reference[2]
                ),
            }
        )
    return {
        "controle": report,
        "comparaison_note": ecarts,
        "sources_absentes": [
            "SBA Comparatif portances.xlsx",
            "rapport original de planche",
            "SBA_Riom_Portances(1).xlsx",
            "SBA_Riom_Portances_Simulation_Homogeneisee.xlsx",
        ],
        "conclusion": (
            "La note reprend, arrondie, le classeur SBA_Riom_Portances.xlsx. "
            "Ce classeur reste non vérifié : le tableau de laboratoire et le rapport original "
            "ne sont pas dans RaLab. Aucune validation de chantier n'est autorisée. "
            "Le classeur de simulation n'est pas dans les fichiers lus, et il ne serait pas une mesure."
        ),
    }


def _surface_udef(eeq: float) -> float:
    layers = riom_layers(eeq_mpa=eeq)
    mech = compute_mecanical_strains(
        layers=layers,
        platform=_platform_with_e(30.0),
        params=riom_params(),
    )
    verdict = evaluate_vertical_criteria(layers=layers, points=mech["points_calcul"], ne=73_000)
    return float(verdict["plateforme"]["valeur_udef"])


def module_minimal_cam_02() -> dict[str, Any]:
    """Plus petit Eeq dont εz en surface de forme respecte l'équation 29."""
    adm = compute_eps_z_adm(ne=73_000)
    limit = float(adm["valeur_admissible"])
    found = find_smallest_above_threshold(_surface_udef, limit=limit, lo=40.0, hi=250.0, steps=18)
    return {
        "critere": "surface de la couche de forme, CAM = 0,2, équation 29",
        "eps_z_adm": round(limit, 1),
        "Eeq_min_mpa": None if found["x"] is None else round(float(found["x"]), 2),
        "eps_z_au_seuil": None if found["value"] is None else round(float(found["value"]), 2),
        "atteint": found["atteint"],
        "note": found["note"],
        "Eeq_150_mpa": {
            "nature": "hypothèse de calcul retenue dans le modèle",
            "mesure": False,
            "retrocalcul": False,
            "eps_z_surface": round(_surface_udef(150.0), 2),
        },
    }


def _pavement_layers(gnt_m: float) -> list[dict]:
    return [
        {"materiau": "BBME3", "epaisseur_m": 0.05, "coeff_ab": "BBME"},
        {"materiau": "GNT 0/31,5", "epaisseur_m": gnt_m, "coeff_ab": "GNT"},
    ]


def _gel_row(
    *,
    cas: str,
    classification: str,
    statut: str,
    qng: float,
    qg: float,
    qm: float,
    layers: list[dict],
    retenu: bool,
) -> dict[str, Any]:
    qpf = qng + qg + qm
    ia = compute_ia_simplifiee(qpf=qpf, thermal_layers=layers)
    ia_value = float(ia["IA"]["value"])
    return {
        "cas": cas,
        "classification_machefer": classification,
        "statut_hypothese": statut,
        "Qng": round(qng, 3),
        "Qg": round(qg, 3),
        "Qm": round(qm, 3),
        "QPF": round(qpf, 3),
        "IS": round(float(ia["IS"]["value"]), 2),
        "IA": round(ia_value, 2),
        "IR": IR_C_J,
        "IA_superieur_ou_egal_IR": ia_value + 1e-9 >= IR_C_J,
        "retenu": retenu,
        "conclusion": "favorable" if retenu and ia_value >= IR_C_J else "non déclaré favorable",
    }


def equation_14_hp(hp_m: float, *, ap: float = AP_EXEMPLE_NORMATIF) -> dict[str, Any]:
    """Configuration c : couche SGp d'épaisseur hp sur support SGt."""
    return qg_configuration_c(ap=ap, hp_m=hp_m, pp=SGP_PENTE, pg=PG_SGT)


def gel_cas() -> dict[str, Any]:
    """SGp sur SGt par l'équation 14. hp est l'épaisseur de mâchefers, pas zéro."""
    limites = [equation_14_hp(hp) for hp in (0.0, 0.20, 0.40, 0.52)]
    qg_52 = equation_14_hp(0.52)
    qg_40 = equation_14_hp(0.40)
    qg_equation_13 = qg_configuration_b(PG_SGT)
    qng_52 = float(compute_qng(an=AP_EXEMPLE_NORMATIF, hn_m=0.52)["value"])
    qng_40 = float(compute_qng(an=AP_EXEMPLE_NORMATIF, hn_m=0.40)["value"])
    qpf_52 = compute_qpf(an=0.0, hn_m=0.0, qg=float(qg_52["value"]), qm=0.0)
    rows = [
        _gel_row(
            cas="DCE — 40 cm de mâchefers classés SGp",
            classification="F6, SGp indicatif, p = 0,4 mm/(°C·h)^0,5",
            statut="hypothèse : Ap = 12, coefficient des exemples normatifs, pas une mesure VERNEA",
            qng=0.0,
            qg=float(qg_40["value"]),
            qm=0.0,
            layers=_pavement_layers(0.33),
            retenu=True,
        ),
        _gel_row(
            cas="Variante — 52 cm de mâchefers classés SGp",
            classification="F6, SGp indicatif, p = 0,4 mm/(°C·h)^0,5",
            statut="hypothèse : Ap = 12, coefficient des exemples normatifs, pas une mesure VERNEA",
            qng=0.0,
            qg=float(qg_52["value"]),
            qm=0.0,
            layers=_pavement_layers(0.15),
            retenu=True,
        ),
        _gel_row(
            cas="Variante — SGn avec An = 12",
            classification="SGn",
            statut="conditionnel, non justifié : aucun essai ne classe les mâchefers SGn",
            qng=qng_52,
            qg=float(qg_equation_13["value"]),
            qm=0.0,
            layers=_pavement_layers(0.15),
            retenu=False,
        ),
    ]
    try:
        library_properties("MACHEFER")
        bibliotheque = "présent"
    except ValueError as exc:
        bibliotheque = str(exc)
    return {
        "ir": IR_C_J,
        "equation_14": {
            "formule": "protection = Ap·hp²/(hp+0,10) ; si pg > 1, Qg = protection plafonnée à min(4, 1/pp)",
            "Ap": AP_EXEMPLE_NORMATIF,
            "Ap_statut": (
                "Le tableau C.9 donne A = 12 pour plusieurs sols non traités. "
                "Le mâchefer n'y figure pas. Ce coefficient est une hypothèse, pas une mesure VERNEA. "
                "À hp = 0,52 m, Qg est plafonné dès que Ap atteint 5,73."
            ),
            "pp": SGP_PENTE,
            "pg": PG_SGT,
            "pg_statut": "représentant de la branche pg > 1, pas une pente mesurée",
            "Qm": 0.0,
            "Qm_reference": "§6.2.1.5 — structure avec seulement 5 cm de couche liée",
            "Qng": 0.0,
            "Qng_motif": "aucune couche SGn justifiée",
            "limites_hp": [
                {
                    "hp_m": row["hp_m"],
                    "protection": round(row["protection"], 4),
                    "seuil": round(row["seuil"], 4),
                    "Qg": round(row["value"], 4),
                    "branche": row["branche"],
                }
                for row in limites
            ],
            "Qg_hp_0_52": round(float(qg_52["value"]), 4),
            "protection_hp_0_52": round(float(qg_52["protection"]), 4),
            "Ap_a_partir_duquel_Qg_est_plafonne": round(2.5 / (0.52 ** 2 / 0.62), 3),
            "QPF_equation_17": round(float(qpf_52["Qpf"]), 4),
            "equation_13_sur_le_support": round(float(qg_equation_13["value"]), 4),
            "equation_13_non_utilisee": True,
        },
        "sgp": {
            "pente": SGP_PENTE,
            "configuration": "c",
            "branche": qg_52["branche"],
            "hp_m": 0.52,
            "hn_m": 0.0,
            "motif_hn": (
                "Les 52 cm sont la couche SGp de l'équation 14 : ils fournissent Qg, "
                "ils ne sont pas une épaisseur SGn. Qng reste nul."
            ),
        },
        "qm": "0, selon le §6.2.1.5 pour une structure qui ne comporte que 5 cm de couche liée.",
        "moteur_1d": {
            "machefer_dans_la_bibliotheque": False,
            "message": bibliotheque,
            "consequence": (
                "Aucune propriété thermique mesurée du mâchefer n'est introduite. "
                "Les scénarios 1D de la variante sont des analogies de familles déjà dans la bibliothèque."
            ),
        },
        "qng_si_an12": {"hn_0_52_m": round(qng_52, 3), "hn_0_40_m": round(qng_40, 3), "retenu": False},
        "lignes": rows,
        "conformite_variante": False,
    }


def _analogie(code: str, epaisseur_m: float, *, nom: str) -> dict[str, Any]:
    props = library_properties(code)
    return {
        "materiau": nom,
        "epaisseur_m": epaisseur_m,
        "rho": props["rho"],
        "w_pct": props["w_pct"],
        "lambda_ng": props["lambda_ng"],
        "lambda_g": props["lambda_g"],
        "analogie": code,
        "mesure": False,
    }


def _propager(layers: list[dict], *, zpf_m: float, qpf: float, t_end_days: float = 70.0, dt_days: float = 0.005) -> dict[str, Any]:
    out = propagate_frost(layers, zpf_m=zpf_m, qpf=qpf, t_end_days=t_end_days, dt_days=dt_days)
    return {
        "statut": out.get("status"),
        "IA": None if out.get("ia_c_j") is None else round(float(out["ia_c_j"]), 2),
        "IS": None if out.get("is_c_j") is None else round(float(out["is_c_j"]), 2),
        "temps_j": None if out.get("temps_j") is None else round(float(out["temps_j"]), 2),
        "zgel_m": None if out.get("zgel_m") is None else round(float(out["zgel_m"]), 3),
        "zpf_m": zpf_m,
        "QPF": qpf,
    }


def _colonne_normative(dessus: list[dict], zpf_m: float) -> list[dict]:
    """Chaussée au-dessus de la plateforme, puis le support. La forme reste dans QPF."""
    hauteur = round(sum(float(layer["epaisseur_m"]) for layer in dessus), 6)
    if abs(hauteur - zpf_m) > 1e-6:
        raise ValueError(f"La chaussée au-dessus de la plateforme fait {hauteur} m, pas {zpf_m} m.")
    return [*dessus, {"materiau": "SOL_A", "epaisseur_m": 40.0}]


def _coupe(nom: str, dessus: list[dict], *, forme: dict, zpf_m: float) -> dict[str, Any]:
    profondeur = 0.0
    lignes = []
    for layer in dessus:
        bas = profondeur + float(layer["epaisseur_m"])
        lignes.append({
            "materiau": layer["materiau"],
            "de_m": round(profondeur, 3),
            "a_m": round(bas, 3),
            "dans_QPF": False,
            "dans_modele_1d": True,
        })
        profondeur = bas
    lignes.append({
        "materiau": forme["materiau"],
        "de_m": round(zpf_m, 3),
        "a_m": round(zpf_m + float(forme["epaisseur_m"]), 3),
        "dans_QPF": True,
        "dans_modele_1d": False,
        "role": forme["role"],
    })
    lignes.append({
        "materiau": "Sol très gélif",
        "de_m": round(zpf_m + float(forme["epaisseur_m"]), 3),
        "a_m": None,
        "dans_QPF": False,
        "dans_modele_1d": True,
        "z_1d_m": zpf_m,
        "role": "support physique sous la forme ; dans le modèle 1D normatif il commence à la plateforme",
    })
    return {"cas": nom, "zpf_m": zpf_m, "lignes": lignes}


def reference_g2_pro() -> dict[str, Any]:
    """G2 PRO. Les 40 cm de forme entrent dans QPF, pas une seconde fois sous la plateforme."""
    dessus = [
        {"materiau": "BBME", "epaisseur_m": 0.05},
        {"materiau": "GNT", "epaisseur_m": 0.15},
        {"materiau": "GNT", "epaisseur_m": 0.18},
    ]
    qng = float(compute_qng(an=AP_EXEMPLE_NORMATIF, hn_m=0.40)["value"])
    normative = _colonne_normative(dessus, 0.38)
    propagation = _propager(normative, zpf_m=0.38, qpf=qng)
    avec_forme = [
        *dessus,
        {"materiau": "GNT", "epaisseur_m": 0.40},
        {"materiau": "SOL_A", "epaisseur_m": 40.0},
    ]
    double = _propager(avec_forme, zpf_m=0.38, qpf=qng)
    arase = _propager(avec_forme, zpf_m=0.78, qpf=qng)
    return {
        "structure": "5 cm BBME + 15 cm GNT base + 18 cm GNT fondation + 40 cm GNT forme + sol très gélif",
        "zpf_m": 0.38,
        "zpf_motif": "plateforme = surface de la couche de forme",
        "classification_forme": (
            "La GNT 0/60 n'est pas une classe GTR. La traiter en SGn avec An = 12 "
            "reprend le coefficient du tableau C.9 pour des sols non traités, déjà utilisé "
            "dans les cas de référence du moteur. Le PDF de la G2 n'est pas dans RaLab : "
            "cette classe n'y est pas lue."
        ),
        "Qng_hypothese": round(qng, 3),
        "Qg": 0.0,
        "Qm": 0.0,
        "QPF": round(qng, 3),
        "coupe": _coupe(
            "G2 PRO",
            dessus,
            forme={"materiau": "GNT 0/60 forme", "epaisseur_m": 0.40, "role": "Qng, hors maillage 1D"},
            zpf_m=0.38,
        ),
        "propagation": propagation,
        "double_comptage": {"retenu": False, "propagation": double, "zpf_arase_m": 0.78, "arase": arase},
        "IA_annoncee_g2": 133.0,
        "ecart_annonce": None if propagation["IA"] is None else round(propagation["IA"] - 133.0, 2),
        "calage": False,
        "hypotheses": (
            "Colonne 1D : 38 cm de chaussée puis sol A. "
            "Les 40 cm de forme ne sont que dans QPF = 3,84, sous l'hypothèse An = 12. "
            "Le solveur n'est pas calé sur 133."
        ),
    }


def thermique_variante() -> dict[str, Any]:
    """QPF porte les 52 cm. Le modèle 1D ne porte que les 20 cm de chaussée et le support."""
    qg = float(equation_14_hp(0.52)["value"])
    qpf = float(compute_qpf(an=0.0, hn_m=0.0, qg=qg, qm=0.0)["Qpf"])
    dessus = [
        {"materiau": "BBME", "epaisseur_m": 0.05},
        {"materiau": "GNT", "epaisseur_m": 0.15},
    ]
    normative = _colonne_normative(dessus, 0.20)
    simplifiee = compute_ia_simplifiee(qpf=qpf, thermal_layers=_pavement_layers(0.15))
    propagation = _propager(normative, zpf_m=0.20, qpf=qpf)
    melange = []
    for code in ("GNT", "SOL_A"):
        layers = [*dessus, _analogie(code, 0.52, nom=f"mâchefer analogie {code}"), {"materiau": "SOL_A", "epaisseur_m": 40.0}]
        run = _propager(layers, zpf_m=0.20, qpf=qpf)
        melange.append({"analogie": code, "retenu": False, "mesure": False, **run})
    au_dessus = [
        *dessus,
        _analogie("GNT", 0.52, nom="mâchefer analogie GNT"),
        {"materiau": "SOL_A", "epaisseur_m": 40.0},
    ]
    controle_sous_la_forme = _propager(au_dessus, zpf_m=0.72, qpf=qpf)
    qng = float(compute_qng(an=AP_EXEMPLE_NORMATIF, hn_m=0.52)["value"])
    sgn = _propager(normative, zpf_m=0.20, qpf=qng)
    return {
        "QPF": qpf,
        "zpf_m": 0.20,
        "coupe": _coupe(
            "Variante",
            dessus,
            forme={"materiau": "Mâchefer SGp", "epaisseur_m": 0.52, "role": "Qg équation 14, hors maillage 1D"},
            zpf_m=0.20,
        ),
        "simplifiee": {
            "It": round(float(simplifiee["It"]["value"]), 3),
            "h_m": round(float(simplifiee["h_m"]["value"]), 3),
            "a": round(float(simplifiee["a"]["value"]), 3),
            "b": round(float(simplifiee["b"]["value"]), 3),
            "IS": round(float(simplifiee["IS"]["value"]), 2),
            "IA": round(float(simplifiee["IA"]["value"]), 2),
        },
        "propagation": propagation,
        "melange_non_retenu": melange,
        "controle_sous_la_forme": {"retenu": False, "zpf_m": 0.72, "mesure": False, **controle_sous_la_forme},
        "sgn_conditionnel": {"retenu": False, "QPF": round(qng, 3), "propagation": sgn},
        "IA": propagation["IA"],
        "IR": IR_C_J,
        "couvre_IR": bool(propagation["IA"] is not None and propagation["IA"] >= IR_C_J),
    }


def qpf_minimal_pour_ir(layers: list[dict], *, zpf_m: float, ir: float = IR_C_J) -> dict[str, Any]:
    """Plus petit QPF dont l'IA 1D atteint IR. La géométrie n'est pas modifiée."""
    def ia_de(qpf: float) -> float | None:
        run = _propager(layers, zpf_m=zpf_m, qpf=qpf)
        if run["statut"] != "calculated":
            return None
        return float(run["IA"])

    lo = 0.5
    hi = 2.5
    ia_hi = ia_de(hi)
    while ia_hi is not None and ia_hi < ir and hi < 20.0:
        hi = min(20.0, hi * 1.5)
        ia_hi = ia_de(hi)
    if ia_hi is None or ia_hi < ir:
        return {"atteint": False, "QPF": None, "IA": ia_hi}
    for _ in range(12):
        mid = 0.5 * (lo + hi)
        ia_mid = ia_de(mid)
        if ia_mid is not None and ia_mid >= ir:
            hi = mid
            ia_hi = ia_mid
        else:
            lo = mid
    return {"atteint": True, "QPF": round(hi, 3), "IA": None if ia_hi is None else round(ia_hi, 2)}


def sensibilite_gel() -> dict[str, Any]:
    variante = thermique_variante()
    dessus = [
        {"materiau": "BBME", "epaisseur_m": 0.05},
        {"materiau": "GNT", "epaisseur_m": 0.15},
    ]
    colonne = _colonne_normative(dessus, 0.20)
    seuil = qpf_minimal_pour_ir(colonne, zpf_m=0.20)
    fin = _propager(colonne, zpf_m=0.20, qpf=2.5, dt_days=0.0025)
    epaisseurs = []
    for hp in (0.20, 0.28, 0.40, 0.52, 0.70):
        qg = equation_14_hp(hp)
        epaisseurs.append({"hp_m": hp, "Qg": round(float(qg["value"]), 3), "QPF": round(float(qg["value"]), 3)})
    return {
        "IA_QPF_2_5": variante["IA"],
        "QPF_minimal_IR_115": seuil,
        "position_plateforme": {
            "retenue_m": 0.20,
            "IA": variante["IA"],
            "controle_a_0_72_non_retenu": variante["controle_sous_la_forme"]["IA"],
        },
        "convergence_dt": {
            "IA_dt_0_005": variante["propagation"]["IA"],
            "IA_dt_0_0025": fin["IA"],
        },
        "plafonnement_Qg": epaisseurs,
        "sgn_conditionnel_IA": variante["sgn_conditionnel"]["propagation"]["IA"],
    }


def _colonne_variante() -> list[dict]:
    return _colonne_normative(
        [
            {"materiau": "BBME", "epaisseur_m": 0.05},
            {"materiau": "GNT", "epaisseur_m": 0.15},
        ],
        0.20,
    )


def cloture_gel() -> dict[str, Any]:
    """Cas limite SGp et série SGn. Aucune conformité n'est déclarée."""
    colonne = _colonne_variante()
    qg_limite = qg_configuration_c(ap=AP_EXEMPLE_NORMATIF, hp_m=0.52, pp=0.25, pg=PG_SGT)
    qpf4 = float(qg_limite["value"])
    simplifiee = compute_ia_simplifiee(qpf=qpf4, thermal_layers=_pavement_layers(0.15))
    un_d = _propager(colonne, zpf_m=0.20, qpf=qpf4)
    serie = []
    for an in (11.0, 11.95, 12.0, 13.0, 14.0):
        qng = float(compute_qng(an=an, hn_m=0.52)["value"])
        run = _propager(colonne, zpf_m=0.20, qpf=qng)
        serie.append({
            "An": an,
            "domaine": "coefficient du tableau C.9 déjà utilisé" if an == 12.0 else "hors ligne démontrée du tableau C.9",
            "QPF": round(qng, 3),
            "IA": run["IA"],
            "IS": run["IS"],
            "retenu": False,
        })
    ia12 = next(row["IA"] for row in serie if row["An"] == 12.0)
    marge = None if ia12 is None else round(ia12 - IR_C_J, 2)
    bande_1_pct = round(0.01 * IR_C_J, 2)
    return {
        "classement": {
            "annexe": "NF P 98-086:2019, C.3.1.5",
            "texte_dans_le_depot": False,
            "sans_essai": "F6 indicatif SGp, p = 0,4 mm/(°C·h)^0,5, Qg plafonné à 2,5",
            "essai": "NF P 98-234-2. p ≤ 0,05 sort de l'équation 13. 0,05 < p ≤ 0,25 peut donner Qg = 4.",
            "donnees_vernea": (
                "Aucune pente de gonflement, classe SGn/SGp mesurée, rapport de qualification "
                "ni condition de maturation n'est dans RaLab. La planche du 28/09/2026 est une portance."
            ),
        },
        "sgp_qpf_4": {
            "retenu": False,
            "motif": "Limite favorable d'un SGp mesuré avec p ≤ 0,25. Ce n'est pas la pente indicative 0,4.",
            "Qg": round(qpf4, 3),
            "QPF": round(qpf4, 3),
            "IA_simplifiee": round(float(simplifiee["IA"]["value"]), 2),
            "IA_1d": un_d["IA"],
            "sous_IR": bool(un_d["IA"] is not None and un_d["IA"] < IR_C_J),
        },
        "sgn": serie,
        "an_12": {
            "IA": ia12,
            "marge_c_j": marge,
            "bande_qualification_1_pct_c_j": bande_1_pct,
            "marge_defendable": bool(marge is not None and marge > bande_1_pct),
        },
        "ecart_g2": {
            "IA_ralab": 139.72,
            "IA_g2": 133.0,
            "ecart_c_j": 6.72,
            "ecart_relatif": round(6.72 / 133.0, 4),
            "combronde_relatif": -0.0085,
            "athenza_relatif": 0.0174,
            "calage": False,
        },
        "caracteristiques_indispensables": [
            "pente de gonflement NF P 98-234-2, en mm/(°C·h)^0,5",
            "classe qui en résulte : SGn, SGp ou SGt",
            "conditions de confection et de maturation de l'éprouvette",
            "identification du lot VERNEA et du rapport de qualification",
            "si SGn est revendiqué : coefficient An applicable à ce matériau, pas une valeur choisie",
        ],
        "conformite": False,
    }


def synthese_riom() -> dict[str, Any]:
    gel = gel_cas()
    return {
        "g2_pro": G2_PRO,
        "module_minimal": module_minimal_cam_02(),
        "portances": portances_riom(),
        "gel": gel,
        "conformite_variante": False,
        "motif_conformite": (
            "La variante n'est pas déclarée conforme. "
            "Le module de 150 MPa reste une hypothèse. "
            "Le gel en classement SGp indicatif ne couvre pas IR = 115 °C·j. "
            "Le scénario CAM = 1,0 dépasse les critères de GNT et de plateforme."
        ),
    }

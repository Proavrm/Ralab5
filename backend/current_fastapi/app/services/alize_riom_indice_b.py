"""Cas archivé de la note indice B. Le solveur et la géométrie ne sont pas modifiés."""

from __future__ import annotations

from typing import Any

from app.services.alize_familles import evaluate_vertical_criteria
from app.services.alize_gel import compute_ia_simplifiee, compute_qng
from app.services.alize_mecanique import compute_mecanical_strains
from app.services.alize_reglementaire import compute_eps_z_adm, compute_ne, compute_npl
from app.services.alize_riom_case import RIOM_TRAFFIC, riom_layers, riom_params, riom_platform
from app.services.alize_riom_verification import (
    gel_cas,
    module_minimal_cam_02,
    portances_riom,
)
from app.services.alize_sensibilite import find_eeq_min, find_machefer_index
from app.services.frost_platform import compute_qpf
from app.services.frost_thermal_solver import propagate_frost

CASE_ID = "RIOM_P2_INDICE_B_ORIGINAL"
IA_INDICE_B = 116.9
IR = 115.0


def _max_point(points: list[dict], role: str) -> dict | None:
    rows = [
        point for point in points
        if point.get("role") == role and point.get("composante") == "eps_z"
    ]
    if not rows:
        return None
    return max(rows, key=lambda point: float(point["valeur_udef"]))


def _ligne(
    *,
    reference: str,
    hypothese: str,
    indice_b: str,
    ralab: str,
    ecart: str,
    explication: str,
    consequence: str,
    statut: str,
) -> dict[str, str]:
    return {
        "reference": reference,
        "hypothese_initiale": hypothese,
        "resultat_indice_b": indice_b,
        "recalcul_ralab": ralab,
        "ecart": ecart,
        "explication": explication,
        "consequence": consequence,
        "statut": statut,
    }


def indice_b_original() -> dict[str, Any]:
    """Reproduction du cas historique. Les deux trafics restent séparés."""
    layers = riom_layers(eeq_mpa=150.0)
    platform = riom_platform()
    params = riom_params()
    npl = compute_npl(mja_pl=50, croissance_pct=0, duree_ans=20)
    ne_cam_1 = compute_ne(npl=npl, cam=1.0)
    ne_cam_02 = compute_ne(npl=npl, cam=0.2)
    mech = compute_mecanical_strains(layers=layers, platform=platform, params=params)
    points = list(mech["points_calcul"])
    gnt = _max_point(points, "sommet_gnt")
    forme = _max_point(points, "surface_plateforme")
    traction = max(
        (point for point in points if point.get("composante") == "eps_t"),
        key=lambda point: abs(float(point["valeur_udef"])),
    )
    adm_1 = compute_eps_z_adm(ne=ne_cam_1)
    adm_02 = compute_eps_z_adm(ne=ne_cam_02)
    crit_1 = evaluate_vertical_criteria(layers=layers, points=points, ne=ne_cam_1)
    crit_02 = evaluate_vertical_criteria(layers=layers, points=points, ne=ne_cam_02)
    idx = find_machefer_index(layers, None)
    seuil = find_eeq_min(
        layers=layers,
        index=int(idx),
        platform=platform,
        params=params,
        ez_adm=float(adm_1["valeur_admissible"]),
    )
    cam_02 = module_minimal_cam_02()
    qng = compute_qng(an=12.0, hn_m=0.52)
    qpf = compute_qpf(an=12.0, hn_m=0.52, qg=0.0, qm=0.0)
    simplifiee = compute_ia_simplifiee(
        qpf=float(qpf["Qpf"]),
        thermal_layers=[
            {"materiau": "BBME3", "epaisseur_m": 0.05, "coeff_ab": "BBME"},
            {"materiau": "GNT 0/31,5", "epaisseur_m": 0.15, "coeff_ab": "GNT"},
        ],
    )
    un_d = propagate_frost(
        [
            {"materiau": "BBME", "epaisseur_m": 0.05},
            {"materiau": "GNT", "epaisseur_m": 0.15},
            {"materiau": "SOL_A", "epaisseur_m": 40.0},
        ],
        zpf_m=0.20,
        qpf=float(qpf["Qpf"]),
        t_end_days=70.0,
    )
    gel = gel_cas()
    sgp = next(row for row in gel["lignes"] if row["cas"].startswith("Variante — 52"))
    portances = portances_riom()
    ez = float(mech["epsZ_calc"])
    ia_1d = float(un_d["ia_c_j"])
    ia_simpl = float(simplifiee["IA"]["value"])
    matrice = [
        _ligne(
            reference="Trafic indice B",
            hypothese="50 PL/j, 20 ans, croissance 0 %, CAM = 1,0",
            indice_b="NE = 365 000",
            ralab=f"NPL = {npl:.0f}, NE = {ne_cam_1:.0f}",
            ecart="0",
            explication="Même produit 50 × 365 × 20.",
            consequence="Le trafic historique est reproduit. Il n'est pas le trafic CAM = 0,2.",
            statut="calcul_original_reproduit",
        ),
        _ligne(
            reference="εz arase",
            hypothese="E = 11 728 / 200 / 150 / 30 MPa, interfaces collées, 5 + 15 + 52 cm",
            indice_b="677,9 µdéf",
            ralab=f"{ez:.2f} µdéf, z = {mech['depths']['z_eps_z_mm']} mm, centre de jumelage",
            ecart=f"{ez - 677.9:+.2f} µdéf",
            explication="Écart inférieur à 1 µdéf. Le point est l'arase, pas la surface de la couche de forme.",
            consequence="Reproduction numérique fidèle du calcul initial. Ce n'est pas le critère § 8.1.",
            statut="calcul_original_reproduit",
        ),
        _ligne(
            reference="εz admissible CAM 1,0",
            hypothese="Équation 28, A = 12 000, NE = 365 000",
            indice_b="698,8 µdéf",
            ralab=f"{float(adm_1['valeur_admissible']):.1f} µdéf",
            ecart="0 à l'arrondi de la note",
            explication="La note compare cette admissible à l'arase.",
            consequence="Le taux d'arase historique est sous 100 %. Les critères de GNT et de plateforme sont une autre vérification.",
            statut="calcul_original_reproduit",
        ),
        _ligne(
            reference="Module seuil historique",
            hypothese="Plus petit Eeq dont εz d'arase atteint 698,8 µdéf",
            indice_b="137,4 MPa",
            ralab=f"{seuil['Eeq_min_mpa']} MPa",
            ecart="écart de dichotomie, tolérance 1 MPa",
            explication="La dichotomie porte sur epsZ_calc, donc sur l'arase.",
            consequence="Seuil du calcul initial. Il ne justifie pas la surface de forme ni la GNT.",
            statut="calcul_original_reproduit",
        ),
        _ligne(
            reference="CAM 0,2",
            hypothese="G2 PRO, chaussée souple, NE = 73 000, équation 29",
            indice_b="non utilisé dans l'indice B",
            ralab=(
                f"admissible {crit_02['admissible']['valeur_admissible']:.1f} µdéf, "
                f"surface de forme {forme['valeur_udef'] if forme else '—'} µdéf, "
                f"Eeq minimal {cam_02['Eeq_min_mpa']} MPa"
            ),
            ecart="scénario distinct",
            explication="Le critère de GNT n'est pas exigé pour une chaussée souple à ce NE. Eeq = 150 MPa reste une hypothèse.",
            consequence="Vérification complémentaire. Elle ne remplace pas le CAM = 1,0.",
            statut="verification_normative_complementaire",
        ),
        _ligne(
            reference="Gel indice B",
            hypothese="An = 12, hn = 0,52 m, Qg = 0, QM = 0, QPF = 5,234",
            indice_b="IA = 116,9 °C·j, IR = 115",
            ralab=f"simplifiée {ia_simpl:.2f} °C·j ; modèle 1D {ia_1d:.2f} °C·j",
            ecart=f"1D − note = {ia_1d - IA_INDICE_B:+.2f} °C·j",
            explication=(
                "La formule simplifiée n'est pas celle de la note. "
                "Le modèle 1D, avec la même QPF et la chaussée au-dessus de la plateforme, s'en approche. "
                "Les paramètres thermiques internes de la note ne sont pas dans RaLab."
            ),
            consequence="Hypothèse SGn non démontrée par un essai. L'écart résiduel n'est pas une erreur démontrée de la note.",
            statut="hypothese_conditionnelle",
        ),
        _ligne(
            reference="Gel F6/SGp",
            hypothese="p = 0,4 sans essai de gonflement, équation 14, QPF = 2,5",
            indice_b="non retenu par la note",
            ralab=f"IA simplifiée {sgp['IA']} °C·j, QPF {sgp['QPF']}",
            ecart="hypothèse différente de An = 12",
            explication="Règle indicative en l'absence d'essai. Elle ne prouve pas que la note a mal appliqué un SGn mesuré.",
            consequence="Les deux classements restent ouverts tant que l'essai NF P 98-234-2 manque.",
            statut="donnee_experimentale_manquante",
        ),
        _ligne(
            reference="Planche Dynaplaque",
            hypothese="19 points, six campagnes, NF P 94-117-2",
            indice_b="statistiques reprises dans la note, provenance du tableau non conciliée",
            ralab=portances["conclusion"],
            ecart="aucune identification de Eeq",
            explication="Portance dynamique normalisée. La moyenne n'est pas un module d'Young.",
            consequence="Eeq = 150 MPa n'est pas calé par la planche.",
            statut="donnee_experimentale_manquante",
        ),
    ]
    return {
        "cas": CASE_ID,
        "geometrie_cm": [5, 15, 52],
        "modules_mpa": {"BBME3": 11728, "GNT": 200, "Eeq": 150, "arase": 30},
        "trafic_indice_b": {"NPL": npl, "NE": ne_cam_1, "CAM": RIOM_TRAFFIC["cam"]},
        "trafic_g2": {"NE": ne_cam_02, "CAM": 0.2},
        "sollicitations": {
            "epsZ_arase": round(ez, 2),
            "z_arase_mm": mech["depths"]["z_eps_z_mm"],
            "position_arase": (crit_1.get("arase_mecanique") or {}).get("position"),
            "epsT": mech["epsT_calc"],
            "z_eps_t_mm": mech["depths"]["z_eps_t_mm"],
            "position_traction": traction.get("position"),
            "sommet_gnt": None if gnt is None else {
                "valeur_udef": gnt["valeur_udef"],
                "z_mm": gnt["z_mm"],
                "position": gnt.get("position"),
            },
            "surface_forme": None if forme is None else {
                "valeur_udef": forme["valeur_udef"],
                "z_mm": forme["z_mm"],
                "position": forme.get("position"),
            },
        },
        "seuil_historique_mpa": seuil["Eeq_min_mpa"],
        "seuil_historique_critere": "arase, epsZ_calc, équation 28",
        "cam_1": {
            "equation": crit_1["admissible"]["details"]["equation"],
            "eps_z_adm": round(float(adm_1["valeur_admissible"]), 1),
            "gnt_requis": crit_1["gnt"]["requis"],
            "plateforme": crit_1["plateforme"].get("avis"),
        },
        "cam_02": {
            "equation": crit_02["admissible"]["details"]["equation"],
            "eps_z_adm": round(float(adm_02["valeur_admissible"]), 1),
            "gnt_requis": crit_02["gnt"]["requis"],
            "plateforme": crit_02["plateforme"].get("avis"),
            "Eeq_min_surface_mpa": cam_02["Eeq_min_mpa"],
        },
        "gel_sgn": {
            "Qng": round(float(qng["value"]), 3),
            "QPF": round(float(qpf["Qpf"]), 3),
            "IA_simplifiee": round(ia_simpl, 2),
            "IA_1d": round(ia_1d, 2),
            "IA_indice_b": IA_INDICE_B,
            "essai_sgn": False,
        },
        "portances_validation_chantier": portances["controle"]["validation_chantier"],
        "matrice": matrice,
        "conformite_declaree": False,
        "indice_c": False,
        "structure_modifiee": False,
    }

"""Précision du gel SGn pour la variante P2. Le solveur n'est pas recalé."""

from __future__ import annotations

from typing import Any

from app.services.alize_gel import compute_ia_simplifiee, compute_qng
from app.services.frost_initial import normative_initial_temperature
from app.services.frost_materials import library_properties
from app.services.frost_platform import compute_qpf
from app.services.frost_thermal_solver import propagate_frost
from app.services.frost_validation import replay_case

IR = 115.0
IA_INDICE_B = 116.9
AN = 12.0
HN = 0.52


def _colonne() -> list[dict]:
    return [
        {"materiau": "BBME", "epaisseur_m": 0.05},
        {"materiau": "GNT", "epaisseur_m": 0.15},
        {"materiau": "SOL_A", "epaisseur_m": 40.0},
    ]


def _run(layers: list[dict], qpf: float, **kwargs: Any) -> dict[str, Any]:
    out = propagate_frost(layers, zpf_m=0.20, qpf=qpf, t_end_days=70.0, **kwargs)
    ia = out.get("ia_c_j")
    is_value = out.get("is_c_j")
    reconverti = None if is_value is None else round(float(is_value) / 0.7 + 10.0, 2)
    return {
        "statut": out.get("status"),
        "IA": None if ia is None else round(float(ia), 2),
        "IS": None if is_value is None else round(float(is_value), 2),
        "IA_depuis_IS": reconverti,
        "temps_j": None if out.get("temps_j") is None else round(float(out["temps_j"]), 2),
        "zgel_m": None if out.get("zgel_m") is None else round(float(out["zgel_m"]), 3),
    }


def precision_gel_sgn() -> dict[str, Any]:
    """Chaîne SGn An = 12 et enveloppe numérique du solveur, sans calage."""
    qng = compute_qng(an=AN, hn_m=HN)
    qpf = compute_qpf(an=AN, hn_m=HN, qg=0.0, qm=0.0)
    qpf_value = float(qpf["Qpf"])
    dessus = [
        {"materiau": "BBME3", "epaisseur_m": 0.05, "coeff_ab": "BBME"},
        {"materiau": "GNT 0/31,5", "epaisseur_m": 0.15, "coeff_ab": "GNT"},
    ]
    simple = compute_ia_simplifiee(qpf=qpf_value, thermal_layers=dessus)
    layers = _colonne()
    reference = _run(layers, qpf_value)
    variantes = {
        "dt_0_0025": _run(layers, qpf_value, dt_days=0.0025),
        "dt_0_01": _run(layers, qpf_value, dt_days=0.01),
        "dz_0_0025": _run(layers, qpf_value, dz_fine_m=0.0025),
        "dz_0_01": _run(layers, qpf_value, dz_fine_m=0.01),
        "capacite_h1": _run(layers, qpf_value, capacity_model="h1"),
        "profil_initial_6_2_2": _run(
            layers,
            qpf_value,
            t_initial=lambda depth: normative_initial_temperature(depth, 0.20),
        ),
    }
    numeriques = [reference, variantes["dt_0_0025"], variantes["dt_0_01"], variantes["dz_0_0025"], variantes["dz_0_01"]]
    ias = [float(row["IA"]) for row in numeriques if row["IA"] is not None]
    references = []
    for name in ("COMBRONDE_CHAUSSEE_PL", "ATHENZA_9_GB4"):
        played = replay_case(name)
        references.append({
            "cas": name,
            "statut": played["status"],
            "IA": None if played["ia"] is None else round(float(played["ia"]), 2),
            "IA_ref": played["ia_ref"],
            "ecart_relatif": None if played["delta_ia_pct"] is None else round(float(played["delta_ia_pct"]) / 100.0, 4),
        })
    return {
        "an": {
            "valeur": AN,
            "classe": "hypothese_de_calcul",
            "directement_applicable": False,
            "assimilation_justifiee": False,
            "motif": (
                "Le tableau C.9, tel qu'il est cité dans le projet, donne A = 12 pour plusieurs sols non traités. "
                "Le texte de l'annexe C.3.3 n'est pas dans RaLab. Le mâchefer VERNEA 0/40 n'y a pas de ligne. "
                "Aucun rapport ne l'assimile à une classe de sol du tableau. "
                "An = 12 est conservé comme hypothèse SGn du projet, pas comme un résultat d'essai."
            ),
        },
        "chaine": {
            "hn_m": HN,
            "Qng": round(float(qng["value"]), 3),
            "Qg": 0.0,
            "QM": 0.0,
            "QPF": round(qpf_value, 3),
            "formule_qng": "Qng = An · hn² / (hn + 0,10)",
            "It": round(float(simple["It"]["value"]), 2),
            "h_m": round(float(simple["h_m"]["value"]), 2),
            "a": round(float(simple["a"]["value"]), 3),
            "b": round(float(simple["b"]["value"]), 3),
            "IS_simplifiee": round(float(simple["IS"]["value"]), 2),
            "IA_simplifiee": round(float(simple["IA"]["value"]), 2),
            "formule_simplifiee": "IS = (1 + a·h)·QPF² + b·h ; IA = IS / 0,7 + 10",
            "IS_1d": reference["IS"],
            "IA_1d": reference["IA"],
            "zpf_m": 0.20,
            "front_gel_m": reference["zgel_m"],
            "temps_j": reference["temps_j"],
            "conversion_IS_IA_coherente": reference["IA"] == reference["IA_depuis_IS"],
        },
        "ecart_indice_b": {
            "IA_note": IA_INDICE_B,
            "IA_ralab": reference["IA"],
            "ecart_c_j": None if reference["IA"] is None else round(reference["IA"] - IA_INDICE_B, 2),
            "nature": "numerique_et_parametres_internes_absents",
            "erreur_demontree": False,
        },
        "convergence": variantes,
        "enveloppe_discretisation": {
            "IA_min": round(min(ias), 2),
            "IA_max": round(max(ias), 2),
            "demi_largeur_c_j": round(0.5 * (max(ias) - min(ias)), 2),
            "pas_retenu": "dt = 0,005 j, dz = 0,005 m",
            "IA_dz_10_mm": variantes["dz_0_01"]["IA"],
            "marge_perdue_a_10_mm": bool(variantes["dz_0_01"]["IA"] is not None and variantes["dz_0_01"]["IA"] < IR),
        },
        "proprietes": {
            "BBME": library_properties("BBME"),
            "GNT": library_properties("GNT"),
            "SOL_A": library_properties("SOL_A"),
            "incertitude_materiau": (
                "Une seule valeur de catalogue par propriété. "
                "Aucune plage mesurée sur le BBME3, la GNT ou le sol du projet. "
                "Le mâchefer n'entre pas dans la colonne 1D : il est dans Qng."
            ),
        },
        "references_independantes": references,
        "marge_ir": None if reference["IA"] is None else round(reference["IA"] - IR, 2),
        "conformite_demontree": False,
        "conformite_conditionnelle": (
            "Conditionnelle à l'hypothèse SGn, à An = 12, à Qg = 0, à QM = 0 "
            "et au modèle 1D avec la plateforme à 0,20 m."
        ),
    }


def _brief(out: dict) -> dict[str, Any]:
    ia = out.get("ia_c_j")
    is_value = out.get("is_c_j")
    return {
        "statut": out.get("status"),
        "IS": None if is_value is None else round(float(is_value), 2),
        "IA": None if ia is None else round(float(ia), 2),
        "temps_j": None if out.get("temps_j") is None else round(float(out["temps_j"]), 2),
        "zgel_m": None if out.get("zgel_m") is None else round(float(out["zgel_m"]), 3),
        "dz_mm": round(float(out.get("dz_fine_m") or 0.0) * 1000.0, 3),
        "dt_j": None if out.get("dt_days") is None else round(float(out["dt_days"]), 6),
    }


def marquer_instables(rows: list[dict], seuil_c_j: float = 1.0) -> list[dict]:
    """Un résultat dont le pas de temps plus fin déplace IA de plus de 1 °C·j n'est pas spatial."""
    by_mesh: dict[float, list[dict]] = {}
    for row in rows:
        by_mesh.setdefault(float(row["dz_mm"]), []).append(row)
    marked = []
    for row in rows:
        finer = [
            other for other in by_mesh[float(row["dz_mm"])]
            if float(other["dt_j"]) < float(row["dt_j"]) - 1e-9 and other["IA"] is not None
        ]
        ecart = None
        instable = False
        if finer and row["IA"] is not None:
            reference = min(finer, key=lambda other: float(other["dt_j"]))
            ecart = round(float(row["IA"]) - float(reference["IA"]), 2)
            instable = abs(ecart) > float(seuil_c_j)
        marked.append({**row, "instable": instable, "ecart_pas_fin_c_j": ecart})
    return marked


def reference_stable(rows: list[dict]) -> dict[str, Any] | None:
    """Maille la plus fine parmi les résultats que le pas de temps ne renverse pas."""
    stable = [row for row in marquer_instables(rows) if not row["instable"] and row["IA"] is not None]
    if not stable:
        return None
    finest = min(float(row["dz_mm"]) for row in stable)
    at_mesh = [row for row in stable if float(row["dz_mm"]) == finest]
    return min(at_mesh, key=lambda row: float(row["dt_j"]))


def richardson_triplets(rows: list[dict]) -> dict[str, Any]:
    """Un triplet par groupe de trois mailles en raison 2, au même pas de temps, hors points instables."""
    import math

    stable = [row for row in marquer_instables(rows) if not row["instable"] and row["IA"] is not None]
    by_dt: dict[float, list[dict]] = {}
    for row in stable:
        by_dt.setdefault(float(row["dt_j"]), []).append(row)
    eligible = {dt: group for dt, group in by_dt.items() if len(group) >= 3}
    if not eligible:
        return {"triplets": [], "ordre_unique": False, "IA_extrapole_unique": None, "plage_IA": None}
    dt_retenu = min(eligible)
    triplets = []
    for dt, group in ((dt_retenu, eligible[dt_retenu]),):
        ordered = sorted(group, key=lambda row: float(row["dz_mm"]))
        for index in range(len(ordered) - 2):
            fine, mid, coarse = ordered[index], ordered[index + 1], ordered[index + 2]
            if abs(mid["dz_mm"] / fine["dz_mm"] - 2.0) > 0.05 or abs(coarse["dz_mm"] / mid["dz_mm"] - 2.0) > 0.05:
                continue
            step_fine = float(fine["IA"]) - float(mid["IA"])
            step_coarse = float(mid["IA"]) - float(coarse["IA"])
            if step_fine == 0.0 or step_fine * step_coarse <= 0.0:
                triplets.append({
                    "possible": False,
                    "dt_j": dt,
                    "mailles_mm": [coarse["dz_mm"], mid["dz_mm"], fine["dz_mm"]],
                    "motif": "suite non monotone",
                })
                continue
            order = math.log(step_coarse / step_fine) / math.log(2.0)
            extrapolated = float(fine["IA"]) + step_fine / (2.0 ** order - 1.0)
            triplets.append({
                "possible": True,
                "dt_j": dt,
                "mailles_mm": [coarse["dz_mm"], mid["dz_mm"], fine["dz_mm"]],
                "ordre": round(order, 2),
                "IA_extrapole": round(extrapolated, 2),
            })
    done = [item for item in triplets if item["possible"]]
    orders = [item["ordre"] for item in done]
    values = [item["IA_extrapole"] for item in done]
    unique = len(orders) >= 2 and max(orders) - min(orders) <= 0.05
    return {
        "triplets": triplets,
        "ordre_unique": unique,
        "IA_extrapole_unique": values[0] if unique and len(set(values)) == 1 else None,
        "plage_IA": None if not values else [min(values), max(values)],
    }


def convergence_normative_riom() -> dict[str, Any]:
    """Scénario §6.2.2, équation 18, H.1 et D.16. Le solveur historique n'est pas modifié."""
    from app.services.frost_normative_2019 import propagate_frost_2019
    from app.services.frost_validation import REFERENCES

    qpf = float(compute_qpf(an=AN, hn_m=HN, qg=0.0, qm=0.0)["Qpf"])
    pavement = [
        {"materiau": "BBME", "epaisseur_m": 0.05},
        {"materiau": "GNT", "epaisseur_m": 0.15},
    ]
    rows = []
    for dt_days, dz_mm in (
        (0.005, 10.0), (0.005, 5.0), (0.005, 2.5), (0.005, 1.25), (0.005, 0.625),
        (0.0025, 1.25), (0.0025, 0.625),
        (0.00125, 10.0), (0.00125, 5.0), (0.00125, 2.5), (0.00125, 1.25), (0.00125, 0.625),
        (0.000625, 0.625),
    ):
        out = propagate_frost_2019(
            pavement, zpf_m=0.20, qpf=qpf, t_end_days=40.0,
            dt_days=dt_days, dz_fine_m=dz_mm / 1000.0,
        )
        rows.append(_brief(out))
    ref = reference_stable(rows)
    ia_ref = None if ref is None else ref["IA"]
    rows = marquer_instables(rows)
    for row in rows:
        if row["instable"] or row["IA"] is None or ia_ref in (None, 0):
            row["erreur_relative"] = None
        else:
            row["erreur_relative"] = round((row["IA"] - ia_ref) / ia_ref, 5)
    g2 = _brief(propagate_frost_2019(
        [
            {"materiau": "BBME", "epaisseur_m": 0.05},
            {"materiau": "GNT", "epaisseur_m": 0.15},
            {"materiau": "GNT", "epaisseur_m": 0.18},
        ],
        zpf_m=0.38,
        qpf=float(compute_qng(an=AN, hn_m=0.40)["value"]),
        t_end_days=40.0,
        dt_days=0.005,
        dz_fine_m=0.005,
    ))
    qualifications = []
    for name in ("COMBRONDE_CHAUSSEE_PL", "ATHENZA_9_GB4"):
        case = REFERENCES[name]
        top = [layer for layer in case["layers"] if float(layer["epaisseur_m"]) < 10.0]
        played = propagate_frost_2019(
            top,
            zpf_m=float(case["zpf_m"]),
            qpf=float(case["qpf"]),
            t_end_days=80.0,
            dt_days=0.005,
            dz_fine_m=0.005,
        )
        ia = played.get("ia_c_j")
        ref = float(case["ia"])
        from app.services.frost_postprocess import qualify_relative
        verdict = qualify_relative(None if ia is None else float(ia), ref, kind="ia")
        qualifications.append({
            "cas": name,
            "IA": None if ia is None else round(float(ia), 2),
            "IA_ref": ref,
            "ecart_relatif": None if ia is None else round((float(ia) - ref) / ref, 4),
            "statut": verdict["status"],
            "profil": "6.2.2",
            "parametres_modifies": False,
        })
    return {
        "scenario": {
            "profil": "§6.2.2 : 1 °C en surface, droite jusqu'à 14 °C à 10 m sous la plateforme, 14 °C au-delà",
            "base_c": 14.0,
            "surface": "équation 18 : Ts = 1 − 6 t / (t + 0,3), déjà la loi LCPC-Sétra du solveur",
            "capacites": "tableau H.1",
            "proprietes": "tableau D.16, identiques au catalogue historique pour BBME, GNT et sol A",
            "pourquoi_pas_le_defaut": (
                "Le défaut de propagate_frost est le palier à 1 °C jusqu'à la plateforme, "
                "puis la rampe. C'est le profil des rejeux historiques et du cas indice B archivé. "
                "Le §6.2.2 est le chemin propagate_frost_2019, non branché sur les fiches."
            ),
        },
        "an": {
            "valeur_conservee": AN,
            "classe": "hypothese_de_calcul",
            "methode_normative": (
                "L'annexe C.3.3 attribue A à partir de la classe de sol correspondante, lue au tableau C.9. "
                "Ce tableau n'est pas dans RaLab."
            ),
            "f6": "classe de laboratoire citée pour VERNEA, sans essai de gonflement dans RaLab",
            "am_b1": (
                "Classe indiquée comme figurant dans la G2 PRO. Le PDF n'est pas dans RaLab : "
                "la correspondance n'y est pas relue. B1 est une classe GTR de sol, pas une ligne de C.9 disponible ici."
            ),
            "correspondance_etablie": False,
            "caracteristique_manquante": (
                "La ligne du tableau C.9 pour la classe de sol réellement justifiée, "
                "et les essais d'identification qui rattachent ce mâchefer F6 à cette classe."
            ),
        },
        "qpf": round(qpf, 3),
        "reference_stable": ref,
        "mailles": rows,
        "richardson": richardson_triplets(rows),
        "g2_pro": {**g2, "IA_annoncee": 133.0, "calage": False},
        "qualifications": qualifications,
        "conformite_demontree": False,
    }


def controle_normatif_riom() -> dict[str, Any]:
    """Ancrage à 5 mm, G2 PRO et rejeux. Ne relance pas la grille fine."""
    from app.services.frost_normative_2019 import propagate_frost_2019
    from app.services.frost_postprocess import qualify_relative
    from app.services.frost_validation import REFERENCES

    qpf = float(compute_qpf(an=AN, hn_m=HN, qg=0.0, qm=0.0)["Qpf"])
    maille = _brief(propagate_frost_2019(
        [{"materiau": "BBME", "epaisseur_m": 0.05}, {"materiau": "GNT", "epaisseur_m": 0.15}],
        zpf_m=0.20, qpf=qpf, t_end_days=40.0, dt_days=0.005, dz_fine_m=0.005,
    ))
    g2 = _brief(propagate_frost_2019(
        [
            {"materiau": "BBME", "epaisseur_m": 0.05},
            {"materiau": "GNT", "epaisseur_m": 0.15},
            {"materiau": "GNT", "epaisseur_m": 0.18},
        ],
        zpf_m=0.38,
        qpf=float(compute_qng(an=AN, hn_m=0.40)["value"]),
        t_end_days=40.0,
        dt_days=0.005,
        dz_fine_m=0.005,
    ))
    qualifications = []
    for name in ("COMBRONDE_CHAUSSEE_PL", "ATHENZA_9_GB4"):
        case = REFERENCES[name]
        top = [layer for layer in case["layers"] if float(layer["epaisseur_m"]) < 10.0]
        played = propagate_frost_2019(
            top, zpf_m=float(case["zpf_m"]), qpf=float(case["qpf"]),
            t_end_days=80.0, dt_days=0.005, dz_fine_m=0.005,
        )
        ia = played.get("ia_c_j")
        ref = float(case["ia"])
        qualifications.append({
            "cas": name,
            "IA": None if ia is None else round(float(ia), 2),
            "statut": qualify_relative(None if ia is None else float(ia), ref, kind="ia")["status"],
        })
    return {
        "qpf": round(qpf, 3),
        "maille_5_mm": maille,
        "g2_pro": {**g2, "IA_annoncee": 133.0, "calage": False},
        "qualifications": qualifications,
        "correspondance_an": False,
    }

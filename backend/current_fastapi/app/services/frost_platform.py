"""Quantité de gel admissible à la plateforme : Qpf = Qng + Qg + Qm.

Les équations 13 et 14 sont des fonctions explicites. compute_qg ne choisit
pas de configuration et n'invente pas Qg lorsqu'il manque.
"""

from __future__ import annotations

from typing import Any, Callable

from app.services.alize_gel import compute_qng


def qg_configuration_b(pente: float) -> dict[str, Any]:
    """Équation 13, configuration b. La pente est en mm/(°C·h)^0,5.

    La fonction ne déduit pas la configuration d'une classe GTR.
    p ≤ 0,05 sort du domaine de l'équation 13.
    """
    p = float(pente)
    if p <= 0.05:
        raise ValueError("Équation 13 non applicable pour p ≤ 0,05 mm/(°C·h)^0,5.")
    if p <= 0.25:
        value = 4.0
        branche = "0,05 < p ≤ 0,25 : Qg = 4"
    elif p <= 1.0:
        value = 1.0 / p
        branche = "0,25 < p ≤ 1 : Qg = 1/p"
    else:
        value = 0.0
        branche = "p > 1 : Qg = 0"
    return {
        "value": value,
        "unit": "(°C.j)^0.5",
        "source_type": "calculated",
        "status": "calculated",
        "configuration": "b",
        "formule": "NF P 98-086:2019 équation 13",
        "branche": branche,
        "pente": p,
        "pente_unit": "mm/(°C.h)^0.5",
    }


def qg_configuration_c(*, ap: float, hp_m: float, pp: float, pg: float) -> dict[str, Any]:
    """Équation 14, configuration c, lue sur la formule imprimée de l'édition 2019.

    Ap en (°C·j)^0,5/m, hp en m, pp et pg en mm/(°C·h)^0,5.
    Aucun argument n'est déduit d'une classe GTR.
    """
    slope_p = float(pp)
    slope_g = float(pg)
    thickness = float(hp_m)
    coefficient = float(ap)
    if thickness < 0 or slope_p <= 0 or slope_g <= 0:
        raise ValueError("Équation 14 : hp ≥ 0, pp > 0 et pg > 0 sont requis.")
    protection = coefficient * (thickness ** 2) / (thickness + 0.1)
    seuil = min(4.0, 1.0 / slope_p)
    # pg > 1 ne supprime la protection que si elle est nulle. Le terme Ap·hp²/(hp+0,10) reste.
    if protection >= seuil:
        value = seuil
        branche = "protection ≥ min(4, 1/pp)"
    elif slope_g > 1.0:
        value = protection
        branche = "pg > 1"
    else:
        value = min(
            4.0,
            (1.0 / slope_g) + ((slope_g - slope_p) / slope_g) * protection,
        )
        branche = "pg ≤ 1"
    return {
        "value": value,
        "unit": "(°C.j)^0.5",
        "source_type": "calculated",
        "status": "calculated",
        "configuration": "c",
        "formule": "NF P 98-086:2019 équation 14",
        "branche": branche,
        "Ap": coefficient,
        "hp_m": thickness,
        "pp": slope_p,
        "pg": slope_g,
        "protection": protection,
        "seuil": seuil,
    }


def compute_qg(
    *,
    epaisseur_peu_gelive_m: float | None = None,
    pente_gonflement: float | None = None,
    configuration: str | None = None,
    qg: float | None = None,
) -> dict[str, Any]:
    if qg is not None:
        return {
            "value": float(qg),
            "unit": "(°C.j)^0.5",
            "source_type": "input",
            "status": "fourni",
        }
    if epaisseur_peu_gelive_m is None or pente_gonflement is None or not configuration:
        raise ValueError(
            "Qg non fourni. La loi de gonflement SGn/SGp/SGt n'est pas dans la spécification : "
            "le calcul refuse d'inventer Qg."
        )
    raise ValueError(
        "Qg ne peut pas être déduit de la pente de gonflement : coefficients de la configuration "
        f"{configuration} non spécifiés. Fournir Qg."
    )


def compute_qm(*, qm: float | None = None, penetration_cm: float | None = None) -> dict[str, Any]:
    """Qm = e/10 lorsque la pénétration e (cm) est connue. Sinon la valeur fournie."""
    if qm is not None:
        return {
            "value": float(qm),
            "unit": "(°C.j)^0.5",
            "source_type": "input",
            "status": "fourni",
            "formule": None,
        }
    if penetration_cm is None:
        raise ValueError("Qm absent : fournir Qm ou la pénétration e. Pas de valeur inventée.")
    value = float(penetration_cm) / 10.0
    return {
        "value": value,
        "unit": "(°C.j)^0.5",
        "source_type": "calculated",
        "status": "calculated",
        "formule": "Qm = e/10",
        "penetration_cm": float(penetration_cm),
    }


def qm_from_thaw_search(
    strain_ratio_at: Callable[[float], float],
    *,
    e_max_cm: float = 40.0,
    step_cm: float = 0.5,
    ratio_limit: float = 1.05,
) -> dict[str, Any]:
    """Plus grande pénétration e dont la sollicitation au dégel reste ≤ +5 %.

    `strain_ratio_at(e_cm)` est fourni par le calcul mécanique (module de sol
    au dégel = module normal / 10). Le noyau PyMastic n'est pas modifié ici.
    """
    if step_cm <= 0 or e_max_cm < 0:
        raise ValueError("Pas de recherche Qm invalide.")
    best = 0.0
    e = 0.0
    while e <= e_max_cm + 1e-9:
        ratio = float(strain_ratio_at(e))
        if ratio > ratio_limit:
            break
        best = e
        e += step_cm
    qm = compute_qm(penetration_cm=best)
    qm["ratio_limit"] = ratio_limit
    qm["source_reference"] = "Recherche e telle que sollicitation dégel / normale ≤ 1,05 ; Qm = e/10"
    return qm


def compute_qpf(
    *,
    an: float | None = None,
    hn_m: float | None = None,
    qg: float | None = None,
    qm: float | None = None,
    qpf: float | None = None,
) -> dict[str, Any]:
    """Assemble Qpf. Si Qpf est déjà la donnée d'étude, il est conservé tel quel."""
    if qpf is not None and (an is None or hn_m is None):
        if qg is None or qm is None:
            return {
                "Qpf": float(qpf),
                "unit": "(°C.j)^0.5",
                "source_type": "input",
                "status": "fourni",
            }
    if an is None or hn_m is None or qg is None or qm is None:
        raise ValueError("Qpf incomplet : An, Hn, Qg et Qm sont requis, sans valeur de repli.")
    qng = compute_qng(an=float(an), hn_m=float(hn_m))
    total = float(qng["value"]) + float(qg) + float(qm)
    out = {
        "Qng": qng,
        "Qg": float(qg),
        "Qm": float(qm),
        "Qpf": total,
        "unit": "(°C.j)^0.5",
        "source_type": "calculated",
        "status": "calculated",
        "formule": "Qpf = Qng + Qg + Qm",
    }
    if qpf is not None and abs(total - float(qpf)) > 0.05:
        out["status"] = "ecart_qpf_fourni"
        out["qpf_fourni"] = float(qpf)
    return out

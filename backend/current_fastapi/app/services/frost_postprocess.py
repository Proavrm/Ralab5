"""Indices de gel, interpolation de t* et statut de qualification.

IA = Is / A + B, avec A = 0,7 et B = 10 pour la méthode LCPC-Sétra.
Is est l'intégrale des températures de surface négatives.
La quantité de gel en un niveau est Q = sqrt(I), I = intégrale des températures négatives.
"""

from __future__ import annotations

import math
from typing import Any


ENGINE_RELATION = "IA = Is / A + B"


def surface_frost_increment(t_prev_c: float, t_next_c: float, dt_days: float) -> float:
    """Trapèze sur la partie négative, en °C·jour."""
    a = max(0.0, -float(t_prev_c))
    b = max(0.0, -float(t_next_c))
    return 0.5 * (a + b) * float(dt_days)


def frost_quantity(index_c_j: float) -> float:
    if index_c_j <= 0:
        return 0.0
    return math.sqrt(index_c_j)


def atmospheric_index(is_c_j: float, *, coefficient_a: float = 0.7, coefficient_b: float = 10.0) -> float:
    if coefficient_a == 0:
        raise ValueError("Coefficient A nul dans Is = A × (IA − B).")
    return float(is_c_j) / float(coefficient_a) + float(coefficient_b)


def interpolate_crossing(
    *,
    q_prev: float,
    q_next: float,
    target: float,
    t_prev: float,
    t_next: float,
    is_prev: float,
    is_next: float,
    z_prev: float | None,
    z_next: float | None,
) -> dict[str, float | None]:
    span = q_next - q_prev
    frac = 0.0 if span == 0 else (target - q_prev) / span
    frac = min(1.0, max(0.0, frac))
    zgel = None
    if z_prev is not None and z_next is not None:
        zgel = z_prev + frac * (z_next - z_prev)
    elif z_next is not None:
        zgel = z_next
    return {
        "frac": frac,
        "temps_j": t_prev + frac * (t_next - t_prev),
        "is_c_j": is_prev + frac * (is_next - is_prev),
        "zgel_m": zgel,
    }


def qualify_relative(calculated: float | None, reference: float | None, *, kind: str) -> dict[str, Any]:
    if calculated is None or reference is None:
        return {"status": "NON_COMPARABLE", "delta_abs": None, "delta_rel": None}
    delta = float(calculated) - float(reference)
    rel = delta / float(reference) if reference else None
    if kind == "ia":
        mag = abs(rel or 0.0)
        if mag <= 0.01:
            status = "QUALIFIE"
        elif mag <= 0.02:
            status = "A_ANALYSER"
        else:
            status = "NON_QUALIFIE"
    elif kind == "temps":
        mag = abs(rel or 0.0)
        status = "QUALIFIE" if mag <= 0.01 else "A_ANALYSER"
    elif kind == "zgel":
        status = "QUALIFIE" if abs(delta) <= 0.01 else "A_ANALYSER"
    else:
        status = "CALCULE"
    return {"status": status, "delta_abs": delta, "delta_rel": rel}


QUALIFICATION_STATUS = "etude"
QUALIFICATION_LIMITE = (
    "Erreur par rapport à une référence indépendante de QPF(t) : non disponible sur le scénario complet. "
    "Erreur numérique estimée : elle n'est pas déduite d'un écart entre deux mailles. "
    "Écart entre discrétisations : le contrôle déjà réalisé, maille fine jusqu'à 4 m puis jusqu'à 10 m sous la plateforme, n'a pas déplacé Q. "
    "Incertitude résiduelle : la précision de 0,5 % sur QPF(t) à chaque instant n'est pas démontrée. "
    "Le moteur est utilisable en étude. Il n'est pas qualifié conforme à la norme."
)


def qpf_control(reference: float | None, candidate: float | None, *, near: float = 1e-3) -> dict[str, Any]:
    """Contrôle de QPF. Le critère relatif est inutilisable quand QPF est quasi nul."""
    if reference is None or candidate is None:
        return {"kind": "indetermine", "absolute": None, "relative": None}
    absolute = float(candidate) - float(reference)
    if abs(float(reference)) < near and abs(float(candidate)) < near:
        return {
            "kind": "qpf_quasi_nul",
            "absolute": absolute,
            "relative": None,
            "note": "QPF nul ou quasi nul : le critère relatif de 0,5 % ne s'applique pas. Le contrôle porte sur l'écart absolu.",
        }
    if abs(float(reference)) < near:
        return {"kind": "reference_quasi_nulle", "absolute": absolute, "relative": None}
    return {"kind": "relatif", "absolute": absolute, "relative": absolute / float(reference)}


def assess_qpf_precision(
    *,
    reference: float | None = None,
    candidate: float | None = None,
    coarse: float | None = None,
    fine: float | None = None,
) -> dict[str, Any]:
    """Sépare erreur de référence, écart de discrétisation et incertitude résiduelle.

    Le critère de 0,5 % n'est déclaré démontré que si une référence indépendante
    est fournie et que l'écart relatif reste dans cette borne. Un écart entre
    deux discrétisations n'est pas une erreur absolue.
    """
    demonstrated = False
    reference_error = None
    if reference is not None and candidate is not None:
        reference_error = qpf_control(reference, candidate)
        relative = reference_error.get("relative")
        demonstrated = (
            reference_error.get("kind") == "relatif"
            and relative is not None
            and abs(float(relative)) <= 0.005
        )
    gap = qpf_control(fine, coarse) if coarse is not None and fine is not None else None
    return {
        "erreur_reference": reference_error,
        "erreur_numerique_estimee": {
            "kind": "non_estimee_par_le_seul_ecart",
            "note": "L'écart entre discrétisations n'est pas une erreur absolue.",
        } if gap is not None else None,
        "ecart_discretisation": gap,
        "incertitude_residuelle": (
            "Écart relatif à la référence fournie inférieur ou égal à 0,5 %."
            if demonstrated
            else QUALIFICATION_LIMITE
        ),
        "precision_0_5_pct_demontree": demonstrated,
    }

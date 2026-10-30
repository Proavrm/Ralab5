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

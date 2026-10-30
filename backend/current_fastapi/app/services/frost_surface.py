"""Loi de température de surface du gel.

La loi LCPC-Sétra reste la loi par défaut. Une table expérimentale peut
la remplacer le temps d'un diagnostic, sans modifier le solveur ni les
constantes matériaux.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Callable, Iterator, Sequence

import math

# Ts(t) = 1 - 6 t / (t + 0,3). Le zéro est à t = 0,06 j.
_ZERO_DAYS = 0.06
_SURFACE_OFFSET_C = 1.0
_SURFACE_AMPLITUDE_C = 6.0
_SURFACE_DELAY_DAYS = 0.3

_override: Callable[[float], float] | None = None


def lcpc_setra_surface(t_days: float) -> float:
    t = float(t_days)
    if t < 0.0:
        raise ValueError("Le temps de surface est négatif.")
    return _SURFACE_OFFSET_C - _SURFACE_AMPLITUDE_C * t / (t + _SURFACE_DELAY_DAYS)


def surface_temperature(t_days: float) -> float:
    """Température de surface utilisée par le solveur, en °C."""
    if _override is not None:
        return float(_override(float(t_days)))
    return lcpc_setra_surface(t_days)


def surface_table(samples: Sequence[tuple[float, float]]) -> Callable[[float], float]:
    """Interpolation linéaire. Hors de l'intervalle tabulé, la table refuse le temps."""
    points = sorted((float(t), float(temp)) for t, temp in samples)
    if len(points) < 2:
        raise ValueError("Une table de surface demande au moins deux instants.")
    for left, right in zip(points, points[1:]):
        if right[0] <= left[0]:
            raise ValueError("Les instants de la table de surface doivent être strictement croissants.")

    def temperature(t_days: float) -> float:
        t = float(t_days)
        if t < points[0][0] or t > points[-1][0]:
            raise ValueError(f"Temps {t} j hors de la table de surface expérimentale.")
        for (t0, v0), (t1, v1) in zip(points, points[1:]):
            if t0 <= t <= t1:
                if t1 == t0:
                    return v0
                return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
        return points[-1][1]

    return temperature


@contextmanager
def temporary_surface(temperature: Callable[[float], float]) -> Iterator[None]:
    """Branche une loi expérimentale, puis rétablit la loi LCPC-Sétra."""
    global _override
    previous = _override
    _override = temperature
    try:
        yield
    finally:
        _override = previous


def cumulative_surface_index(t_days: float) -> float:
    """Is(t) = intégrale de max(-Ts, 0) pour la loi LCPC-Sétra, en °C·jour.

    Une table expérimentale n'a pas cette primitive : l'intégrale exacte
    n'est définie que pour la loi par défaut.
    """
    if _override is not None:
        raise ValueError("L'intégrale exacte n'est définie que pour la loi LCPC-Sétra.")
    t = float(t_days)
    if t < 0.0:
        raise ValueError("Le temps de surface est négatif.")
    if t <= _ZERO_DAYS:
        return 0.0
    slope = _SURFACE_AMPLITUDE_C - _SURFACE_OFFSET_C
    latent_shift = slope * _SURFACE_DELAY_DAYS + _SURFACE_OFFSET_C * _SURFACE_DELAY_DAYS
    # -Ts = slope - latent_shift / (t + delay), latent_shift = 1.8
    return (
        slope * (t - _ZERO_DAYS)
        - latent_shift * math.log((t + _SURFACE_DELAY_DAYS) / (_ZERO_DAYS + _SURFACE_DELAY_DAYS))
    )

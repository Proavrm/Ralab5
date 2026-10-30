"""Profil initial de température du gel.

Le profil nominal reste celui déjà utilisé par le solveur :
1 °C jusqu'à Zpf, puis une rampe jusqu'à 14 °C sur 10 m.
Un profil expérimental peut le remplacer le temps d'un diagnostic,
sans modifier le solveur, les matériaux, la loi de surface ni Qpf.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

_NOMINAL_PLATEAU_C = 1.0
_NOMINAL_REACH_M = 10.0
_NOMINAL_DEEP_C = 14.0

_override: tuple[float, float, float] | None = None


def initial_temperature(
    z_m: float,
    zpf_m: float,
    *,
    plateau_c: float = _NOMINAL_PLATEAU_C,
    reach_m: float = _NOMINAL_REACH_M,
    deep_c: float = _NOMINAL_DEEP_C,
) -> float:
    """Température initiale en °C. Le palier rejoint la température profonde sans saut."""
    z = float(z_m)
    zpf = float(zpf_m)
    reach = float(reach_m)
    plateau = float(plateau_c)
    deep = float(deep_c)
    if reach <= 0.0:
        raise ValueError("La portée du gradient initial doit être positive.")
    if z <= zpf:
        return plateau
    if z >= zpf + reach:
        return deep
    return plateau + (deep - plateau) * (z - zpf) / reach


def normative_initial_temperature(z_m: float, zpf_m: float) -> float:
    """Profil du §6.2.2 : droite de 1 °C en surface à 14 °C à 10 m sous la plateforme.

    La température ne dépend que de la profondeur. Elle est donc continue
    au passage des interfaces de couches. Le profil historique
    `initial_temperature` n'est pas modifié.
    """
    z = float(z_m)
    horizon = float(zpf_m) + 10.0
    if horizon <= 0.0:
        raise ValueError("L'horizon à 10 m sous la plateforme doit être sous la surface.")
    if z <= 0.0:
        return 1.0
    if z >= horizon:
        return 14.0
    return 1.0 + 13.0 * z / horizon


def active_initial_temperature(z_m: float, zpf_m: float) -> float:
    if _override is None:
        return initial_temperature(z_m, zpf_m)
    plateau, reach, deep = _override
    return initial_temperature(z_m, zpf_m, plateau_c=plateau, reach_m=reach, deep_c=deep)


@contextmanager
def temporary_initial_profile(
    *,
    plateau_c: float = _NOMINAL_PLATEAU_C,
    reach_m: float = _NOMINAL_REACH_M,
    deep_c: float = _NOMINAL_DEEP_C,
) -> Iterator[None]:
    """Branche un profil initial, puis rétablit le profil nominal."""
    global _override
    previous = _override
    _override = (float(plateau_c), float(reach_m), float(deep_c))
    try:
        yield
    finally:
        _override = previous

"""Références thermiques indépendantes du solveur.

Aucune fonction de ce module n'appelle le maillage, l'enthalpie
ni les capacités du moteur gel.
"""

from __future__ import annotations

import math


def surface_frost_index_equation_18(t_days: float) -> float:
    """Intégrale de −θs pour θs = (3 − 50 t) / (3 + 10 t), nulle avant 0,06 j."""
    t = float(t_days)
    if t <= 0.06:
        return 0.0

    def primitive(tau: float) -> float:
        return 5.0 * tau - 1.8 * math.log(10.0 * tau + 3.0)

    return primitive(t) - primitive(0.06)


def _volumetric_pair(
    *,
    rho: float,
    water_fraction: float,
    c_skeleton: float,
    c_water: float,
    c_ice: float,
    latent_mass: float,
    lambda_frozen: float,
    lambda_unfrozen: float,
) -> tuple[float, float, float, float, float]:
    c_ng = rho * c_skeleton + rho * water_fraction * c_water
    c_g = rho * c_skeleton + rho * water_fraction * c_ice
    latent = rho * water_fraction * latent_mass
    alpha_f = lambda_frozen / c_g
    alpha_u = lambda_unfrozen / c_ng
    return c_ng, c_g, latent, alpha_f, alpha_u


def neumann_similarity(
    *,
    rho: float,
    water_fraction: float,
    c_skeleton: float,
    c_water: float,
    c_ice: float,
    latent_mass: float,
    lambda_frozen: float,
    lambda_unfrozen: float,
    surface_c: float = -5.0,
    initial_c: float = 2.0,
) -> float:
    """Racine de similitude du problème de Neumann à deux phases.

    La solution est celle de Carslaw et Jaeger pour un massif homogène,
    une surface maintenue à température constante et un état initial uniforme.
    """
    _c_ng, _c_g, latent, alpha_f, alpha_u = _volumetric_pair(
        rho=rho,
        water_fraction=water_fraction,
        c_skeleton=c_skeleton,
        c_water=c_water,
        c_ice=c_ice,
        latent_mass=latent_mass,
        lambda_frozen=lambda_frozen,
        lambda_unfrozen=lambda_unfrozen,
    )

    def residual(eta: float) -> float:
        neu = eta * math.sqrt(alpha_f / alpha_u)
        cold = (
            lambda_frozen
            * (-surface_c)
            * math.exp(-eta * eta)
            / (math.sqrt(math.pi * alpha_f) * math.erf(eta))
        )
        warm = (
            lambda_unfrozen
            * initial_c
            * math.exp(-neu * neu)
            / (math.sqrt(math.pi * alpha_u) * math.erfc(neu))
        )
        return cold - warm - latent * eta * math.sqrt(alpha_f)

    lo, hi = 1e-6, 3.0
    if residual(lo) <= 0.0 or residual(hi) >= 0.0:
        raise ValueError("La racine de Neumann n'est pas encadrée pour ces données.")
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if residual(mid) > 0.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def neumann_front_depth(
    *,
    t_days: float,
    rho: float,
    water_fraction: float,
    c_skeleton: float,
    c_water: float,
    c_ice: float,
    latent_mass: float,
    lambda_frozen: float,
    lambda_unfrozen: float,
    surface_c: float = -5.0,
    initial_c: float = 2.0,
) -> float:
    """Front de Neumann pour un massif homogène, surface et initial constants."""
    _c_ng, c_g, _latent, alpha_f, _alpha_u = _volumetric_pair(
        rho=rho,
        water_fraction=water_fraction,
        c_skeleton=c_skeleton,
        c_water=c_water,
        c_ice=c_ice,
        latent_mass=latent_mass,
        lambda_frozen=lambda_frozen,
        lambda_unfrozen=lambda_unfrozen,
    )
    eta = neumann_similarity(
        rho=rho,
        water_fraction=water_fraction,
        c_skeleton=c_skeleton,
        c_water=c_water,
        c_ice=c_ice,
        latent_mass=latent_mass,
        lambda_frozen=lambda_frozen,
        lambda_unfrozen=lambda_unfrozen,
        surface_c=surface_c,
        initial_c=initial_c,
    )
    del c_g
    return 2.0 * eta * math.sqrt(alpha_f * float(t_days) * 86400.0)


def neumann_extracted_heat(
    *,
    t_days: float,
    rho: float,
    water_fraction: float,
    c_skeleton: float,
    c_water: float,
    c_ice: float,
    latent_mass: float,
    lambda_frozen: float,
    lambda_unfrozen: float,
    surface_c: float = -5.0,
    initial_c: float = 2.0,
) -> float:
    """Chaleur extraite à la surface depuis l'instant initial, en J/m².

    Le profil gelé est T = Ts + (0 − Ts) erf(z / 2√(αt)) / erf(η).
    """
    _c_ng, c_g, _latent, alpha_f, _alpha_u = _volumetric_pair(
        rho=rho,
        water_fraction=water_fraction,
        c_skeleton=c_skeleton,
        c_water=c_water,
        c_ice=c_ice,
        latent_mass=latent_mass,
        lambda_frozen=lambda_frozen,
        lambda_unfrozen=lambda_unfrozen,
    )
    eta = neumann_similarity(
        rho=rho,
        water_fraction=water_fraction,
        c_skeleton=c_skeleton,
        c_water=c_water,
        c_ice=c_ice,
        latent_mass=latent_mass,
        lambda_frozen=lambda_frozen,
        lambda_unfrozen=lambda_unfrozen,
        surface_c=surface_c,
        initial_c=initial_c,
    )
    seconds = float(t_days) * 86400.0
    return (
        2.0
        * lambda_frozen
        * (-surface_c)
        * math.sqrt(seconds / (math.pi * alpha_f))
        / math.erf(eta)
    )


def stefan_one_phase_lambda(*, volumetric_heat: float, volumetric_latent: float, surface_drop_c: float) -> float:
    """Racine du problème de Stefan à une phase, température initiale au changement de phase."""
    stefan = volumetric_heat * float(surface_drop_c) / volumetric_latent
    target = stefan / math.sqrt(math.pi)
    lo, hi = 1e-8, 1.0
    while hi * math.exp(hi * hi) * math.erf(hi) < target:
        hi *= 1.5
        if hi > 20.0:
            raise ValueError("La racine de Stefan à une phase n'est pas encadrée.")
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        value = mid * math.exp(mid * mid) * math.erf(mid)
        if value < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def stefan_one_phase_front(
    *,
    t_days: float,
    rho: float,
    water_fraction: float,
    c_skeleton: float,
    c_ice: float,
    latent_mass: float,
    lambda_frozen: float,
    surface_c: float = -5.0,
) -> float:
    """Front s = 2 λ √(α t). L'état initial est 0 °C, sans gradient dans la zone non gelée."""
    c_g = rho * c_skeleton + rho * water_fraction * c_ice
    latent = rho * water_fraction * latent_mass
    alpha = lambda_frozen / c_g
    lam = stefan_one_phase_lambda(
        volumetric_heat=c_g,
        volumetric_latent=latent,
        surface_drop_c=-surface_c,
    )
    return 2.0 * lam * math.sqrt(alpha * float(t_days) * 86400.0)


def stefan_one_phase_heat(
    *,
    t_days: float,
    rho: float,
    water_fraction: float,
    c_skeleton: float,
    c_ice: float,
    latent_mass: float,
    lambda_frozen: float,
    surface_c: float = -5.0,
) -> float:
    """Chaleur extraite à la surface, en J/m², pour le problème à une phase."""
    c_g = rho * c_skeleton + rho * water_fraction * c_ice
    latent = rho * water_fraction * latent_mass
    alpha = lambda_frozen / c_g
    lam = stefan_one_phase_lambda(
        volumetric_heat=c_g,
        volumetric_latent=latent,
        surface_drop_c=-surface_c,
    )
    seconds = float(t_days) * 86400.0
    return 2.0 * lambda_frozen * (-surface_c) * math.sqrt(seconds / (math.pi * alpha)) / math.erf(lam)


def conduction_temperature(
    z_m: float,
    t_days: float,
    *,
    diffusivity: float,
    surface_c: float,
    initial_c: float,
) -> float:
    """Température d'un massif semi-infini sans changement de phase."""
    if t_days <= 0.0:
        return float(initial_c)
    eta = float(z_m) / (2.0 * math.sqrt(diffusivity * float(t_days) * 86400.0))
    return float(surface_c) + (float(initial_c) - float(surface_c)) * math.erf(eta)


def conduction_extracted_heat(
    t_days: float,
    *,
    conductivity: float,
    diffusivity: float,
    surface_c: float,
    initial_c: float,
) -> float:
    """Chaleur sortie par la surface depuis l'instant initial, en J/m²."""
    seconds = float(t_days) * 86400.0
    return (
        2.0
        * conductivity
        * (float(initial_c) - float(surface_c))
        * math.sqrt(seconds / (math.pi * diffusivity))
    )

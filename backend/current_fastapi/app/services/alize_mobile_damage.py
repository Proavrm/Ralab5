"""Endommagement mobile d'une charge spéciale, profils transversaux Alizé.

PyMastic n'est pas modifié. Les champs mécaniques viennent du service
multi-roues déjà en place. Ce module n'intègre pas le dommage au maximum
d'une position fixe : pour chaque ordonnée Y, il cumule les montées du
signal longitudinal s(X), puis peut convoluer le profil par une gaussienne.

Intégrale continue sur une branche montante, loi s = K · N^b, α = −1/b :

    ΔD = ∫ α s^(α−1) ds / s_adm^α = (s_fin^α − s_début^α) / s_adm^α

Sur un signal échantillonné, la somme des incréments positifs de s^α
téléscope exactement cette intégrale entre les extrema capturés.
Le pas dx n'intervient que pour ne pas manquer un pic ou une vallée.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

GB_KC_FAMILY = ("GB3", "GB4")
RGRA916_PLATFORM_A_UDEF = 16000.0
RGRA916_PLATFORM_B = -0.222


def alpha_from_slope(slope: float) -> float:
    value = float(slope)
    if value == 0.0:
        raise ValueError("Pente b nulle : alpha = -1/b est indéfini.")
    if value > 0.0:
        raise ValueError("Pente b positive : la loi de fatigue attend b < 0.")
    return -1.0 / value


def rising_damage(signal: np.ndarray, admissible: float, alpha: float) -> float:
    """Dommage d'une ligne X ordonnée. Seules les montées comptent.

    Un zéro est ajouté avant le premier échantillon : le chargement part
    du repos. La descente finale n'ajoute rien.
    """
    if admissible <= 0.0:
        raise ValueError("Sollicitation admissible non positive.")
    values = np.maximum(np.asarray(signal, dtype=np.float64), 0.0)
    if values.size == 0:
        return 0.0
    reduced = np.concatenate((np.zeros(1, dtype=np.float64), values)) / float(admissible)
    powered = np.power(reduced, float(alpha))
    rises = np.diff(powered)
    return float(np.maximum(rises, 0.0).sum())


def transverse_profile(
    signal_yx: np.ndarray,
    admissible: float,
    alpha: float,
) -> np.ndarray:
    """D0(Y) à partir de s[Y, X], X croissant sur l'axe 1."""
    grid = np.asarray(signal_yx, dtype=np.float64)
    if grid.ndim != 2:
        raise ValueError("Le signal longitudinal doit être un tableau Y × X.")
    return np.array(
        [rising_damage(grid[row], admissible, alpha) for row in range(grid.shape[0])],
        dtype=np.float64,
    )


def gaussian_kernel(spacing_m: float, sigma_m: float) -> tuple[np.ndarray, float]:
    """Poids φ(u)·Δu sur ±4 σ. La somme vaut 1 à la perte de queue près."""
    if sigma_m < 0.0:
        raise ValueError("Écart-type de balayage négatif.")
    if sigma_m == 0.0:
        return np.ones(1, dtype=np.float64), 1.0
    if spacing_m <= 0.0:
        raise ValueError("Pas transversal non positif.")
    half = int(math.ceil(5.0 * sigma_m / spacing_m))
    offsets = np.arange(-half, half + 1, dtype=np.float64) * spacing_m
    density = np.exp(-0.5 * (offsets / sigma_m) ** 2) / (sigma_m * math.sqrt(2.0 * math.pi))
    weights = density * spacing_m
    return weights, float(weights.sum())


def convolve_wander(ordinates_m: np.ndarray, damage: np.ndarray, sigma_m: float) -> dict[str, Any]:
    """Dbal = D0 convolué par une normale centrée. sigma = 0 laisse D0 inchangé."""
    y_m = np.asarray(ordinates_m, dtype=np.float64)
    profile = np.asarray(damage, dtype=np.float64)
    if y_m.shape != profile.shape or y_m.ndim != 1:
        raise ValueError("Y et D0 doivent être deux vecteurs de même longueur.")
    if y_m.size < 2:
        raise ValueError("Profil transversal trop court pour un balayage.")
    spacing = np.diff(y_m)
    if not np.allclose(spacing, spacing[0], rtol=0.0, atol=1e-9):
        raise ValueError("Le profil transversal doit être à pas constant.")
    if float(sigma_m) == 0.0:
        return {
            "y_m": y_m,
            "damage": profile.copy(),
            "sigma_m": 0.0,
            "weight_sum": 1.0,
            "edge_damage_ratio": _edge_ratio(profile),
        }
    weights, weight_sum = gaussian_kernel(float(spacing[0]), float(sigma_m))
    blurred = np.convolve(profile, weights, mode="same")
    return {
        "y_m": y_m,
        "damage": blurred,
        "sigma_m": float(sigma_m),
        "weight_sum": weight_sum,
        "edge_damage_ratio": _edge_ratio(profile),
    }


def cumulate_profiles(profiles: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    """Somme point par point. Les maxima des profils ne sont pas additionnés."""
    if not profiles:
        raise ValueError("Aucun profil à cumuler.")
    reference_y, total = profiles[0]
    reference_y = np.asarray(reference_y, dtype=np.float64)
    total = np.asarray(total, dtype=np.float64).copy()
    for ordinates, damage in profiles[1:]:
        ordinates = np.asarray(ordinates, dtype=np.float64)
        damage = np.asarray(damage, dtype=np.float64)
        if ordinates.shape != reference_y.shape or not np.allclose(ordinates, reference_y):
            raise ValueError("Les profils cumulés n'ont pas les mêmes ordonnées.")
        total += damage
    return reference_y, total


def equivalent_axle_kn(axles: list[dict[str, float]], alpha: float = 5.0) -> float:
    """Peq = (Σ nj (Cm·Pj)^α / Σ nj)^(1/α). Pj en kN."""
    if alpha <= 0.0:
        raise ValueError("Exposant Peq non positif.")
    if not axles:
        raise ValueError("Aucun essieu pour Peq.")
    numerator = 0.0
    count = 0.0
    for axle in axles:
        number = float(axle["n"])
        load = float(axle["load_kn"])
        factor = float(axle["cm"])
        if number <= 0.0 or load <= 0.0 or factor <= 0.0:
            raise ValueError("nj, Pj et Cm doivent être strictement positifs.")
        numerator += number * (factor * load) ** alpha
        count += number
    return float((numerator / count) ** (1.0 / alpha))


def kc_gb3_gb4(equivalent_kn: float) -> float:
    """Kc de la famille GB3/GB4 seulement. 1,30 ; interpolation ; 1,70.

    Cette fonction ne s'applique pas aux autres familles.
    """
    load = float(equivalent_kn)
    if load <= 130.0:
        return 1.30
    if load >= 200.0:
        return 1.70
    return 1.30 + 0.40 * (load - 130.0) / 70.0


def eps_z_admissible_rgra916(passages: float) -> float:
    """εz,adm = 16000 · N^(−0,222). A reste 16000, sans branche à 12000."""
    number = float(passages)
    if number <= 0.0:
        raise ValueError("Nombre de passages non positif.")
    return RGRA916_PLATFORM_A_UDEF * number ** RGRA916_PLATFORM_B


def mirror_symmetric_profile(ordinates_m: np.ndarray, damage: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Étend un profil Y ≥ 0, symétrique, vers les Y négatifs."""
    y_m = np.asarray(ordinates_m, dtype=np.float64)
    values = np.asarray(damage, dtype=np.float64)
    if y_m.size == 0 or float(y_m[0]) < -1e-12:
        raise ValueError("Le profil à mirroir doit commencer à Y = 0.")
    if np.any(np.diff(y_m) <= 0.0):
        raise ValueError("Ordonnées non croissantes.")
    full_y = np.concatenate((-y_m[:0:-1], y_m))
    full_d = np.concatenate((values[:0:-1], values))
    return full_y, full_d


def grid_signals(
    *,
    layers: list[dict],
    platform: dict,
    wheels: list[dict],
    x_m: np.ndarray,
    y_m: np.ndarray,
) -> dict[str, Any]:
    """Champs εt et εz sur une grille, via le service multi-roues existant.

    εt est la traction horizontale principale positive à la base de la
    dernière couche bitumineuse. εz est la compression verticale positive
    au sommet de la plateforme. Les deux sont en µdef.
    """
    from app.services.alize_special_load import compute_special_load_strains

    abscissa = np.asarray(x_m, dtype=np.float64)
    ordinates = np.asarray(y_m, dtype=np.float64)
    xx, yy = np.meshgrid(abscissa, ordinates, indexing="xy")
    outcome = compute_special_load_strains(
        layers=layers,
        platform=platform,
        wheels=wheels,
        points=list(zip(xx.ravel(), yy.ravel())),
        include_fields=True,
    )
    shape = (ordinates.size, abscissa.size)
    fields = outcome["fields"]
    return {
        "x_m": abscissa,
        "y_m": ordinates,
        "epsilon_t_udef": np.asarray(fields["eps_t_udef"], dtype=np.float64).reshape(shape),
        "epsilon_z_udef": np.asarray(fields["eps_z_udef"], dtype=np.float64).reshape(shape),
        "z_eps_t_mm": outcome["depths"]["z_eps_t_mm"],
        "z_eps_z_mm": outcome["depths"]["z_eps_z_mm"],
        "materiau_eps_t": outcome["depths"]["materiau_eps_t"],
        "elapsed_s": outcome["elapsed_s"],
        "n_kernel_calls": outcome["n_kernel_calls"],
        "stack": outcome["stack"],
    }


def _edge_ratio(profile: np.ndarray) -> float:
    peak = float(np.max(profile)) if profile.size else 0.0
    if peak <= 0.0:
        return 0.0
    return float(max(profile[0], profile[-1]) / peak)

"""Charge spéciale multiroues — appel du noyau existant, sans le modifier.

Une roue = un appel à _pymastic_core (q, a, distances radiales).
Les déformations radiales et tangentielles sont tournées dans le plan XY
avant d'être sommées. Le noyau n'est pas recalibré.
"""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from app.services.alize_mecanique import (
    _pymastic_core,
    build_elastic_stack,
    critical_depths_mm,
)
from app.services.alize_reglementaire import is_bituminous_layer, is_platform_layer, is_unbound_layer
# Suggestions de pas pour l'interface. Ce ne sont pas des données de dossier.
GRID_SUGGESTIONS = {
    "preview_step_m": 0.20,
    "final_step_m": 0.10,
    "refine_step_m": 0.025,
    "refine_span_m": 0.20,
    "auto_margin_m": 0.50,
}

G_KN_PER_TONNE = 9.81
MAX_GRID_POINTS = 12_000
MODULE_STATUTS = ("dossier", "hypothese", "mesure", "a_confirmer")
_RADIUS_WARN_ABS_M = 0.005
_RADIUS_WARN_REL = 0.02


def contact_radius_m(force_kn: float, pressure_mpa: float) -> float:
    """a = sqrt(F / (pi p)), F en kN, p en MPa, a en m."""
    if force_kn <= 0 or pressure_mpa <= 0:
        raise ValueError("Rayon de contact : force et pression doivent être strictement positives.")
    return math.sqrt((float(force_kn) * 1000.0) / (math.pi * float(pressure_mpa) * 1e6))


def rotate_horizontal_tensor(eps_r, eps_t, theta):
    """Tenseur diagonal (εr, εt, cisaillement rt nul) vers εx, εy, εxy.

    εxy est la composante tensorielle, pas le cisaillement ingénieur.
    γxy = 2 εxy.
    """
    c = np.cos(theta)
    s = np.sin(theta)
    c2 = c * c
    s2 = s * s
    eps_x = eps_r * c2 + eps_t * s2
    eps_y = eps_r * s2 + eps_t * c2
    eps_xy = (eps_r - eps_t) * s * c
    return eps_x, eps_y, eps_xy


def engineering_shear(eps_xy):
    return 2.0 * eps_xy


def principal_horizontal(eps_x, eps_y, eps_xy):
    """Déformations principales du plan horizontal. eps_xy est tensoriel."""
    average = 0.5 * (eps_x + eps_y)
    radius = np.sqrt((0.5 * (eps_x - eps_y)) ** 2 + eps_xy ** 2)
    return average + radius, average - radius


def tensile_principal(eps_1, eps_2):
    """Plus grande traction horizontale. Convention noyau : compression positive."""
    return np.maximum(np.maximum(-eps_1, -eps_2), 0.0)


def normalize_wheels(wheels: list[dict] | None) -> tuple[list[dict[str, Any]], list[str]]:
    if not wheels:
        raise ValueError("Charge spéciale : aucune roue. Pas de repli vers le jumelage français.")
    out: list[dict[str, Any]] = []
    warnings: list[str] = []
    for index, raw in enumerate(wheels):
        if not isinstance(raw, dict):
            raise ValueError(f"Roue {index + 1} illisible.")
        wheel_id = str(raw.get("id") or f"R{index + 1}").strip() or f"R{index + 1}"
        try:
            x_m = float(raw["x_m"])
            y_m = float(raw["y_m"])
            force_kn = float(raw["force_kn"])
            pressure_mpa = float(raw["pressure_mpa"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Roue {wheel_id} : X, Y, force (kN) et pression (MPa) sont obligatoires."
            ) from exc
        if force_kn <= 0 or pressure_mpa <= 0:
            raise ValueError(f"Roue {wheel_id} : force et pression doivent être strictement positives.")
        computed = contact_radius_m(force_kn, pressure_mpa)
        given = raw.get("radius_m")
        if given in (None, ""):
            radius = computed
            source = "calcule_F_p"
            ecart = None
        else:
            try:
                radius = float(given)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Roue {wheel_id} : rayon illisible.") from exc
            if radius <= 0:
                raise ValueError(f"Roue {wheel_id} : rayon nul ou négatif.")
            source = "saisi"
            ecart = radius - computed
            tol = max(_RADIUS_WARN_ABS_M, _RADIUS_WARN_REL * computed)
            if abs(ecart) > tol:
                warnings.append(
                    f"Roue {wheel_id} : rayon saisi {radius:.4f} m, "
                    f"rayon F/p {computed:.4f} m, écart {ecart * 1000:.1f} mm. "
                    "Le rayon saisi est conservé."
                )
        out.append({
            "id": wheel_id,
            "x_m": x_m,
            "y_m": y_m,
            "force_kn": force_kn,
            "pressure_mpa": pressure_mpa,
            "radius_m": radius,
            "radius_source": source,
            "radius_calcule_m": computed,
            "radius_ecart_m": ecart,
        })
    return out, warnings


def assert_unbound_module_status(layers: list[dict] | None) -> None:
    for layer in layers or []:
        if is_platform_layer(layer) or not is_unbound_layer(layer):
            continue
        status = str((layer.get("meta") or {}).get("module_statut") or "").strip().lower()
        name = layer.get("materiau") or "couche non liée"
        if status not in MODULE_STATUTS:
            raise ValueError(
                f"Statut du module manquant pour {name} "
                "(dossier, hypothèse, mesuré ou à confirmer). "
                "Le module de la plateforme n'est pas recopié."
            )


def axis_values(vmin: float, vmax: float, step: float) -> np.ndarray:
    if step <= 0:
        raise ValueError("Pas de grille nul ou négatif.")
    if vmax < vmin:
        raise ValueError("Borne maximale de grille inférieure à la borne minimale.")
    n = int(round((float(vmax) - float(vmin)) / float(step)))
    if n < 0 or n > 4000:
        raise ValueError("Axe de grille trop long pour le pas demandé.")
    return float(vmin) + float(step) * np.arange(n + 1, dtype=np.float64)


def grid_points(grid: dict | None) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    grid = grid or {}
    try:
        x_min = float(grid["x_min"])
        x_max = float(grid["x_max"])
        y_min = float(grid["y_min"])
        y_max = float(grid["y_max"])
        step_x = float(grid["step_x"])
        step_y = float(grid["step_y"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "Grille incomplète : X min, X max, Y min, Y max, pas X et pas Y sont obligatoires."
        ) from exc
    xs = axis_values(x_min, x_max, step_x)
    ys = axis_values(y_min, y_max, step_y)
    xx, yy = np.meshgrid(xs, ys, indexing="xy")
    points_x = xx.ravel()
    points_y = yy.ravel()
    if points_x.size > MAX_GRID_POINTS:
        raise ValueError(
            f"Grille de {int(points_x.size)} points (plafond {MAX_GRID_POINTS}). "
            "Augmenter le pas, ou lancer PREVIEW puis un raffinement local."
        )
    meta = {
        "x_min": x_min,
        "x_max": x_max,
        "y_min": y_min,
        "y_max": y_max,
        "step_x": step_x,
        "step_y": step_y,
        "n_x": int(xs.size),
        "n_y": int(ys.size),
        "n_points": int(points_x.size),
    }
    return points_x, points_y, meta


def grid_around_wheels(
    wheels: list[dict],
    *,
    margin_m: float | None = None,
    step_m: float | None = None,
) -> dict[str, float]:
    normalized, _warnings = normalize_wheels(wheels)
    margin = GRID_SUGGESTIONS["auto_margin_m"] if margin_m is None else float(margin_m)
    step = GRID_SUGGESTIONS["preview_step_m"] if step_m is None else float(step_m)
    pad = margin + max(item["radius_m"] for item in normalized)
    return {
        "x_min": min(item["x_m"] for item in normalized) - pad,
        "x_max": max(item["x_m"] for item in normalized) + pad,
        "y_min": min(item["y_m"] for item in normalized) - pad,
        "y_max": max(item["y_m"] for item in normalized) + pad,
        "step_x": step,
        "step_y": step,
    }


def _evaluate_points(
    wheels: list[dict],
    x_m: np.ndarray,
    y_m: np.ndarray,
    z_mm: np.ndarray,
    h_mm: np.ndarray,
    modulus: np.ndarray,
    nu: np.ndarray,
) -> dict[str, np.ndarray]:
    """Un rayon par appel.

    _pymastic_core accepte un vecteur x, mais les nœuds de quadrature Hankel
    sont construits à partir de tous ces rayons puis tronqués. Un vecteur qui
    mélange des distances très différentes fausse les points proches des roues.
    Les deux profondeurs, elles, voyagent ensemble : elles ne pilotent pas cette
    quadrature. Le noyau n'est pas modifié.
    """
    n_z = int(z_mm.size)
    n_pts = int(x_m.size)
    acc_x = np.zeros((n_z, n_pts))
    acc_y = np.zeros((n_z, n_pts))
    acc_xy = np.zeros((n_z, n_pts))
    acc_z = np.zeros((n_z, n_pts))
    acc_sx = np.zeros((n_z, n_pts))
    acc_sy = np.zeros((n_z, n_pts))
    acc_sxy = np.zeros((n_z, n_pts))
    acc_sz = np.zeros((n_z, n_pts))
    for wheel in wheels:
        dx = x_m - float(wheel["x_m"])
        dy = y_m - float(wheel["y_m"])
        radius_mm = np.hypot(dx, dy) * 1000.0
        theta = np.arctan2(dy, dx)
        q = float(wheel["pressure_mpa"])
        a_mm = float(wheel["radius_m"]) * 1000.0
        # 2 ou 3 distances : même appel que le calcul routier historique, pour le retrouver.
        # Au-delà, un seul rayon par appel : la quadrature du noyau se dérègle si on mélange
        # beaucoup de distances très différentes.
        chunks = [np.arange(n_pts)] if n_pts <= 3 else [np.array([ip]) for ip in range(n_pts)]
        for chunk in chunks:
            resp = _pymastic_core(
                q,
                a_mm,
                radius_mm[chunk],
                z_mm,
                h_mm,
                modulus,
                nu,
            )
            for local, ip in enumerate(chunk):
                th = np.array([theta[ip]])
                for iz in range(n_z):
                    ex, ey, exy = rotate_horizontal_tensor(
                        np.array([resp["Strain_R"][iz, local]]),
                        np.array([resp["Strain_T"][iz, local]]),
                        th,
                    )
                    acc_x[iz, ip] += float(ex[0])
                    acc_y[iz, ip] += float(ey[0])
                    acc_xy[iz, ip] += float(exy[0])
                    acc_z[iz, ip] += float(resp["Strain_Z"][iz, local])
                    sx, sy, sxy = rotate_horizontal_tensor(
                        np.array([resp["Stress_R"][iz, local]]),
                        np.array([resp["Stress_T"][iz, local]]),
                        th,
                    )
                    acc_sx[iz, ip] += float(sx[0])
                    acc_sy[iz, ip] += float(sy[0])
                    acc_sxy[iz, ip] += float(sxy[0])
                    acc_sz[iz, ip] += float(resp["Stress_Z"][iz, local])
    return {
        "eps_x": acc_x,
        "eps_y": acc_y,
        "eps_xy": acc_xy,
        "eps_z": acc_z,
        "sigma_x": acc_sx,
        "sigma_y": acc_sy,
        "tau_xy": acc_sxy,
        "sigma_z": acc_sz,
    }


def _peak(field: dict[str, np.ndarray], x_m: np.ndarray, y_m: np.ndarray, *, tension: bool) -> dict[str, Any]:
    iz = 0 if tension else 1
    eps_1, eps_2 = principal_horizontal(field["eps_x"][iz], field["eps_y"][iz], field["eps_xy"][iz])
    if tension:
        score = tensile_principal(eps_1, eps_2)
    else:
        score = np.maximum(field["eps_z"][iz], 0.0)
    index = int(np.argmax(score))
    return _point_report(field, x_m, y_m, iz, index, eps_1[index], eps_2[index], float(score[index]))


def _point_report(field, x_m, y_m, iz, index, eps_1, eps_2, score) -> dict[str, Any]:
    eps_x = float(field["eps_x"][iz, index])
    eps_y = float(field["eps_y"][iz, index])
    eps_xy = float(field["eps_xy"][iz, index])
    return {
        "x_m": float(x_m[index]),
        "y_m": float(y_m[index]),
        "udef": round(score * 1e6, 2),
        "eps_x_udef": round(-eps_x * 1e6, 2),
        "eps_y_udef": round(-eps_y * 1e6, 2),
        "gamma_xy_udef": round(float(engineering_shear(eps_xy)) * 1e6, 2),
        "eps_xy_udef": round(eps_xy * 1e6, 2),
        "eps_z_udef": round(max(float(field["eps_z"][iz, index]), 0.0) * 1e6, 2),
        "sigma_x_mpa": round(float(field["sigma_x"][iz, index]), 4),
        "sigma_y_mpa": round(float(field["sigma_y"][iz, index]), 4),
        "sigma_z_mpa": round(float(field["sigma_z"][iz, index]), 4),
        "tau_xy_mpa": round(float(field["tau_xy"][iz, index]), 4),
        "signe": "traction horizontale positive en µdef ; contraintes en MPa, compression positive (noyau)",
    }


def _unique_points(x_a: np.ndarray, y_a: np.ndarray, x_b: np.ndarray, y_b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    stacked = np.column_stack((
        np.concatenate((x_a, x_b)),
        np.concatenate((y_a, y_b)),
    ))
    rounded = np.round(stacked, 6)
    _unique, index = np.unique(rounded, axis=0, return_index=True)
    kept = stacked[np.sort(index)]
    return kept[:, 0], kept[:, 1]


def _serial_fields(field: dict[str, np.ndarray], x_m: np.ndarray, y_m: np.ndarray, grid_meta: dict) -> dict[str, Any]:
    """εt principale et εz en µdef, un scalaire par point de la grille commune."""
    eps_1, eps_2 = principal_horizontal(field["eps_x"][0], field["eps_y"][0], field["eps_xy"][0])
    tension = tensile_principal(eps_1, eps_2) * 1e6
    vertical = np.maximum(field["eps_z"][1], 0.0) * 1e6
    return {
        "x_m": [float(value) for value in x_m],
        "y_m": [float(value) for value in y_m],
        "n_x": int(grid_meta.get("n_x") or x_m.size),
        "n_y": int(grid_meta.get("n_y") or 1),
        "eps_t_udef": [float(value) for value in tension],
        "eps_z_udef": [float(value) for value in vertical],
    }


def compute_special_load_strains(
    *,
    layers: list[dict],
    platform: dict | None = None,
    wheels: list[dict] | None = None,
    grid: dict | None = None,
    points: list[tuple[float, float]] | None = None,
    refine: bool = False,
    refine_span_m: float | None = None,
    refine_step_m: float | None = None,
    include_fields: bool = False,
) -> dict[str, Any]:
    started = time.perf_counter()
    assert_unbound_module_status(layers)
    normalized, wheel_warnings = normalize_wheels(wheels)
    h_mm, modulus, nu, meta, iface_warnings = build_elastic_stack(layers, platform)
    depths = critical_depths_mm(meta, h_mm)
    if points:
        x_m = np.array([float(p[0]) for p in points], dtype=np.float64)
        y_m = np.array([float(p[1]) for p in points], dtype=np.float64)
        grid_meta = {"mode": "points", "n_points": int(x_m.size), "n_x": int(x_m.size), "n_y": 1}
    else:
        x_m, y_m, grid_meta = grid_points(grid)
        grid_meta["mode"] = "grille"
    z_mm = np.array([depths["z_eps_t_mm"], depths["z_eps_z_mm"]], dtype=np.float64)
    field = _evaluate_points(
        normalized, x_m, y_m, z_mm, np.array(h_mm), np.array(modulus), np.array(nu),
    )
    stored_fields = _serial_fields(field, x_m, y_m, grid_meta) if include_fields else None
    peak_t = _peak(field, x_m, y_m, tension=True)
    peak_z = _peak(field, x_m, y_m, tension=False)
    evaluated_points = None
    if points is not None:
        evaluated_points = []
        for index in range(int(x_m.size)):
            eps_1, eps_2 = principal_horizontal(
                np.array([field["eps_x"][0, index]]),
                np.array([field["eps_y"][0, index]]),
                np.array([field["eps_xy"][0, index]]),
            )
            score = float(tensile_principal(eps_1, eps_2)[0])
            evaluated_points.append(
                _point_report(field, x_m, y_m, 0, index, float(eps_1[0]), float(eps_2[0]), score)
            )
    refined = False
    if refine and not points:
        span = GRID_SUGGESTIONS["refine_span_m"] if refine_span_m is None else float(refine_span_m)
        step = GRID_SUGGESTIONS["refine_step_m"] if refine_step_m is None else float(refine_step_m)
        fine_x_t = axis_values(peak_t["x_m"] - span, peak_t["x_m"] + span, step)
        fine_y_t = axis_values(peak_t["y_m"] - span, peak_t["y_m"] + span, step)
        fine_x_z = axis_values(peak_z["x_m"] - span, peak_z["x_m"] + span, step)
        fine_y_z = axis_values(peak_z["y_m"] - span, peak_z["y_m"] + span, step)
        xx_t, yy_t = np.meshgrid(fine_x_t, fine_y_t, indexing="xy")
        xx_z, yy_z = np.meshgrid(fine_x_z, fine_y_z, indexing="xy")
        fx, fy = _unique_points(xx_t.ravel(), yy_t.ravel(), xx_z.ravel(), yy_z.ravel())
        # Le maximum grossier reste dans le jeu, même s'il tombe entre deux pas fins.
        fx = np.concatenate((fx, np.array([peak_t["x_m"], peak_z["x_m"]])))
        fy = np.concatenate((fy, np.array([peak_t["y_m"], peak_z["y_m"]])))
        if fx.size > MAX_GRID_POINTS:
            raise ValueError(
                f"Raffinement de {int(fx.size)} points (plafond {MAX_GRID_POINTS}). "
                "Réduire l'emprise ou augmenter le pas fin."
            )
        fine = _evaluate_points(
            normalized, fx, fy, z_mm, np.array(h_mm), np.array(modulus), np.array(nu),
        )
        peak_t = _peak(fine, fx, fy, tension=True)
        peak_z = _peak(fine, fx, fy, tension=False)
        refined = True
        grid_meta = {
            **grid_meta,
            "refine": True,
            "refine_span_m": span,
            "refine_step_m": step,
            "n_points_refine": int(fx.size),
        }
    finite = [item for item in meta if not item.get("halfspace")]
    elapsed = time.perf_counter() - started
    n_points = int(grid_meta.get("n_points") or x_m.size)
    n_calls = n_points * len(normalized)
    if refined:
        n_calls += int(grid_meta.get("n_points_refine") or 0) * len(normalized)
    warnings = list(iface_warnings) + list(wheel_warnings)
    outcome = {
        "ok": True,
        "engine": "ralab_charge_speciale_v1",
        "kind": "calcul_mecanique_charge_speciale",
        "reglementaire": False,
        "message": "Résultat mécanique uniquement",
        "elapsed_s": round(elapsed, 3),
        "n_points": n_points,
        "n_wheels": len(normalized),
        "n_depths": 2,
        "n_kernel_calls": n_calls,
        "cost_points_times_wheels": n_calls,
        "poids_total_kn": round(sum(item["force_kn"] for item in normalized), 3),
        "poids_total_t": round(sum(item["force_kn"] for item in normalized) / G_KN_PER_TONNE, 3),
        "wheels": normalized,
        "grid": grid_meta,
        "refined": refined,
        "depths": {
            "z_eps_t_mm": depths["z_eps_t_mm"],
            "z_eps_z_mm": depths["z_eps_z_mm"],
            "materiau_eps_t": depths["materiau_eps_t"],
            "materiau_eps_z": depths["materiau_eps_z"],
        },
        "stack": {
            "n_couches_finies": len(finite),
            "H_mm": [item.get("h_mm") for item in finite],
            "E_mpa": [item.get("E") for item in meta],
            "nu": [item.get("nu") for item in meta],
            "materiaux": [item.get("materiau") for item in meta],
        },
        "eps_t": peak_t,
        "eps_z": peak_z,
        "evaluated_points": evaluated_points,
        "warnings": warnings,
    }
    if stored_fields is not None:
        # Grille saisie, avant le raffinement local des pics : les états de
        # dommage doivent partager exactement les mêmes points.
        outcome["fields"] = stored_fields
    return outcome


def _grid_from_params(params: dict | None, grid: dict | None) -> dict:
    if grid:
        return grid
    stored = (params or {}).get("special_grid") or {}
    if not stored:
        raise ValueError("Grille absente : saisir les bornes et les pas, ou utiliser AUTO autour du chargement.")
    return stored


def run_special_load_payload(
    *,
    layers: list[dict],
    platform: dict | None = None,
    params: dict | None = None,
    wheels: list[dict] | None = None,
    grid: dict | None = None,
    points: list[tuple[float, float]] | None = None,
    refine: bool | None = None,
) -> dict[str, Any]:
    params = params or {}
    if str(params.get("charge_type") or "") not in {"", "charge_speciale"} and wheels is None:
        raise ValueError("Le calcul multiroues exige charge_type = charge_speciale.")
    selected = wheels if wheels is not None else ((params.get("special_load") or {}).get("wheels"))
    selected_grid = None if points else _grid_from_params(params, grid)
    if refine is None:
        refine = bool((selected_grid or {}).get("refine"))
    return compute_special_load_strains(
        layers=layers,
        platform=platform,
        wheels=selected,
        grid=selected_grid,
        points=points,
        refine=bool(refine),
        refine_span_m=(selected_grid or {}).get("refine_span_m"),
        refine_step_m=(selected_grid or {}).get("refine_step_m"),
    )


def finite_layer_indexes(layers: list[dict] | None) -> list[int]:
    return [index for index, layer in enumerate(layers or []) if not is_platform_layer(layer)]


def clone_with_thicknesses(layers: list[dict], thicknesses_cm: list[float]) -> list[dict]:
    """Applique une épaisseur par couche finie, dans l'ordre, sans fusionner."""
    indexes = finite_layer_indexes(layers)
    values = [float(value) for value in thicknesses_cm]
    if len(values) != len(indexes):
        raise ValueError(
            f"Variante de {len(values)} épaisseur(s) pour {len(indexes)} couche(s) finie(s). "
            "Donner une épaisseur par couche, support exclu."
        )
    if any(value <= 0 for value in values):
        raise ValueError("Épaisseur nulle ou négative.")
    cloned = [dict(layer) for layer in layers]
    for index, thickness in zip(indexes, values):
        cloned[index]["epaisseur"] = thickness
    return cloned


def matrix_layer_sets(
    layers: list[dict],
    *,
    variants: list[list[float]] | None = None,
    gb_cm: list[float] | None = None,
    gnt_cm: list[float] | None = None,
) -> list[tuple[str, list[dict]]]:
    """Liste de structures. `variants` est le chemin générique.

    Le couple gb_cm × gnt_cm reste un raccourci : deux couches liées de même
    épaisseur et une couche non liée. Il n'est pas exigé pour calculer.
    """
    if variants:
        sets = []
        for thicknesses in variants:
            cloned = clone_with_thicknesses(layers, thicknesses)
            label = " + ".join(f"{float(value):g} cm" for value in thicknesses)
            sets.append((label, cloned))
        return sets
    thicknesses_gb = [float(value) for value in (gb_cm or [])]
    thicknesses_gnt = [float(value) for value in (gnt_cm or [])]
    if not thicknesses_gb or not thicknesses_gnt:
        raise ValueError(
            "Matrice : fournir une liste de variantes, ou le raccourci "
            "deux couches liées identiques × une couche non liée."
        )
    bituminous: list[int] = []
    unbound: list[int] = []
    for index, layer in enumerate(layers or []):
        if is_platform_layer(layer):
            continue
        if is_bituminous_layer(layer):
            bituminous.append(index)
        elif is_unbound_layer(layer):
            unbound.append(index)
    if len(bituminous) != 2 or len(unbound) != 1:
        raise ValueError(
            "Le raccourci deux couches liées identiques plus une couche non liée "
            f"ne correspond pas à cette structure "
            f"({len(bituminous)} liée(s), {len(unbound)} non liée(s)). "
            "Passer variants : une épaisseur par couche finie."
        )
    sets = []
    for gb in thicknesses_gb:
        for gnt in thicknesses_gnt:
            cloned = [dict(layer) for layer in layers]
            for index in bituminous:
                cloned[index]["epaisseur"] = gb
            cloned[unbound[0]]["epaisseur"] = gnt
            sets.append((f"{gb:g}+{gb:g} cm + non liée {gnt:g} cm", cloned))
    return sets


def run_special_matrix_payload(
    *,
    layers: list[dict],
    platform: dict | None = None,
    params: dict | None = None,
    gb_cm: list[float] | None = None,
    gnt_cm: list[float] | None = None,
    variants: list[list[float]] | None = None,
) -> dict[str, Any]:
    sets = matrix_layer_sets(layers, variants=variants, gb_cm=gb_cm, gnt_cm=gnt_cm)
    rows: list[dict[str, Any]] = []
    started = time.perf_counter()
    for label, cloned in sets:
        outcome = run_special_load_payload(layers=cloned, platform=platform, params=params)
        finite = [layer for layer in cloned if not is_platform_layer(layer)]
        rows.append({
            "structure": label,
            "epaisseurs_cm": [layer.get("epaisseur") for layer in finite],
            "n_couches_finies": outcome["stack"]["n_couches_finies"],
            "H_mm": outcome["stack"]["H_mm"],
            "eps_t_udef": outcome["eps_t"]["udef"],
            "x_eps_t_m": outcome["eps_t"]["x_m"],
            "y_eps_t_m": outcome["eps_t"]["y_m"],
            "eps_z_udef": outcome["eps_z"]["udef"],
            "x_eps_z_m": outcome["eps_z"]["x_m"],
            "y_eps_z_m": outcome["eps_z"]["y_m"],
            "elapsed_s": outcome["elapsed_s"],
            "warnings": outcome["warnings"],
        })
    return {
        "ok": True,
        "engine": "ralab_charge_speciale_v1",
        "kind": "matrice_mecanique_charge_speciale",
        "reglementaire": False,
        "message": "Résultat mécanique uniquement",
        "elapsed_s": round(time.perf_counter() - started, 3),
        "rows": rows,
    }

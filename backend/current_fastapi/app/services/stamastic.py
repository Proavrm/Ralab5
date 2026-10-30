"""StaMastic — charges statiques et quasi-statiques.

Moteur de calcul seulement. Il prépare des appuis circulaires ou rectangulaires,
appelle le noyau PyMastic déjà porté dans RaLab, superpose les contributions au
même point et rend les extrema. Il ne choisit ni module, ni norme, ni admissible.

Un rectangle est une somme de disques de même aire que des cellules égales.
L'union de ces disques n'est pas le rectangle : c'est une quadrature de la
charge surfacique. PyMastic n'est pas modifié.
"""

from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from app.services.alize_mecanique import build_elastic_stack
from app.services.alize_special_load import (
    GRID_SUGGESTIONS,
    MAX_GRID_POINTS,
    _evaluate_points,
    _unique_points,
    axis_values,
    grid_around_wheels,
    grid_points,
    normalize_wheels,
    principal_horizontal,
)

ENGINE = "stamastic_v0.2"
NOT_IMPLEMENTED = "NOT_IMPLEMENTED_STAMASTIC_V01"
INTERFACE_OFFSET_MM = 0.01
LOADING_MODES = ("static", "quasi_static")

SIGN_CONVENTIONS = {
    "kernel": (
        "Compression positive pour les contraintes normales et les déformations "
        "normales, comme _pymastic_core. Contraintes en MPa. Déformations sans "
        "dimension. tau_xy et epsilon_xy sont les composantes tensorielles. "
        "Le cisaillement ingénieur est gamma_xy = 2 epsilon_xy."
    ),
    "derived": (
        "Traction positive en µdef : valeur = -déformation_noyau × 1e6. "
        "Traction horizontale principale = -min(ε1, ε2) × 1e6, sans écrêtage à zéro. "
        "Compression horizontale principale = max(ε1, ε2) × 1e6, compression positive. "
        "Ces grandeurs sont séparées des valeurs brutes du noyau."
    ),
}


class StamasticNotImplemented(NotImplementedError):
    code = NOT_IMPLEMENTED

    def __init__(self, footprint: str) -> None:
        self.footprint = footprint
        super().__init__(
            f"{NOT_IMPLEMENTED}: empreinte « {footprint} » non calculée en V0.1."
        )


@dataclass
class StaticLoadCase:
    id: str
    label: str = ""
    loading_mode: str = "static"
    supports: list[dict[str, Any]] = field(default_factory=list)
    temperature_C: float | None = None
    load_duration_s: float | None = None


def kernel_call_count(n_points: int, n_loads: int) -> int:
    """Nombre d'appels _pymastic_core réalisé par _evaluate_points.

    Au plus trois distances radiales voyagent dans un seul appel.
    Au-delà, un appel par point et par appui.
    """
    if n_points <= 0 or n_loads <= 0:
        return 0
    per_load = 1 if n_points <= 3 else n_points
    return per_load * n_loads


def resolve_depths(meta: list[dict], h_mm: list[float], queries: list[dict]) -> list[dict[str, Any]]:
    """Cotes demandées par RaLab, avec le décalage d'interface de 0,01 mm."""
    if not queries:
        raise ValueError("Aucune profondeur. RaLab doit fournir les cotes de calcul.")
    cursor = 0.0
    real: list[dict[str, float | str]] = []
    for item in meta:
        if item.get("halfspace"):
            continue
        height = float(item["h_mm"])
        start = cursor
        cursor += height
        if item.get("virtual_interface"):
            continue
        real.append({"start_mm": start, "end_mm": cursor, "materiau": item.get("materiau") or ""})
    if not real:
        raise ValueError("Structure sans couche finie.")
    platform_mm = cursor
    resolved: list[dict[str, Any]] = []
    for raw in queries:
        query = dict(raw or {})
        kind = str(query.get("kind") or "absolute_mm")
        label = str(query.get("id") or kind)
        if kind == "absolute_mm":
            if query.get("z_mm") in (None, ""):
                raise ValueError(f"Profondeur « {label} » sans z_mm.")
            z_mm = float(query["z_mm"])
            materiau = ""
        elif kind == "layer_base":
            layer = _real_layer(real, query.get("layer_index"), label)
            z_mm = float(layer["end_mm"]) - INTERFACE_OFFSET_MM
            materiau = str(layer["materiau"])
        elif kind == "layer_top":
            layer = _real_layer(real, query.get("layer_index"), label)
            z_mm = float(layer["start_mm"]) + INTERFACE_OFFSET_MM
            materiau = str(layer["materiau"])
        elif kind == "platform_top":
            z_mm = platform_mm + INTERFACE_OFFSET_MM
            materiau = str(meta[-1].get("materiau") or "PF")
        else:
            raise ValueError(f"Type de profondeur inconnu : {kind}.")
        if z_mm <= 0:
            raise ValueError(f"Profondeur « {label} » négative ou nulle ({z_mm} mm).")
        resolved.append({
            "id": label,
            "kind": kind,
            "z_mm": z_mm,
            "materiau": materiau,
            "offset_mm": INTERFACE_OFFSET_MM,
        })
    return resolved


def evaluate(
    case: StaticLoadCase | dict,
    layers: list[dict],
    platform: dict | None = None,
    depths: list[dict] | None = None,
    grid: dict | str | None = None,
    points: list[tuple[float, float]] | None = None,
    *,
    refine: bool = False,
    refine_span_m: float | None = None,
    refine_step_m: float | None = None,
    local_ratio: float = 0.8,
    include_fields: bool = False,
) -> dict[str, Any]:
    started = time.perf_counter()
    payload = _case_dict(case)
    mode = str(payload.get("loading_mode") or "static")
    if mode not in LOADING_MODES:
        raise ValueError("loading_mode doit être static ou quasi_static.")
    ratio = float(local_ratio)
    if not 0.0 < ratio <= 1.0:
        raise ValueError("local_ratio doit être dans l'intervalle ]0, 1].")
    wheels = _supports_to_wheels(payload.get("supports") or [])
    normalized, wheel_warnings = normalize_wheels(wheels)
    h_mm, modulus, nu, meta, iface_warnings = build_elastic_stack(layers, platform)
    depth_rows = resolve_depths(meta, h_mm, list(depths or []))
    z_mm = np.array([row["z_mm"] for row in depth_rows], dtype=np.float64)
    h_arr = np.array(h_mm, dtype=np.float64)
    e_arr = np.array(modulus, dtype=np.float64)
    nu_arr = np.array(nu, dtype=np.float64)

    if points is not None:
        x_m = np.array([float(item[0]) for item in points], dtype=np.float64)
        y_m = np.array([float(item[1]) for item in points], dtype=np.float64)
        grid_meta = {"mode": "points", "n_points": int(x_m.size), "n_x": int(x_m.size), "n_y": 1}
    else:
        selected = _resolve_grid(grid, normalized)
        x_m, y_m, grid_meta = grid_points(selected)
        grid_meta["mode"] = "grille"

    coarse_started = time.perf_counter()
    coarse = _evaluate_points(normalized, x_m, y_m, z_mm, h_arr, e_arr, nu_arr)
    coarse_s = time.perf_counter() - coarse_started
    coarse_calls = kernel_call_count(int(x_m.size), len(normalized))

    refined = False
    refine_s = 0.0
    refine_calls = 0
    n_zones = 0
    field = coarse
    x_final, y_final = x_m, y_m
    if refine and points is None:
        span = GRID_SUGGESTIONS["refine_span_m"] if refine_span_m is None else float(refine_span_m)
        step = GRID_SUGGESTIONS["refine_step_m"] if refine_step_m is None else float(refine_step_m)
        seeds = _critical_seeds(coarse, x_m, y_m, grid_meta, ratio)
        n_zones = len(seeds)
        fx, fy = _windows(seeds, span, step)
        if int(fx.size) > MAX_GRID_POINTS:
            raise ValueError(
                f"Raffinement de {int(fx.size)} points (plafond {MAX_GRID_POINTS}). "
                "Réduire l'emprise ou augmenter le pas fin."
            )
        refine_started = time.perf_counter()
        field = _evaluate_points(normalized, fx, fy, z_mm, h_arr, e_arr, nu_arr)
        refine_s = time.perf_counter() - refine_started
        refine_calls = kernel_call_count(int(fx.size), len(normalized))
        x_final, y_final = fx, fy
        refined = True
        grid_meta = {
            **grid_meta,
            "refine": True,
            "refine_span_m": span,
            "refine_step_m": step,
            "n_zones": n_zones,
            "n_points_refine": int(fx.size),
            "local_ratio": ratio,
        }

    depth_reports = [
        _depth_report(depth_rows[index], field, x_final, y_final, index)
        for index in range(len(depth_rows))
    ]
    total_s = time.perf_counter() - started
    result: dict[str, Any] = {
        "ok": True,
        "engine": ENGINE,
        "loading_mode": mode,
        "temperature_C": payload.get("temperature_C"),
        "load_duration_s": payload.get("load_duration_s"),
        "temperature_applied": False,
        "load_duration_applied": False,
        "elastic_response": "identique pour static et quasi_static en V0.1",
        "conventions": SIGN_CONVENTIONS,
        "n_supports": len(normalized),
        "supports": normalized,
        "depths": depth_reports,
        "grid": grid_meta,
        "refined": refined,
        "n_zones": n_zones,
        "stack": {
            "H_mm": [item.get("h_mm") for item in meta if not item.get("halfspace")],
            "E_mpa": [item.get("E") for item in meta],
            "nu": [item.get("nu") for item in meta],
            "materiaux": [item.get("materiau") for item in meta],
        },
        "performance": {
            "coarse_s": round(coarse_s, 6),
            "refine_s": round(refine_s, 6),
            "total_s": round(total_s, 6),
            "n_points_coarse": int(x_m.size),
            "n_points_refine": int(x_final.size) if refined else 0,
            "n_loads": len(normalized),
            "n_disques": len(normalized),
            "n_kernel_calls_coarse": coarse_calls,
            "n_kernel_calls_refine": refine_calls,
            "n_kernel_calls": coarse_calls + refine_calls,
            "n_radial_distances_coarse": _count_radial_distances(normalized, x_m, y_m),
            "n_radial_pairs_coarse": int(x_m.size) * len(normalized),
            "n_radial_distances_refine": (
                _count_radial_distances(normalized, x_final, y_final) if refined else 0
            ),
            "n_radial_pairs_refine": int(x_final.size) * len(normalized) if refined else 0,
        },
        "discretisation": _discretisation_notes(payload.get("supports") or []),
        "warnings": list(iface_warnings) + list(wheel_warnings),
    }
    if include_fields:
        result["fields"] = _serialize_fields(field, x_final, y_final, depth_rows)
    return result


def _case_dict(case: StaticLoadCase | dict) -> dict[str, Any]:
    if isinstance(case, StaticLoadCase):
        return asdict(case)
    if isinstance(case, dict):
        return dict(case)
    raise ValueError("Cas de charge illisible.")


def _supports_to_wheels(supports: list[dict]) -> list[dict[str, Any]]:
    if not supports:
        raise ValueError("Aucun appui.")
    wheels: list[dict[str, Any]] = []
    for index, raw in enumerate(supports):
        support = dict(raw or {})
        footprint = str(support.get("footprint_type") or "circle").strip().lower()
        if footprint == "rectangle":
            wheels.extend(_rectangle_wheels(support, index))
            continue
        if footprint != "circle":
            raise StamasticNotImplemented(footprint)
        try:
            x_m = float(support["x"])
            y_m = float(support["y"])
            force_n = float(support["force_N"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Appui {index + 1} : x, y et force_N sont obligatoires.") from exc
        if force_n <= 0:
            raise ValueError(f"Appui {index + 1} : force_N doit être strictement positive.")
        radius = support.get("radius_m")
        pressure = support.get("pressure_MPa")
        wheel: dict[str, Any] = {
            "id": str(support.get("id") or f"S{index + 1}"),
            "x_m": x_m,
            "y_m": y_m,
            "force_kn": force_n / 1000.0,
        }
        if radius not in (None, "") and pressure not in (None, ""):
            wheel["radius_m"] = float(radius)
            wheel["pressure_mpa"] = float(pressure)
        elif radius not in (None, ""):
            radius_m = float(radius)
            if radius_m <= 0:
                raise ValueError(f"Appui {index + 1} : rayon nul ou négatif.")
            area = float(np.pi * radius_m * radius_m)
            wheel["radius_m"] = radius_m
            wheel["pressure_mpa"] = force_n / (area * 1e6)
        elif pressure not in (None, ""):
            wheel["pressure_mpa"] = float(pressure)
        else:
            raise ValueError(f"Appui {index + 1} : radius_m ou pressure_MPa est obligatoire.")
        wheels.append(wheel)
    return wheels


def _resolve_grid(grid: dict | str | None, wheels: list[dict]) -> dict:
    if grid == "auto":
        return grid_around_wheels(wheels)
    if isinstance(grid, dict):
        return grid
    raise ValueError("Grille ou liste de points requise. grid='auto' utilise la grille autour des appuis.")


def _real_layer(real: list[dict], index: Any, label: str) -> dict:
    try:
        layer_index = int(index)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Profondeur « {label} » sans layer_index.") from exc
    if layer_index < 0 or layer_index >= len(real):
        raise ValueError(f"Couche {layer_index} absente pour « {label} ».")
    return real[layer_index]


def _critical_seeds(
    field: dict[str, np.ndarray],
    x_m: np.ndarray,
    y_m: np.ndarray,
    grid_meta: dict,
    ratio: float,
) -> list[tuple[float, float]]:
    n_x = int(grid_meta.get("n_x") or 0)
    n_y = int(grid_meta.get("n_y") or 0)
    if n_x <= 0 or n_y <= 0 or n_x * n_y != int(x_m.size):
        return [(float(x_m[0]), float(y_m[0]))]
    scores = _score_maps(field, n_y, n_x)
    seeds: list[tuple[float, float]] = []
    for score in scores:
        for iy, ix in _local_extrema(score, ratio):
            flat = iy * n_x + ix
            seeds.append((float(x_m[flat]), float(y_m[flat])))
    if not seeds:
        flat = int(np.argmax(scores[0]))
        seeds.append((float(x_m[flat]), float(y_m[flat])))
    return _dedupe_seeds(seeds)


def _score_maps(field: dict[str, np.ndarray], n_y: int, n_x: int) -> list[np.ndarray]:
    maps: list[np.ndarray] = []
    n_z = int(field["eps_x"].shape[0])
    for iz in range(n_z):
        eps_x = field["eps_x"][iz].reshape(n_y, n_x)
        eps_y = field["eps_y"][iz].reshape(n_y, n_x)
        eps_xy = field["eps_xy"][iz].reshape(n_y, n_x)
        principal_max, principal_min = principal_horizontal(eps_x, eps_y, eps_xy)
        maps.append(-principal_min)
        maps.append(principal_max)
        maps.append(field["eps_z"][iz].reshape(n_y, n_x))
        maps.append(field["sigma_z"][iz].reshape(n_y, n_x))
    return maps


def _local_extrema(score: np.ndarray, ratio: float) -> list[tuple[int, int]]:
    """Maxima positifs et minima négatifs, chacun sur sa propre grandeur.

    Un maximum local est retenu s'il vaut au moins ratio fois le maximum global,
    et seulement si ce maximum global est positif. Un minimum local négatif est
    retenu si sa valeur absolue vaut au moins ratio fois la valeur absolue du
    minimum global.
    """
    n_y, n_x = score.shape
    global_max = float(np.max(score))
    global_min = float(np.min(score))
    found: list[tuple[int, int]] = []
    max_cut = ratio * global_max if global_max > 0.0 else None
    min_abs_cut = ratio * abs(global_min) if global_min < 0.0 else None
    if max_cut is None and min_abs_cut is None:
        flat = int(np.argmax(score))
        return [(flat // n_x, flat % n_x)]
    for iy in range(n_y):
        for ix in range(n_x):
            value = float(score[iy, ix])
            neighbors = _neighbors(score, iy, ix)
            if max_cut is not None and value >= max(neighbors) and value >= max_cut:
                found.append((iy, ix))
            elif min_abs_cut is not None and value <= min(neighbors) and abs(value) >= min_abs_cut:
                found.append((iy, ix))
    if not found:
        flat = int(np.argmax(score))
        found.append((flat // n_x, flat % n_x))
    return found


def _neighbors(score: np.ndarray, iy: int, ix: int) -> list[float]:
    n_y, n_x = score.shape
    values: list[float] = []
    for dj in (-1, 0, 1):
        for di in (-1, 0, 1):
            if dj == 0 and di == 0:
                continue
            yy = iy + dj
            xx = ix + di
            if 0 <= yy < n_y and 0 <= xx < n_x:
                values.append(float(score[yy, xx]))
    return values or [float(score[iy, ix])]


def _dedupe_seeds(seeds: list[tuple[float, float]]) -> list[tuple[float, float]]:
    kept: list[tuple[float, float]] = []
    for x_m, y_m in seeds:
        if any(abs(x_m - other_x) <= 1e-9 and abs(y_m - other_y) <= 1e-9 for other_x, other_y in kept):
            continue
        kept.append((x_m, y_m))
    return kept


def _windows(seeds: list[tuple[float, float]], span: float, step: float) -> tuple[np.ndarray, np.ndarray]:
    clouds_x: list[np.ndarray] = []
    clouds_y: list[np.ndarray] = []
    for x0, y0 in seeds:
        xs = axis_values(x0 - span, x0 + span, step)
        ys = axis_values(y0 - span, y0 + span, step)
        xx, yy = np.meshgrid(xs, ys, indexing="xy")
        clouds_x.append(xx.ravel())
        clouds_y.append(yy.ravel())
    merged_x = np.concatenate(clouds_x)
    merged_y = np.concatenate(clouds_y)
    seed_x = np.array([item[0] for item in seeds], dtype=np.float64)
    seed_y = np.array([item[1] for item in seeds], dtype=np.float64)
    return _unique_points(merged_x, merged_y, seed_x, seed_y)


def _depth_report(
    depth: dict[str, Any],
    field: dict[str, np.ndarray],
    x_m: np.ndarray,
    y_m: np.ndarray,
    iz: int,
) -> dict[str, Any]:
    eps_x = field["eps_x"][iz]
    eps_y = field["eps_y"][iz]
    eps_xy = field["eps_xy"][iz]
    eps_z = field["eps_z"][iz]
    principal_max, principal_min = principal_horizontal(eps_x, eps_y, eps_xy)
    kernel = {
        "sigma_x": _ends(field["sigma_x"][iz], x_m, y_m, depth["z_mm"], "MPa", "compression_positive"),
        "sigma_y": _ends(field["sigma_y"][iz], x_m, y_m, depth["z_mm"], "MPa", "compression_positive"),
        "sigma_z": _ends(field["sigma_z"][iz], x_m, y_m, depth["z_mm"], "MPa", "compression_positive"),
        "tau_xy": _ends(field["tau_xy"][iz], x_m, y_m, depth["z_mm"], "MPa", "tensoriel"),
        "epsilon_x": _ends(eps_x, x_m, y_m, depth["z_mm"], "1", "compression_positive"),
        "epsilon_y": _ends(eps_y, x_m, y_m, depth["z_mm"], "1", "compression_positive"),
        "epsilon_z": _ends(eps_z, x_m, y_m, depth["z_mm"], "1", "compression_positive"),
        "epsilon_xy": _ends(eps_xy, x_m, y_m, depth["z_mm"], "1", "tensoriel"),
        "epsilon_principal_max": _ends(principal_max, x_m, y_m, depth["z_mm"], "1", "compression_positive"),
        "epsilon_principal_min": _ends(principal_min, x_m, y_m, depth["z_mm"], "1", "compression_positive"),
    }
    derived = {
        "epsilon_x_tension_udef": _ends(-eps_x * 1e6, x_m, y_m, depth["z_mm"], "µdef", "tension_positive"),
        "epsilon_y_tension_udef": _ends(-eps_y * 1e6, x_m, y_m, depth["z_mm"], "µdef", "tension_positive"),
        "epsilon_z_compression_udef": _ends(eps_z * 1e6, x_m, y_m, depth["z_mm"], "µdef", "compression_positive"),
        "horizontal_tension_udef": _ends(-principal_min * 1e6, x_m, y_m, depth["z_mm"], "µdef", "tension_positive"),
        "horizontal_compression_udef": _ends(principal_max * 1e6, x_m, y_m, depth["z_mm"], "µdef", "compression_positive"),
    }
    return {
        "id": depth["id"],
        "kind": depth["kind"],
        "z_mm": depth["z_mm"],
        "materiau": depth["materiau"],
        "kernel": kernel,
        "derived": derived,
    }


def _ends(values: np.ndarray, x_m: np.ndarray, y_m: np.ndarray, z_mm: float, unit: str, sign: str) -> dict[str, Any]:
    imax = int(np.argmax(values))
    imin = int(np.argmin(values))
    return {
        "unit": unit,
        "sign": sign,
        "max": _sample(values, x_m, y_m, z_mm, imax),
        "min": _sample(values, x_m, y_m, z_mm, imin),
    }


def _sample(values: np.ndarray, x_m: np.ndarray, y_m: np.ndarray, z_mm: float, index: int) -> dict[str, float]:
    return {
        "value": float(values[index]),
        "x_m": float(x_m[index]),
        "y_m": float(y_m[index]),
        "z_mm": float(z_mm),
    }


def _rectangle_wheels(support: dict, index: int) -> list[dict[str, Any]]:
    try:
        x_m = float(support["x"])
        y_m = float(support["y"])
        force_n = float(support["force_N"])
        length_m = float(support["length_m"])
        width_m = float(support["width_m"])
        nx = int(support["nx"])
        ny = int(support["ny"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            f"Rectangle {index + 1} : x, y, force_N, length_m, width_m, nx et ny sont obligatoires."
        ) from exc
    if force_n <= 0 or length_m <= 0 or width_m <= 0:
        raise ValueError(f"Rectangle {index + 1} : force, longueur et largeur doivent être positives.")
    if nx < 1 or ny < 1:
        raise ValueError(f"Rectangle {index + 1} : nx et ny doivent être au moins 1.")
    orientation = support.get("orientation_deg", support.get("orientation", 0.0))
    theta = math.radians(float(orientation or 0.0))
    area = length_m * width_m
    pressure_mpa = force_n / (area * 1e6)
    cell_length = length_m / nx
    cell_width = width_m / ny
    cell_area = cell_length * cell_width
    radius_m = math.sqrt(cell_area / math.pi)
    force_cell_n = force_n / (nx * ny)
    cosine = math.cos(theta)
    sine = math.sin(theta)
    support_id = str(support.get("id") or f"S{index + 1}")
    wheels: list[dict[str, Any]] = []
    for j in range(ny):
        for i in range(nx):
            local_x = -0.5 * length_m + (i + 0.5) * cell_length
            local_y = -0.5 * width_m + (j + 0.5) * cell_width
            wheels.append({
                "id": f"{support_id}-{i + 1}-{j + 1}",
                "x_m": x_m + local_x * cosine - local_y * sine,
                "y_m": y_m + local_x * sine + local_y * cosine,
                "force_kn": force_cell_n / 1000.0,
                "radius_m": radius_m,
                "pressure_mpa": pressure_mpa,
            })
    return wheels


def _discretisation_notes(supports: list[dict]) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    for index, raw in enumerate(supports):
        support = dict(raw or {})
        if str(support.get("footprint_type") or "circle").strip().lower() != "rectangle":
            continue
        force_n = float(support["force_N"])
        length_m = float(support["length_m"])
        width_m = float(support["width_m"])
        nx = int(support["nx"])
        ny = int(support["ny"])
        cell_area = (length_m / nx) * (width_m / ny)
        force_cell = force_n / (nx * ny)
        force_sum = force_cell * nx * ny
        notes.append({
            "id": str(support.get("id") or f"S{index + 1}"),
            "nx": nx,
            "ny": ny,
            "n_disques": nx * ny,
            "length_m": length_m,
            "width_m": width_m,
            "orientation_deg": float(support.get("orientation_deg", support.get("orientation", 0.0)) or 0.0),
            "pression_MPa": force_n / (length_m * width_m * 1e6),
            "rayon_cellule_m": math.sqrt(cell_area / math.pi),
            "force_N_demandee": force_n,
            "force_N_discretisee": force_sum,
            "ecart_relatif_force": abs(force_sum - force_n) / force_n,
            "union_disques_egale_rectangle": False,
        })
    return notes


def _count_radial_distances(wheels: list[dict], x_m: np.ndarray, y_m: np.ndarray) -> int:
    """Distances radiales exactes, sans arrondi."""
    if int(x_m.size) == 0 or not wheels:
        return 0
    distances = [
        np.hypot(x_m - float(wheel["x_m"]), y_m - float(wheel["y_m"]))
        for wheel in wheels
    ]
    return int(np.unique(np.concatenate(distances)).size)


def _serialize_fields(
    field: dict[str, np.ndarray],
    x_m: np.ndarray,
    y_m: np.ndarray,
    depths: list[dict],
) -> dict[str, Any]:
    return {
        "x_m": [float(value) for value in x_m],
        "y_m": [float(value) for value in y_m],
        "z_mm": [float(row["z_mm"]) for row in depths],
        "sigma_x": field["sigma_x"].tolist(),
        "sigma_y": field["sigma_y"].tolist(),
        "sigma_z": field["sigma_z"].tolist(),
        "tau_xy": field["tau_xy"].tolist(),
        "epsilon_x": field["eps_x"].tolist(),
        "epsilon_y": field["eps_y"].tolist(),
        "epsilon_z": field["eps_z"].tolist(),
        "epsilon_xy": field["eps_xy"].tolist(),
        "sign": "compression_positive",
    }

"""Prototype expérimental : front de gel explicite et maillage recalé.

Le solveur à maillage fixe n'est pas utilisé ici. La reprojection de l'enthalpie sensible est conservée à la tolérance
relative 1e-9 (contrôle remap_rel_max). L'erreur cumulée energy_rel
compare E(t)-E(0) au flux net aux bords, y compris l'enthalpie forcée
des nœuds de Dirichlet. Le germe de nucléation, une demi-maille, retire
sa chaleur latente sans pas de Stefan : ce terme est nucleation_j_m2.
Le plafond |ds| <= 0,5 maille est une limite de stabilité, pas un
coefficient. rho_w L est la chaleur latente volumique déjà en bibliothèque.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.linalg import solve_banded

from app.services.frost_materials import resolve_layer, volumetric_capacities
from app.services.frost_postprocess import (
    atmospheric_index,
    frost_quantity,
    interpolate_crossing,
    surface_frost_increment,
)
from app.services.frost_thermal_solver import _mesh, t0_lcpc, temperature_at, tsurf_lcpc

ENGINE_VERSION = "ralab-frost-front-fitted-1"
_SECONDS_PER_DAY = 86400.0
_REMAP_TOLERANCE = 1e-9


def propagate_front_fitted(
    layers: list[dict],
    *,
    zpf_m: float,
    qpf: float | None,
    t_end_days: float = 70.0,
    dt_days: float = 0.005,
    dz_fine_m: float = 0.005,
    sample_times: tuple[float, ...] | None = None,
    sample_depths: dict[str, float] | None = None,
    t_surface=None,
    t_initial=None,
    t_base=None,
) -> dict[str, Any]:
    if dt_days <= 0 or dz_fine_m <= 0 or zpf_m <= 0:
        raise ValueError("Pas de temps, pas d'espace ou Zpf non physique.")
    resolved = [resolve_layer(layer) for layer in layers]
    z_max = sum(layer["epaisseur_m"] for layer in resolved)
    if z_max < zpf_m + 5.0:
        raise ValueError("Le massif doit couvrir la plateforme et son support thermique.")
    base = _mesh(z_max, dz_fine_m)
    props = _props_on_nodes(base, resolved, None)
    surface = t_surface or tsurf_lcpc
    initial = t_initial or (lambda depth, zpf=zpf_m: t0_lcpc(float(depth), zpf))
    base_temperature = t_base or (lambda _t: 14.0)
    temperature = np.array([initial(float(depth)) for depth in base], dtype=float)
    z = base
    k: int | None = None
    t_days = 0.0
    is_index = 0.0
    i_platform = 0.0
    t_surf_prev = float(surface(0.0))
    t_pf_prev = float(temperature_at(z, temperature, zpf_m))
    q_prev = 0.0
    s_prev: float | None = None
    reached = None
    n_back = 0
    max_ds = 0.0
    n_clip = 0
    steps = 0
    e_ref = _energy(z, temperature, None, props)
    boundary = 0.0
    max_remap_rel = 0.0
    nucleation_j = 0.0
    samples: list[dict] = []
    targets = sorted(float(item) for item in (sample_times or ()))
    target_i = 0
    max_steps = int(math.ceil(t_end_days / dt_days)) + 2
    while t_days < t_end_days - 1e-12 and steps < max_steps:
        steps += 1
        t_next = min(t_end_days, t_days + dt_days)
        dt_step = t_next - t_days
        dt_s = dt_step * _SECONDS_PER_DAY
        t_surf = float(surface(t_next))
        t_bottom = float(base_temperature(t_next))
        if k is None:
            told = temperature.copy()
            temperature = _solve_zone(z, temperature, props, 0, len(z) - 1, dt_s, t_surf, t_bottom, frozen=False, k_front=None)
            q_top, q_base = _boundary_flux(z, temperature, props, k)
            boundary += _dirichlet_delta(z, told, temperature, props, k)
            if t_surf < 0.0:
                e_before_nuc = _energy(z, temperature, None, props)
                z, temperature, k = _nucleate(z, temperature, props, t_surf)
                props = _props_on_nodes(z, resolved, k)
                nucleation_j = _energy(z, temperature, k, props) - e_before_nuc
        else:
            told = temperature.copy()
            frozen = _solve_zone(z, temperature, props, 0, k, dt_s, t_surf, 0.0, frozen=True, k_front=k)
            temperature = _solve_zone(z, frozen, props, k, len(z) - 1, dt_s, 0.0, t_bottom, frozen=False, k_front=k)
            temperature[k] = 0.0
            q_top, q_base = _boundary_flux(z, temperature, props, k)
            boundary += _dirichlet_delta(z, told, temperature, props, k)
            jump, latent, dz_g, dz_u = _stefan_jump(z, temperature, props, k, resolved)
            ds_raw = 0.0 if latent <= 0.0 else jump / latent * dt_s
            limit = 0.5 * min(dz_g, dz_u)
            ds = float(np.clip(ds_raw, -limit, limit))
            if abs(ds_raw) > limit + 1e-12:
                n_clip += 1
            s_new = float(np.clip(z[k] + ds, dz_fine_m * 0.5, z_max - dz_fine_m))
            ds = s_new - float(z[k])
            max_ds = max(max_ds, abs(ds))
            if s_prev is not None and ds < -1e-9:
                n_back += 1
            z_new, k_new = _pin_front(base, s_new, dz_fine_m)
            props_new = _props_on_nodes(z_new, resolved, k_new)
            remapped, remap_rel = _remap(z, temperature, k, props, z_new, k_new, props_new)
            max_remap_rel = max(max_remap_rel, remap_rel)
            z, temperature, k, props = z_new, remapped, k_new, props_new
            s_prev = float(z[k])
        boundary += (q_top - q_base) * dt_s
        t_pf = float(temperature_at(z, temperature, zpf_m))
        is_next = is_index + surface_frost_increment(t_surf_prev, t_surf, dt_step)
        i_next = i_platform + surface_frost_increment(t_pf_prev, t_pf, dt_step)
        q_next = frost_quantity(i_next)
        if sample_depths is not None:
            zgel_now = None if k is None else float(z[k])
            while target_i < len(targets) and targets[target_i] <= t_next + 1e-9:
                row = {
                    "t_j": float(t_next),
                    "t_request_j": targets[target_i],
                    "zgel_m": zgel_now,
                    "q_zpf": float(q_next),
                    "t_base_c": 14.0,
                }
                for name, depth in sample_depths.items():
                    row[name] = float(temperature_at(z, temperature, float(depth)))
                samples.append(row)
                target_i += 1
        if qpf is not None and q_prev < float(qpf) <= q_next:
            crossed = interpolate_crossing(
                q_prev=q_prev, q_next=q_next, target=float(qpf),
                t_prev=t_days, t_next=t_next, is_prev=is_index, is_next=is_next,
                z_prev=s_prev, z_next=None if k is None else float(z[k]),
            )
            crossed["ia_c_j"] = atmospheric_index(float(crossed["is_c_j"]))
            reached = crossed
            break
        t_days = t_next
        is_index = is_next
        i_platform = i_next
        t_surf_prev = t_surf
        t_pf_prev = t_pf
        q_prev = q_next
        if k is not None:
            s_prev = float(z[k])
    if reached is None:
        ia = atmospheric_index(is_index)
        temps = t_days
        zgel = None if k is None else float(z[k])
        status = "qpf_non_atteint" if qpf is not None else "calculated"
    else:
        ia = float(reached["ia_c_j"])
        temps = float(reached["temps_j"])
        zgel = None if k is None else float(z[k])
        status = "calculated"
    e_final = _energy(z, temperature, k, props)
    delta_e = e_final - e_ref
    imbalance = delta_e - boundary
    scale = max(abs(delta_e), abs(boundary), 1.0)
    return {
        "status": status,
        "engine_version": ENGINE_VERSION,
        "temps_j": temps,
        "zgel_m": zgel,
        "ia_c_j": ia,
        "q_zpf": float(qpf) if reached is not None else q_prev,
        "n_back": n_back,
        "max_ds_m": max_ds,
        "n_clip": n_clip,
        "steps": steps,
        "remap_rel_max": max_remap_rel,
        "remap_tolerance": _REMAP_TOLERANCE,
        "nucleation_j_m2": nucleation_j,
        "energy_imbalance": imbalance,
        "energy_rel": imbalance / scale,
        "dt_days": dt_days,
        "dz_fine_m": dz_fine_m,
        **({"samples": samples} if sample_times is not None else {}),
        "source_type": "calculated",
        "calculated_by": "RaLab",
    }


def _layer_tables(layers: list[dict]):
    edges = [0.0]
    caps = []
    for layer in layers:
        edges.append(edges[-1] + layer["epaisseur_m"])
        caps.append(volumetric_capacities(layer))
    return edges, caps


def _layer_index(depth: float, edges: list[float]) -> int:
    for i in range(len(edges) - 1):
        if depth <= edges[i + 1] + 1e-12:
            return i
    return len(edges) - 2


def _props_on_nodes(z: np.ndarray, layers: list[dict], k: int | None) -> dict[str, np.ndarray]:
    """Propriétés moyennées sur le volume de contrôle, pour qu'une maille
    à cheval sur une interface porte l'énergie latente réelle de ce volume."""
    edges, caps = _layer_tables(layers)
    left, right = _cv_bounds(z, k)
    n = len(z)
    out = {key: np.empty(n) for key in ("c_g", "c_ng", "lam_g", "lam_ng", "latent")}
    for i in range(n):
        a = float(left[i])
        b = float(right[i])
        width = b - a
        if width <= 1e-12:
            idx = _layer_index(float(z[i]), edges)
        else:
            acc = {key: 0.0 for key in out}
            covered = 0.0
            for j, layer in enumerate(layers):
                lo = max(a, edges[j])
                hi = min(b, edges[j + 1])
                if hi <= lo:
                    continue
                w = hi - lo
                covered += w
                cap = caps[j]
                acc["c_g"] += cap["c_g"] * w
                acc["c_ng"] += cap["c_ng"] * w
                acc["lam_g"] += layer["lambda_g"] * w
                acc["lam_ng"] += layer["lambda_ng"] * w
                acc["latent"] += cap["latent"] * w
            if covered <= 1e-12:
                idx = _layer_index(float(z[i]), edges)
            else:
                for key in out:
                    out[key][i] = acc[key] / covered
                continue
        cap = caps[idx]
        out["c_g"][i] = cap["c_g"]
        out["c_ng"][i] = cap["c_ng"]
        out["lam_g"][i] = layers[idx]["lambda_g"]
        out["lam_ng"][i] = layers[idx]["lambda_ng"]
        out["latent"][i] = cap["latent"]
    return out


def _pin_front(base: np.ndarray, s: float, dz: float) -> tuple[np.ndarray, int]:
    keep = np.abs(base - s) > 0.3 * dz
    keep[0] = True
    keep[-1] = True
    z = np.sort(np.append(base[keep], s))
    k = int(np.argmin(np.abs(z - s)))
    z = z.copy()
    z[k] = s
    return z, k


def _solve_zone(z, temperature, props, a, b, dt_s, t_left, t_right, *, frozen: bool, k_front):
    updated = temperature.copy()
    updated[a] = t_left
    updated[b] = t_right
    n_unknown = b - a - 1
    if n_unknown <= 0:
        return updated
    lam = props["lam_g" if frozen else "lam_ng"]
    capacity = props["c_g" if frozen else "c_ng"]
    z_sl = z[a:b + 1]
    lam_sl = lam[a:b + 1]
    t_sl = temperature[a:b + 1]
    harm = 2.0 / (1.0 / lam_sl[:-1] + 1.0 / lam_sl[1:])
    g = harm / np.diff(z_sl)
    left, right = _cv_bounds(z, k_front)
    dz_cell = (right - left)[a + 1:b]
    gw = g[:-1] / dz_cell
    ge = g[1:] / dz_cell
    c_dt = capacity[a + 1:b] / dt_s
    diag = c_dt + gw + ge
    rhs = c_dt * t_sl[1:-1]
    lower = -gw.copy()
    upper = -ge.copy()
    rhs[0] += gw[0] * t_left
    lower[0] = 0.0
    rhs[-1] += ge[-1] * t_right
    upper[-1] = 0.0
    ab = np.zeros((3, n_unknown))
    ab[0, 1:] = upper[:-1]
    ab[1, :] = diag
    ab[2, :-1] = lower[1:]
    updated[a + 1:b] = solve_banded((1, 1), ab, rhs)
    updated[a] = t_left
    updated[b] = t_right
    return updated


def _stefan_jump(z, temperature, props, k: int, layers: list[dict]):
    dz_g = max(float(z[k] - z[k - 1]), 1e-9)
    dz_u = max(float(z[k + 1] - z[k]), 1e-9)
    grad_g = (float(temperature[k]) - float(temperature[k - 1])) / dz_g
    grad_u = (float(temperature[k + 1]) - float(temperature[k])) / dz_u
    jump = float(props["lam_g"][k - 1]) * grad_g - float(props["lam_ng"][k + 1]) * grad_u
    edges, caps = _layer_tables(layers)
    depth = float(z[k]) + (1e-8 if jump >= 0.0 else -1e-8)
    latent = caps[_layer_index(depth, edges)]["latent"]
    return jump, float(latent), dz_g, dz_u


def _nucleate(z, temperature, props, t_surf: float):
    below = np.where(temperature[1:] > 0.0)[0]
    j = int(below[0] + 1) if len(below) else len(z) - 1
    t_a = float(temperature[j - 1])
    t_b = float(temperature[j])
    if t_b == t_a:
        s = float(z[j])
    else:
        frac = (0.0 - t_a) / (t_b - t_a)
        frac = min(1.0, max(0.0, frac))
        s = float(z[j - 1] + frac * (z[j] - z[j - 1]))
    s = max(s, float(z[1]) * 0.5)
    z_new, k = _pin_front(z, s, max(float(z[1] - z[0]), 1e-6))
    remapped = np.interp(z_new, z, temperature)
    remapped[0] = t_surf
    remapped[k] = 0.0
    remapped[1:k] = np.minimum(remapped[1:k], 0.0)
    remapped[k + 1:] = np.maximum(remapped[k + 1:], 0.0)
    return z_new, remapped, k


def _cv_bounds(z: np.ndarray, k: int | None) -> tuple[np.ndarray, np.ndarray]:
    n = len(z)
    left = np.empty(n)
    right = np.empty(n)
    left[0] = z[0]
    right[0] = 0.5 * (z[0] + z[1]) if n > 1 else z[0]
    for i in range(1, n - 1):
        left[i] = 0.5 * (z[i - 1] + z[i])
        right[i] = 0.5 * (z[i] + z[i + 1])
    if n > 1:
        left[-1] = 0.5 * (z[-2] + z[-1])
        right[-1] = z[-1]
    if k is not None and 0 < k < n - 1:
        right[k - 1] = z[k]
        left[k] = z[k]
        right[k] = z[k]
        left[k + 1] = z[k]
    return left, right


def _enthalpy(temperature, props, k: int | None) -> np.ndarray:
    h = props["latent"] + props["c_ng"] * temperature
    if k is None:
        return h
    frozen = np.arange(len(temperature)) < k
    h = h.copy()
    h[frozen] = props["c_g"][frozen] * temperature[frozen]
    h[k] = 0.0
    return h


def _energy(z, temperature, k, props) -> float:
    left, right = _cv_bounds(z, k)
    return float(np.dot(_enthalpy(temperature, props, k), right - left))


def _sensible(temperature, props, k: int | None) -> np.ndarray:
    capacity = props["c_ng"]
    if k is not None:
        capacity = capacity.copy()
        capacity[:k] = props["c_g"][:k]
    return capacity * temperature


def _remap(z_old, t_old, k_old, props_old, z_new, k_new, props_new):
    h_old = _sensible(t_old, props_old, k_old)
    left_old, right_old = _cv_bounds(z_old, k_old)
    left_new, right_new = _cv_bounds(z_new, k_new)
    h_new = np.zeros(len(z_new))
    pointer = 0
    n_old = len(h_old)
    for i in range(len(z_new)):
        a = float(left_new[i])
        b = float(right_new[i])
        width = b - a
        if width <= 1e-12:
            continue
        while pointer > 0 and float(right_old[pointer - 1]) > a:
            pointer -= 1
        while pointer < n_old and float(right_old[pointer]) <= a + 1e-15:
            pointer += 1
        acc = 0.0
        p = pointer
        while p < n_old and float(left_old[p]) < b - 1e-15:
            lo = max(a, float(left_old[p]))
            hi = min(b, float(right_old[p]))
            if hi > lo:
                acc += float(h_old[p]) * (hi - lo)
            p += 1
        h_new[i] = acc / width
    widths = np.maximum(right_new - left_new, 0.0)
    e_old = float(np.dot(h_old, np.maximum(right_old - left_old, 0.0)))
    e_new = float(np.dot(h_new, widths))
    remap_rel = abs(e_new - e_old) / max(abs(e_old), 1.0)
    c_g = props_new["c_g"]
    c_ng = props_new["c_ng"]
    temperature = np.zeros(len(z_new))
    for i in range(len(z_new)):
        if i < k_new:
            temperature[i] = min(0.0, h_new[i] / max(c_g[i], 1e-12))
        elif i > k_new:
            temperature[i] = max(0.0, h_new[i] / max(c_ng[i], 1e-12))
    return temperature, remap_rel


def _dirichlet_delta(z, told, tnew, props, k: int | None) -> float:
    """Enthalpie forcée aux nœuds de Dirichlet, hors du flux de face."""
    left, right = _cv_bounds(z, k)
    widths = right - left
    capacity = props["c_ng"] if k is None else props["c_g"]
    surface = float(capacity[0] * (tnew[0] - told[0]) * widths[0])
    base = float(props["c_ng"][-1] * (tnew[-1] - told[-1]) * widths[-1])
    return surface + base


def _boundary_flux(z, temperature, props, k: int | None) -> tuple[float, float]:
    lam = props["lam_g"] if k is not None else props["lam_ng"]
    harm_top = 2.0 / (1.0 / lam[0] + 1.0 / lam[1])
    grad_top = (float(temperature[1]) - float(temperature[0])) / float(z[1] - z[0])
    q_top = -harm_top * grad_top
    lam_b = props["lam_ng"]
    harm_base = 2.0 / (1.0 / lam_b[-2] + 1.0 / lam_b[-1])
    grad_base = (float(temperature[-1]) - float(temperature[-2])) / float(z[-1] - z[-2])
    q_base = -harm_base * grad_base
    return q_top, q_base

"""Solveur gel 1D à front mobile.

Chaleur dans chaque phase, conductivité gelée ou non gelée.
Le changement de phase est isotherme à 0 °C : la chaleur latente est
consommée à température nulle, sans bande de lissage.

Les paramètres physiques ne sont pas ajustés pour compenser le maillage.
"""

from __future__ import annotations

from typing import Any, Callable

import numpy as np
from scipy.linalg import solve_banded

from app.services.frost_initial import active_initial_temperature
from app.services.frost_materials import resolve_layer, volumetric_capacities, volumetric_capacities_h1
from app.services.frost_surface import surface_temperature
from app.services.frost_postprocess import (
    atmospheric_index,
    frost_quantity,
    interpolate_crossing,
    surface_frost_increment,
)

ENGINE_VERSION = "ralab-frost-stefan-1"
_SECONDS_PER_DAY = 86400.0


def tsurf_lcpc(t_days: float) -> float:
    return surface_temperature(t_days)


def t0_lcpc(z_m: float, zpf_m: float) -> float:
    return active_initial_temperature(z_m, zpf_m)


def _mesh_interfaces_on_faces(layers: list[dict], dz_fine: float) -> np.ndarray:
    """Volumes centrés. Chaque interface matériau est une face, aucun nœud n'y est posé."""
    edges = [0.0]
    for layer in layers:
        edges.append(edges[-1] + float(layer["epaisseur_m"]))
    z_max = edges[-1]
    fine_end = min(z_max, 4.0)
    faces = [0.0]
    pos = 0.0
    while pos < z_max - 1e-12:
        step = dz_fine if pos < fine_end - 1e-12 else max(dz_fine * 20.0, 0.10)
        nxt = min(z_max, pos + step)
        for edge in edges[1:]:
            if pos + 1e-9 < edge < nxt - 1e-12:
                nxt = edge
                break
        if nxt <= pos + 1e-15:
            break
        faces.append(nxt)
        pos = nxt
    faces_a = np.asarray(faces, dtype=float)
    centers = 0.5 * (faces_a[:-1] + faces_a[1:])
    return np.concatenate(([0.0], centers, [z_max]))


def _split_stored(enthalpy, latent, dz_cell) -> tuple[float, float]:
    interior = enthalpy[1:-1]
    latent_i = latent[1:-1]
    frozen = interior <= 0.0
    thawed = interior >= latent_i
    partial = ~frozen & ~thawed
    sensible = np.zeros_like(interior)
    stored_latent = np.zeros_like(interior)
    sensible[frozen] = interior[frozen]
    sensible[thawed] = interior[thawed] - latent_i[thawed]
    stored_latent[thawed] = latent_i[thawed]
    stored_latent[partial] = interior[partial]
    return float(np.dot(sensible, dz_cell)), float(np.dot(stored_latent, dz_cell))


def _energy_point(label: str, t_j: float, e_net: float, enthalpy, latent, dz_cell, ref) -> dict[str, Any]:
    sensible, stored_latent = _split_stored(enthalpy, latent, dz_cell)
    delta_h = float(np.dot(enthalpy[1:-1], dz_cell)) - ref["h"]
    delta_s = sensible - ref["s"]
    delta_l = stored_latent - ref["l"]
    rel = None if abs(delta_h) < 1.0 else (e_net - delta_h) / delta_h
    return {
        "label": label,
        "t_j": float(t_j),
        "e_net": float(e_net),
        "delta_h": delta_h,
        "delta_sensible": delta_s,
        "delta_latent": delta_l,
        "rel": rel,
        "alerte": rel is not None and abs(rel) > 0.001,
    }


def _mesh(z_max: float, dz_fine: float, fine_depth_m: float = 4.0) -> np.ndarray:
    z_fine_end = min(z_max, float(fine_depth_m))
    fine = np.arange(0.0, z_fine_end + dz_fine * 0.5, dz_fine)
    if fine[-1] < z_max - 1e-9:
        coarse_dz = max(dz_fine * 20.0, 0.10)
        coarse = np.arange(fine[-1] + coarse_dz, z_max + coarse_dz * 0.5, coarse_dz)
        z = np.concatenate([fine, coarse])
    else:
        z = fine
    if z[-1] < z_max - 1e-6:
        z = np.append(z, z_max)
    return z


def _column_arrays(z: np.ndarray, layers: list[dict], capacities=volumetric_capacities):
    edges = [0.0]
    for layer in layers:
        edges.append(edges[-1] + layer["epaisseur_m"])
    n = len(z)
    lam_g = np.empty(n)
    lam_ng = np.empty(n)
    c_g = np.empty(n)
    c_ng = np.empty(n)
    latent = np.empty(n)
    for i, depth in enumerate(z):
        idx = len(layers) - 1
        for k in range(len(layers)):
            if depth <= edges[k + 1] + 1e-12:
                idx = k
                break
        cap = capacities(layers[idx])
        lam_g[i] = layers[idx]["lambda_g"]
        lam_ng[i] = layers[idx]["lambda_ng"]
        c_g[i] = cap["c_g"]
        c_ng[i] = cap["c_ng"]
        latent[i] = cap["latent"]
    return lam_g, lam_ng, c_g, c_ng, latent


def temperature_from_enthalpy(h, latent, c_g, c_ng) -> np.ndarray:
    t = np.empty_like(h)
    frozen = h <= 0.0
    unfrozen = h >= latent
    front = ~frozen & ~unfrozen
    t[frozen] = h[frozen] / np.maximum(c_g[frozen], 1e-12)
    t[unfrozen] = (h[unfrozen] - latent[unfrozen]) / np.maximum(c_ng[unfrozen], 1e-12)
    t[front] = 0.0
    return t


def _conductivity(h, latent, lam_g, lam_ng) -> np.ndarray:
    lam = np.where(h <= 0.0, lam_g, lam_ng)
    front = (latent > 0.0) & (h > 0.0) & (h < latent)
    if np.any(front):
        frac = np.clip(1.0 - h[front] / latent[front], 0.0, 1.0)
        lg = lam_g[front]
        lu = lam_ng[front]
        lam = lam.copy()
        lam[front] = 1.0 / (frac / lg + (1.0 - frac) / lu)
    return lam


def _solve_temperature(t_old, capacity, g_face, z, dt_s, front, t_surface, t_base):
    unknown = len(t_old) - 2
    dz_cell = 0.5 * (z[2:] - z[:-2])
    gw = g_face[:-1] / dz_cell
    ge = g_face[1:] / dz_cell
    c_dt = capacity[1:-1] / dt_s
    diag = c_dt + gw + ge
    rhs = c_dt * t_old[1:-1]
    lower = -gw.copy()
    upper = -ge.copy()
    rhs[0] += gw[0] * t_surface
    lower[0] = 0.0
    rhs[-1] += ge[-1] * t_base
    upper[-1] = 0.0
    left_is_front = np.zeros(unknown, dtype=bool)
    left_is_front[1:] = front[1:-2]
    right_is_front = np.zeros(unknown, dtype=bool)
    right_is_front[:-1] = front[2:-1]
    lower[left_is_front] = 0.0
    upper[right_is_front] = 0.0
    front_u = front[1:-1]
    diag[front_u] = 1.0
    rhs[front_u] = 0.0
    lower[front_u] = 0.0
    upper[front_u] = 0.0
    ab = np.zeros((3, unknown))
    ab[0, 1:] = upper[:-1]
    ab[1, :] = diag
    ab[2, :-1] = lower[1:]
    solved = solve_banded((1, 1), ab, rhs)
    t_new = np.empty_like(t_old)
    t_new[0] = t_surface
    t_new[-1] = t_base
    t_new[1:-1] = solved
    t_new[front] = 0.0
    return t_new


def _divergence(t, g_face, z) -> np.ndarray:
    q = g_face * (t[:-1] - t[1:])
    div = np.zeros_like(t)
    dz_cell = 0.5 * (z[2:] - z[:-2])
    div[1:-1] = (q[:-1] - q[1:]) / dz_cell
    return div


def front_depth(z: np.ndarray, temperature: np.ndarray) -> float | None:
    frozen = np.where(temperature <= 0.0)[0]
    if len(frozen) == 0:
        return None
    i = int(frozen[-1])
    if i >= len(z) - 1 or temperature[i + 1] <= 0.0:
        return float(z[i])
    t0 = float(temperature[i])
    t1 = float(temperature[i + 1])
    if t1 == t0:
        return float(z[i])
    frac = (0.0 - t0) / (t1 - t0)
    return float(z[i] + frac * (z[i + 1] - z[i]))


def _curve_point(t_j, t_surf, t_pf, is_index, i_platform, q_platform, zgel) -> dict:
    return {
        "t_j": float(t_j),
        "t_surface": float(t_surf),
        "t_platform": float(t_pf),
        "is": float(is_index),
        "i_platform": float(i_platform),
        "q_pf": float(q_platform),
        "q_platform": float(q_platform),
        "zgel_m": None if zgel is None else float(zgel),
    }


def _profile_sample(z: np.ndarray, temperature: np.ndarray, *, limit_m: float = 10.0) -> list[dict]:
    """Profil T(z) sous-échantillonné pour la feuille. Le calcul reste sur la maille fine."""
    points: list[dict] = []
    last = -1.0
    for depth, temp in zip(z, temperature):
        depth_m = float(depth)
        if depth_m > limit_m:
            break
        step = 0.05 if depth_m <= 4.0 else 0.25
        if points and depth_m - last < step - 1e-9:
            continue
        points.append({"z_m": round(depth_m, 4), "t_c": round(float(temp), 3)})
        last = depth_m
    return points


def temperature_at(z: np.ndarray, temperature: np.ndarray, depth: float) -> float:
    if depth <= z[0]:
        return float(temperature[0])
    if depth >= z[-1]:
        return float(temperature[-1])
    i = int(np.searchsorted(z, depth) - 1)
    i = max(0, min(i, len(z) - 2))
    span = float(z[i + 1] - z[i])
    frac = 0.0 if span == 0 else (depth - float(z[i])) / span
    return float(temperature[i] + frac * (temperature[i + 1] - temperature[i]))


def propagate_frost(
    layers: list[dict],
    *,
    zpf_m: float,
    qpf: float | None,
    t_end_days: float = 60.0,
    dt_days: float = 0.005,
    dz_fine_m: float = 0.005,
    t_surface: Callable[[float], float] | None = None,
    t_initial: Callable[[float], float] | None = None,
    t_base: Callable[[float], float] | None = None,
    coefficient_a: float = 0.7,
    coefficient_b: float = 10.0,
    store_curves: bool = False,
    trace_front: bool = False,
    trace_window: tuple[float, float] | None = None,
    placement: str = "node",
    audit: bool = False,
    record_platform: bool = False,
    sample_times: tuple[float, ...] | None = None,
    sample_depths: dict[str, float] | None = None,
    capacity_model: str = "historical",
    fine_depth_m: float = 4.0,
) -> dict[str, Any]:
    if dt_days <= 0 or dz_fine_m <= 0 or zpf_m <= 0:
        raise ValueError("Pas de temps, pas d'espace ou Zpf non physique.")
    if placement not in {"node", "face"}:
        raise ValueError("Placement de maillage inconnu.")
    if capacity_model == "historical":
        capacities = volumetric_capacities
    elif capacity_model == "h1":
        capacities = volumetric_capacities_h1
    else:
        raise ValueError(f"Modèle de capacité thermique inconnu : {capacity_model}")
    resolved = [resolve_layer(layer) for layer in layers]
    z_max = sum(layer["epaisseur_m"] for layer in resolved)
    if z_max < zpf_m + 5.0:
        raise ValueError("Le massif doit couvrir la plateforme et son support thermique.")
    z = _mesh(z_max, dz_fine_m, fine_depth_m) if placement == "node" else _mesh_interfaces_on_faces(resolved, dz_fine_m)
    lam_g, lam_ng, c_g, c_ng, latent = _column_arrays(z, resolved, capacities)
    surf = t_surface or tsurf_lcpc
    base = t_base or (lambda _t: 14.0)
    initial = t_initial or (lambda depth: t0_lcpc(depth, zpf_m))
    temperature = np.array([initial(float(depth)) for depth in z], dtype=float)
    enthalpy = np.where(temperature >= 0.0, latent + c_ng * temperature, c_g * temperature)
    t_days = 0.0
    is_index = 0.0
    i_platform = 0.0
    t_surf_prev = float(surf(0.0))
    t_pf_prev = temperature_at(z, temperature, zpf_m)
    zgel_prev = front_depth(z, temperature)
    q_prev = 0.0
    platform_series: list[tuple[float, float, float, float, float]] = []
    if record_platform:
        platform_series.append((0.0, float(t_pf_prev), 0.0, 0.0, 0.0))
    curves: list[dict] = []
    profil_t_star: list[dict] = []
    front_trace: list[dict] = []
    reached = None
    n_maille_changes = 0
    n_maille_back = 0
    n_z_back = 0
    maille_prev: int | None = None
    e_net = 0.0
    dz_cell = 0.5 * (z[2:] - z[:-2])
    energy_ref = None
    energy_points: list[dict] = []
    seen_day = False
    seen_pf = False
    if audit:
        energy_ref = {
            "h": float(np.dot(enthalpy[1:-1], dz_cell)),
            "s": _split_stored(enthalpy, latent, dz_cell)[0],
            "l": _split_stored(enthalpy, latent, dz_cell)[1],
        }
    steps = 0
    samples: list[dict] = []
    targets = sorted(float(item) for item in (sample_times or ()))
    target_i = 0
    max_steps = int(math_ceil(t_end_days / dt_days)) + 2
    while t_days < t_end_days - 1e-12 and steps < max_steps:
        steps += 1
        t_next = min(t_end_days, t_days + dt_days)
        dt_step = t_next - t_days
        dt_step_s = dt_step * _SECONDS_PER_DAY
        t_surf = float(surf(t_next))
        t_bottom = float(base(t_next))
        h_n = enthalpy
        t_state = temperature_from_enthalpy(h_n, latent, c_g, c_ng)
        front = (latent > 0.0) & (h_n > 1.0) & (h_n < latent - 1.0)
        h_trial = h_n
        for _picard in range(4):
            lam = _conductivity(h_n, latent, lam_g, lam_ng)
            g_face = _face_conductance(lam, z)
            capacity = np.where(h_n >= latent, c_ng, c_g)
            t_new = _solve_temperature(
                t_state, capacity, g_face, z, dt_step_s, front, t_surf, t_bottom,
            )
            div = _divergence(t_new, g_face, z)
            h_trial = h_n.copy()
            h_trial[1:-1] = h_n[1:-1] + dt_step_s * div[1:-1]
            crossed = (latent > 0.0) & (
                ((h_n >= latent) & (h_trial < latent))
                | ((h_n <= 0.0) & (h_trial > 0.0))
            )
            front_next = ((latent > 0.0) & (h_trial > 0.0) & (h_trial < latent)) | crossed
            front_next[0] = False
            front_next[-1] = False
            if np.array_equal(front_next, front):
                break
            front = front_next
        if audit:
            q_face = g_face * (t_new[:-1] - t_new[1:])
            e_net += float(q_face[0] - q_face[-1]) * dt_step_s
        enthalpy = h_trial
        enthalpy[0] = latent[0] + c_ng[0] * t_surf if t_surf >= 0.0 else c_g[0] * t_surf
        enthalpy[-1] = latent[-1] + c_ng[-1] * t_bottom if t_bottom >= 0.0 else c_g[-1] * t_bottom
        temperature = temperature_from_enthalpy(enthalpy, latent, c_g, c_ng)
        temperature[0] = t_surf
        temperature[-1] = t_bottom
        t_pf = temperature_at(z, temperature, zpf_m)
        is_next = is_index + surface_frost_increment(t_surf_prev, t_surf, dt_step)
        i_next = i_platform + surface_frost_increment(t_pf_prev, t_pf, dt_step)
        q_next = frost_quantity(i_next)
        if record_platform:
            platform_series.append((float(t_next), float(t_pf), float(i_next), float(q_next), float(is_next)))
        zgel = front_depth(z, temperature)
        if sample_depths is not None:
            while target_i < len(targets) and targets[target_i] <= t_next + 1e-9:
                row = {
                    "t_j": float(t_next),
                    "t_request_j": targets[target_i],
                    "zgel_m": None if zgel is None else float(zgel),
                    "q_zpf": float(q_next),
                    "t_base_c": float(t_bottom),
                }
                for name, depth in sample_depths.items():
                    row[name] = float(temperature_at(z, temperature, float(depth)))
                samples.append(row)
                target_i += 1
        if audit and zgel is not None:
            frozen_now = np.where(temperature <= 0.0)[0]
            if len(frozen_now):
                maille = int(frozen_now[-1])
                if maille_prev is not None and maille != maille_prev:
                    n_maille_changes += 1
                    if maille < maille_prev:
                        n_maille_back += 1
                maille_prev = maille
            if zgel_prev is not None and zgel < float(zgel_prev) - 1e-9:
                n_z_back += 1
        store_sample = trace_front or (
            trace_window is not None and trace_window[0] - 1e-12 <= t_next <= trace_window[1] + 1e-12
        )
        if store_sample:
            sample = _front_sample(
                z, temperature, lam_g, lam_ng, resolved,
                t_days=t_next, z_front=zgel, z_prev=zgel_prev, dt_days=dt_step,
            )
            if sample is not None:
                front_trace.append(sample)
        if audit and energy_ref is not None:
            if not seen_day and t_next >= 1.0 - 1e-12:
                energy_points.append(_energy_point("1j", t_next, e_net, enthalpy, latent, dz_cell, energy_ref))
                seen_day = True
            if not seen_pf and zgel is not None and zgel >= float(zpf_m):
                energy_points.append(_energy_point("passage_pf", t_next, e_net, enthalpy, latent, dz_cell, energy_ref))
                seen_pf = True
        if qpf is not None and q_prev < float(qpf) <= q_next:
            crossed_at = interpolate_crossing(
                q_prev=q_prev,
                q_next=q_next,
                target=float(qpf),
                t_prev=t_days,
                t_next=t_next,
                is_prev=is_index,
                is_next=is_next,
                z_prev=zgel_prev,
                z_next=zgel,
            )
            reached = crossed_at
            reached["ia_c_j"] = atmospheric_index(
                float(crossed_at["is_c_j"]),
                coefficient_a=coefficient_a,
                coefficient_b=coefficient_b,
            )
            if audit and energy_ref is not None:
                energy_points.append(_energy_point("t_star", t_next, e_net, enthalpy, latent, dz_cell, energy_ref))
            if store_curves:
                curves.append(_curve_point(t_next, t_surf, t_pf, is_next, i_next, q_next, zgel))
                profil_t_star = _profile_sample(z, temperature)
            break
        if store_curves and (not curves or t_next - curves[-1]["t_j"] >= 0.25):
            curves.append(_curve_point(t_next, t_surf, t_pf, is_next, i_next, q_next, zgel))
        t_days = t_next
        is_index = is_next
        i_platform = i_next
        t_surf_prev = t_surf
        t_pf_prev = t_pf
        zgel_prev = zgel
        q_prev = q_next

    if store_curves and not profil_t_star:
        profil_t_star = _profile_sample(z, temperature)

    if reached is None:
        status = "qpf_non_atteint" if qpf is not None else "calculated"
        ia = atmospheric_index(is_index, coefficient_a=coefficient_a, coefficient_b=coefficient_b)
        temps = t_days
        zgel_out = zgel_prev
        is_out = is_index
        q_out = q_prev
    else:
        status = "calculated"
        ia = float(reached["ia_c_j"])
        temps = float(reached["temps_j"])
        zgel_out = reached["zgel_m"]
        is_out = float(reached["is_c_j"])
        q_out = float(qpf)
    return {
        "status": status,
        "engine_version": ENGINE_VERSION,
        "solver_id": "propagate_frost",
        "implementation_version": ENGINE_VERSION,
        "scenario": "historique_palier_1c",
        "phase_change_model": "enthalpie",
        "fine_depth_m": float(fine_depth_m),
        "qualification_status": "etude",
        "temps_j": temps,
        "zgel_m": zgel_out,
        "is_c_j": is_out,
        "ia_c_j": ia,
        "q_zpf": q_out,
        "qpf": qpf,
        "dt_days": dt_days,
        "dz_fine_m": dz_fine_m,
        "z_max_m": float(z[-1]),
        "n_nodes": int(len(z)),
        "steps": steps,
        "curves": curves,
        "profil_t_star": profil_t_star if store_curves else [],
        "source_type": "calculated",
        "calculated_by": "RaLab",
        **({"front_trace": front_trace} if (trace_front or trace_window is not None) else {}),
        **({"audit": {
            "n_maille_changes": n_maille_changes,
            "n_maille_back": n_maille_back,
            "n_z_back": n_z_back,
            "energy": energy_points,
            "placement": placement,
        }} if audit else {}),
        **({"platform_series": platform_series} if record_platform else {}),
        **({"samples": samples} if sample_times is not None else {}),
    }


def _layer_at(layers: list[dict], depth: float) -> tuple[int, str, float]:
    edge = 0.0
    for index, layer in enumerate(layers):
        edge += float(layer["epaisseur_m"])
        if depth <= edge + 1e-9:
            return index, str(layer.get("materiau") or ""), edge
    last = layers[-1]
    return len(layers) - 1, str(last.get("materiau") or ""), edge


def _front_sample(
    z,
    temperature,
    lam_g,
    lam_ng,
    layers: list[dict],
    *,
    t_days: float,
    z_front: float | None,
    z_prev: float | None,
    dt_days: float,
) -> dict[str, Any] | None:
    """Lecture du front. N'entre pas dans le calcul."""
    if z_front is None:
        return None
    frozen = np.where(temperature <= 0.0)[0]
    if len(frozen) == 0:
        return None
    i = min(int(frozen[-1]), len(z) - 2)
    z_gel = float(z[i])
    z_ng = float(z[i + 1])
    t_gel = float(temperature[i])
    t_ng = float(temperature[i + 1])
    zf = float(z_front)
    span = max(z_ng - z_gel, 1e-12)
    if zf - z_gel < 0.05 * span and i > 0:
        z_gel_g = float(z[i - 1])
        t_gel_g = float(temperature[i - 1])
        lam_frozen = float(lam_g[i - 1])
    else:
        z_gel_g = z_gel
        t_gel_g = t_gel
        lam_frozen = float(lam_g[i])
    if z_ng - zf < 0.05 * span and i + 2 < len(z):
        z_ng_u = float(z[i + 2])
        t_ng_u = float(temperature[i + 2])
        lam_unfrozen = float(lam_ng[i + 2])
    else:
        z_ng_u = z_ng
        t_ng_u = t_ng
        lam_unfrozen = float(lam_ng[i + 1])
    dg = max(zf - z_gel_g, 1e-9)
    du = max(z_ng_u - zf, 1e-9)
    index, name, edge = _layer_at(layers, zf)
    speed = None if z_prev is None else (zf - float(z_prev)) / float(dt_days)
    return {
        "t_j": float(t_days),
        "zgel_m": zf,
        "t_gele_c": t_gel,
        "t_non_gele_c": t_ng,
        "materiau": name,
        "couche": index,
        "interface_m": edge,
        "flux_gele_w_m2": lam_frozen * (0.0 - t_gel_g) / dg,
        "flux_non_gele_w_m2": lam_unfrozen * (t_ng_u - 0.0) / du,
        "dsdt_m_j": speed,
        "maille": int(frozen[-1]),
        "flux_amont": None if zf - float(z[i]) <= 1e-9 else float(lam_g[i]) * (0.0 - t_gel) / (zf - float(z[i])),
        "flux_aval": None if float(z[i + 1]) - zf <= 1e-9 else float(lam_ng[i + 1]) * (t_ng - 0.0) / (float(z[i + 1]) - zf),
    }


def _face_conductance(lam: np.ndarray, z: np.ndarray) -> np.ndarray:
    harm = 2.0 / (1.0 / lam[:-1] + 1.0 / lam[1:])
    return harm / np.diff(z)


def math_ceil(value: float) -> int:
    return int(value) if value == int(value) else int(value) + 1

"""Volume de contrôle à l'interface entre matériaux. Module expérimental.

Le solveur historique affecte à un nœud posé sur une interface les propriétés
du matériau situé au-dessus, pour toute l'épaisseur du volume. Lorsqu'une
interface tombe à l'intérieur du volume, ce module assemble la capacité et
la chaleur latente par l'intégrale des épaisseurs réelles, et la conductance
par la résistance en série des longueurs réelles. Aucune moyenne de teneur
en eau ou de masse volumique n'est introduite.

La température utilisée pour QPF peut être reconstruite à la cote demandée
à partir de la position de la fronte dans le volume : 0 °C sur la fronte,
interpolation linéaire jusqu'au nœud voisin, la même hypothèse que le maillage.
propagate_frost ne l'appelle pas. propagate_frost_2019 ne l'appelle
que si interface_volume_model vaut « mixed_material », ou si un décalage
de maille est demandé explicitement.
"""

from __future__ import annotations

from typing import Any, Callable

import numpy as np

from app.services.frost_materials import resolve_layer, volumetric_capacities, volumetric_capacities_h1
from app.services.frost_postprocess import frost_quantity, surface_frost_increment
from app.services.frost_thermal_solver import (
    _column_arrays,
    _conductivity,
    _divergence,
    _face_conductance,
    _mesh,
    _SECONDS_PER_DAY,
    _solve_temperature,
    front_depth,
    math_ceil,
    temperature_at,
    temperature_from_enthalpy,
    t0_lcpc,
    tsurf_lcpc,
)
from app.services.frost_front_diagnostic import front_from_enthalpy

_EDGE_TOL_M = 1e-9


def mesh_nodes(z_max: float, dz_fine: float, offset_m: float = 0.0) -> np.ndarray:
    """Maillage historique si le décalage est nul, sinon premier nœud intérieur décalé."""
    if offset_m <= 0.0:
        return _mesh(z_max, dz_fine)
    if offset_m >= dz_fine:
        raise ValueError("Le décalage de maille doit rester inférieur au pas d'espace.")
    fine_end = min(z_max, 4.0)
    fine = [0.0]
    pos = float(offset_m)
    while pos < fine_end - _EDGE_TOL_M:
        fine.append(pos)
        pos += dz_fine
    z_fine = np.asarray(fine, dtype=float)
    if z_fine[-1] < z_max - _EDGE_TOL_M:
        coarse_dz = max(dz_fine * 20.0, 0.10)
        coarse = np.arange(z_fine[-1] + coarse_dz, z_max + coarse_dz * 0.5, coarse_dz)
        z = np.concatenate([z_fine, coarse])
    else:
        z = z_fine
    if z[-1] < z_max - 1e-6:
        z = np.append(z, z_max)
    return z


def _layer_bounds(layers: list[dict], capacities) -> list[dict]:
    bounds = []
    cursor = 0.0
    for layer in layers:
        thickness = float(layer["epaisseur_m"])
        cap = capacities(layer)
        bounds.append({
            "z0": cursor,
            "z1": cursor + thickness,
            "materiau": str(layer.get("materiau") or layer.get("code") or ""),
            "c_g": float(cap["c_g"]),
            "c_ng": float(cap["c_ng"]),
            "L": float(cap["latent"]),
            "lam_g": float(layer["lambda_g"]),
            "lam_ng": float(layer["lambda_ng"]),
        })
        cursor += thickness
    return bounds


def _segments_in(z_west: float, z_east: float, bounds: list[dict]) -> list[dict]:
    found = []
    for layer in bounds:
        start = max(z_west, layer["z0"])
        end = min(z_east, layer["z1"])
        width = end - start
        if width <= _EDGE_TOL_M:
            continue
        found.append({
            "z0": float(start),
            "z1": float(end),
            "w": float(width),
            "materiau": layer["materiau"],
            "c_g": layer["c_g"],
            "c_ng": layer["c_ng"],
            "L": layer["L"],
            "lam_g": layer["lam_g"],
            "lam_ng": layer["lam_ng"],
        })
    return found


def build_layout(z: np.ndarray, layers: list[dict], capacities) -> list[dict]:
    """Découpe chaque volume de contrôle selon les interfaces réelles."""
    bounds = _layer_bounds(layers, capacities)
    edges = [layer["z1"] for layer in bounds[:-1]]
    layout = []
    for index in range(len(z)):
        if index == 0 or index == len(z) - 1:
            layout.append({"index": index, "simple": True, "segs": [], "edges_touch": False})
            continue
        z_west = 0.5 * (float(z[index - 1]) + float(z[index]))
        z_east = 0.5 * (float(z[index]) + float(z[index + 1]))
        segs = _segments_in(z_west, z_east, bounds)
        layout.append({
            "index": index,
            "simple": len(segs) <= 1,
            "z_west": z_west,
            "z_east": z_east,
            "dz": z_east - z_west,
            "segs": segs,
            "edges_touch": any(z_west + _EDGE_TOL_M < edge < z_east - _EDGE_TOL_M for edge in edges),
        })
    return layout


def equivalent_storage(layout: list[dict], base: tuple[np.ndarray, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Capacité et chaleur latente : somme des énergies des tronçons, divisée par l'épaisseur du volume."""
    lam_g, lam_ng, c_g, c_ng, latent = base
    c_g = np.array(c_g, dtype=float, copy=True)
    c_ng = np.array(c_ng, dtype=float, copy=True)
    latent = np.array(latent, dtype=float, copy=True)
    for node in layout:
        if node["simple"]:
            continue
        width = float(node["dz"])
        c_g[node["index"]] = sum(seg["c_g"] * seg["w"] for seg in node["segs"]) / width
        c_ng[node["index"]] = sum(seg["c_ng"] * seg["w"] for seg in node["segs"]) / width
        latent[node["index"]] = sum(seg["L"] * seg["w"] for seg in node["segs"]) / width
    return c_g, c_ng, latent


def segment_state(node: dict, enthalpy: float) -> dict[str, Any]:
    """Gel depuis le côté froid. La chaleur latente encore stockée reste du côté chaud."""
    segs = node["segs"]
    phi = [0.0] * len(segs)
    etats = ["non_gele"] * len(segs)
    if node["simple"] or not segs:
        return {"phi": phi, "etats": etats, "z_front_m": None, "traverse": False}
    width = float(node["dz"])
    latent_eq = sum(seg["L"] * seg["w"] for seg in segs) / width
    if latent_eq <= 0.0:
        frozen = float(enthalpy) <= 0.0
        return {
            "phi": [1.0 if frozen else 0.0 for _ in segs],
            "etats": ["gele" if frozen else "non_gele" for _ in segs],
            "z_front_m": None,
            "traverse": False,
        }
    if float(enthalpy) >= latent_eq:
        return {"phi": phi, "etats": etats, "z_front_m": None, "traverse": False}
    if float(enthalpy) <= 0.0:
        # La fronte a quitté le volume. La température redevient celle du nœud.
        return {
            "phi": [1.0] * len(segs),
            "etats": ["gele"] * len(segs),
            "z_front_m": None,
            "traverse": True,
        }
    stored = float(enthalpy) * width
    for index in range(len(segs) - 1, -1, -1):
        cap = segs[index]["L"] * segs[index]["w"]
        if cap <= 0.0:
            phi[index] = 0.0
            continue
        held = min(cap, max(0.0, stored))
        phi[index] = 1.0 - held / cap
        stored -= held
    for index, value in enumerate(phi):
        if value >= 1.0 - 1e-12:
            etats[index] = "gele"
        elif value <= 1e-12:
            etats[index] = "non_gele"
        else:
            etats[index] = "partiellement_gele"
    z_front = None
    for index, seg in enumerate(segs):
        if phi[index] >= 1.0 - 1e-12:
            continue
        z_front = seg["z0"] + phi[index] * seg["w"]
        break
    return {
        "phi": phi,
        "etats": etats,
        "z_front_m": None if z_front is None else float(z_front),
        "traverse": False,
    }


def _piece_resistance(seg: dict, phi: float, z0: float, z1: float) -> float:
    start = max(z0, seg["z0"])
    end = min(z1, seg["z1"])
    span = end - start
    if span <= 0.0:
        return 0.0
    frozen_end = seg["z0"] + phi * seg["w"]
    frozen = max(0.0, min(end, frozen_end) - max(start, seg["z0"]))
    liquid = span - frozen
    resistance = 0.0
    if frozen > 0.0:
        resistance += frozen / seg["lam_g"]
    if liquid > 0.0:
        resistance += liquid / seg["lam_ng"]
    return resistance


def _nodal_lambda(enthalpy: float, latent: float, lam_g: float, lam_ng: float) -> float:
    if latent > 0.0 and 0.0 < enthalpy < latent:
        phi = 1.0 - enthalpy / latent
        return 1.0 / (phi / lam_g + (1.0 - phi) / lam_ng)
    if enthalpy <= 0.0:
        return lam_g
    return lam_ng


def _special_faces(z: np.ndarray, layout: list[dict], edges: list[float]) -> list[int]:
    chosen = []
    for index in range(len(z) - 1):
        left = layout[index]
        right = layout[index + 1]
        crosses = any(float(z[index]) + _EDGE_TOL_M < edge < float(z[index + 1]) - _EDGE_TOL_M for edge in edges)
        if (not left["simple"]) or (not right["simple"]) or crosses:
            chosen.append(index)
    return chosen


def conductance(
    z: np.ndarray,
    layout: list[dict],
    enthalpy: np.ndarray,
    lam_g: np.ndarray,
    lam_ng: np.ndarray,
    latent: np.ndarray,
    special: list[int],
) -> np.ndarray:
    """Conductance historique, puis correction des faces qui touchent une interface."""
    lam = _conductivity(enthalpy, latent, lam_g, lam_ng)
    g_face = _face_conductance(lam, z)
    if not special:
        return g_face
    for face in special:
        z0 = float(z[face])
        z1 = float(z[face + 1])
        cuts = [z0, z1]
        for node in (layout[face], layout[face + 1]):
            for seg in node["segs"]:
                if z0 + _EDGE_TOL_M < seg["z0"] < z1 - _EDGE_TOL_M:
                    cuts.append(seg["z0"])
                if z0 + _EDGE_TOL_M < seg["z1"] < z1 - _EDGE_TOL_M:
                    cuts.append(seg["z1"])
        cuts = sorted(set(np.round(cuts, decimals=12)))
        resistance = 0.0
        for start, end in zip(cuts[:-1], cuts[1:]):
            if end <= start:
                continue
            midpoint = 0.5 * (start + end)
            owner = face if midpoint <= 0.5 * (z0 + z1) + _EDGE_TOL_M else face + 1
            node = layout[owner]
            if node["simple"]:
                resistance += (end - start) / _nodal_lambda(
                    float(enthalpy[owner]), float(latent[owner]), float(lam_g[owner]), float(lam_ng[owner]),
                )
                continue
            state = segment_state(node, float(enthalpy[owner]))
            added = 0.0
            for seg, phi in zip(node["segs"], state["phi"]):
                added += _piece_resistance(seg, phi, start, end)
            if added <= 0.0:
                raise ValueError("Un tronçon d'interface n'a pas de résistance thermique.")
            resistance += added
        g_face[face] = 1.0 / resistance
    return g_face


def reconstruct_temperature(
    z: np.ndarray,
    temperature: np.ndarray,
    layout: list[dict],
    enthalpy: np.ndarray,
    depth: float,
) -> dict[str, Any]:
    """Température à une cote intérieure au volume, sans coefficient d'ajustement.

    Hors plateau, ou si la cote n'est pas dans un volume mixte, la valeur est
    l'interpolation nodale historique. Sur le plateau, T = 0 sur la fronte.
    Le côté froid est linéaire jusqu'au nœud amont, le côté chaud jusqu'au nœud aval.
    """
    nodal = temperature_at(z, temperature, depth)
    host = None
    for node in layout:
        if node["simple"]:
            continue
        if node["z_west"] - _EDGE_TOL_M <= depth <= node["z_east"] + _EDGE_TOL_M:
            host = node
            break
    if host is None:
        return {"temperature_c": nodal, "mode": "interpolation_nodale", "z_front_m": None, "etat": None}
    state = segment_state(host, float(enthalpy[host["index"]]))
    z_front = state["z_front_m"]
    if z_front is None:
        return {
            "temperature_c": nodal,
            "mode": "interpolation_nodale",
            "z_front_m": None,
            "etat": state["etats"],
            "phi": state["phi"],
        }
    index = host["index"]
    if depth >= z_front:
        z_east = float(z[index + 1])
        span = z_east - z_front
        frac = 0.0 if span <= _EDGE_TOL_M else (depth - z_front) / span
        value = float(temperature[index + 1]) * frac
        mode = "cote_chaud_de_la_fronte"
    else:
        z_west = float(z[index - 1])
        span = z_front - z_west
        frac = 0.0 if span <= _EDGE_TOL_M else (depth - z_west) / span
        west = float(temperature[index - 1])
        value = west + (0.0 - west) * frac
        mode = "cote_froid_de_la_fronte"
    return {
        "temperature_c": float(value),
        "mode": mode,
        "z_front_m": float(z_front),
        "etat": state["etats"],
        "phi": state["phi"],
    }


def diagnose_platform(z: np.ndarray, layers: list[dict], zpf_m: float, capacities) -> dict[str, Any]:
    """Géométrie du volume qui contient la plateforme, avant tout pas de temps."""
    layout = build_layout(z, layers, capacities)
    base = _column_arrays(z, layers, capacities)
    _lg, _lng, c_g, c_ng, latent = base
    c_g_eq, c_ng_eq, latent_eq = equivalent_storage(layout, base)
    host = None
    for node in layout:
        if node["simple"]:
            continue
        if node["z_west"] - _EDGE_TOL_M <= zpf_m <= node["z_east"] + _EDGE_TOL_M:
            host = node
            break
    if host is None:
        index = int(np.argmin(np.abs(z - zpf_m)))
        return {
            "volume_mixte": False,
            "z_noeud_m": float(z[index]),
            "ecart_noeud_m": float(z[index] - zpf_m),
        }
    index = host["index"]
    dz = float(host["dz"])
    warm_hist = latent + c_ng
    g_hist = _face_conductance(_conductivity(warm_hist, latent, base[0], base[1]), z)
    special_edges = [layer["z1"] for layer in _layer_bounds(layers, capacities)[:-1]]
    special = _special_faces(z, layout, special_edges)
    warm_volume = latent_eq + c_ng_eq
    g_vol = conductance(z, layout, warm_volume, base[0], base[1], latent_eq, special)
    return {
        "volume_mixte": True,
        "z_noeud_m": float(z[index]),
        "z_ouest_m": float(host["z_west"]),
        "z_est_m": float(host["z_east"]),
        "largeur_m": dz,
        "segments": [
            {
                "materiau": seg["materiau"],
                "z0_m": seg["z0"],
                "z1_m": seg["z1"],
                "largeur_m": seg["w"],
                "latent_j_m3": seg["L"],
                "c_g": seg["c_g"],
                "c_ng": seg["c_ng"],
                "lambda_g": seg["lam_g"],
                "lambda_ng": seg["lam_ng"],
                "energie_latente_j_m2": seg["L"] * seg["w"],
            }
            for seg in host["segs"]
        ],
        "latent_historique_j_m3": float(latent[index]),
        "latent_volume_j_m3": float(latent_eq[index]),
        "energie_latente_historique_j_m2": float(latent[index]) * dz,
        "energie_latente_volume_j_m2": float(latent_eq[index]) * dz,
        "c_ng_historique": float(c_ng[index]),
        "c_ng_volume": float(c_ng_eq[index]),
        "c_g_historique": float(c_g[index]),
        "c_g_volume": float(c_g_eq[index]),
        "g_ouest_historique": float(g_hist[index - 1]),
        "g_ouest_volume": float(g_vol[index - 1]),
        "g_est_historique": float(g_hist[index]),
        "g_est_volume": float(g_vol[index]),
    }


def propagate_split_volume(
    layers: list[dict],
    *,
    zpf_m: float,
    t_end_days: float,
    dt_days: float = 0.005,
    dz_fine_m: float = 0.005,
    t_surface: Callable[[float], float] | None = None,
    t_initial: Callable[[float], float] | None = None,
    t_base: Callable[[float], float] | None = None,
    capacity_model: str = "historical",
    sample_times: tuple[float, ...] = (),
    assembly: str = "volume",
    offset_m: float = 0.0,
    qpf_target: float | None = None,
    keep_trace: bool = True,
) -> dict[str, Any]:
    """Même schéma enthalpique. `volume` corrige les volumes traversés par une interface.

    `historique` reproduit l'affectation nodale actuelle, y compris sur une maille décalée.
    Les deux intégrales de plateforme sont tenues en parallèle :
    la température nodale interpolée, et la température reconstruite sur la cote.
    """
    if assembly not in {"volume", "historique"}:
        raise ValueError("Assemblage inconnu.")
    if dt_days <= 0 or dz_fine_m <= 0 or zpf_m <= 0:
        raise ValueError("Pas de temps, pas d'espace ou Zpf non physique.")
    if capacity_model == "historical":
        capacities = volumetric_capacities
    elif capacity_model == "h1":
        capacities = volumetric_capacities_h1
    else:
        raise ValueError(f"Modèle de capacité thermique inconnu : {capacity_model}")
    resolved = [resolve_layer(layer) for layer in layers]
    z_max = sum(float(layer["epaisseur_m"]) for layer in resolved)
    if z_max < zpf_m + 5.0:
        raise ValueError("Le massif doit couvrir la plateforme et son support thermique.")
    z = mesh_nodes(z_max, dz_fine_m, offset_m)
    layout = build_layout(z, resolved, capacities)
    lam_g, lam_ng, c_g, c_ng, latent = _column_arrays(z, resolved, capacities)
    edges = [item["z1"] for item in _layer_bounds(resolved, capacities)[:-1]]
    special = _special_faces(z, layout, edges) if assembly == "volume" else []
    if assembly == "volume":
        c_g, c_ng, latent = equivalent_storage(layout, (lam_g, lam_ng, c_g, c_ng, latent))
    surf = t_surface or tsurf_lcpc
    base = t_base or (lambda _t: 14.0)
    initial = t_initial or (lambda depth: t0_lcpc(depth, zpf_m))
    temperature = np.array([initial(float(depth)) for depth in z], dtype=float)
    enthalpy = np.where(temperature >= 0.0, latent + c_ng * temperature, c_g * temperature)
    diagnosis = diagnose_platform(z, resolved, zpf_m, capacities) if assembly == "volume" else {
        "volume_mixte": False,
        "z_noeud_m": float(z[int(np.argmin(np.abs(z - zpf_m)))]),
    }
    t_days = 0.0
    i_node = 0.0
    i_face = 0.0
    is_index = 0.0
    t_surf_prev = float(surf(0.0))
    q_prev_node = 0.0
    q_prev_face = 0.0
    z_temp_prev = front_depth(z, temperature)
    passages = {"noeud": None, "interface": None}
    t_node_prev = temperature_at(z, temperature, zpf_m)
    rebuilt = reconstruct_temperature(z, temperature, layout, enthalpy, zpf_m)
    t_face_prev = float(rebuilt["temperature_c"]) if assembly == "volume" else t_node_prev
    e_net = 0.0
    dz_cell = 0.5 * (z[2:] - z[:-2])
    h_ref = float(np.dot(enthalpy[1:-1], dz_cell))
    targets = sorted(float(item) for item in sample_times)
    target_i = 0
    samples: list[dict] = []
    trace: list[tuple[float, float, float, float]] = []
    t_phase = None
    t_front = None
    t_node_cold = None
    t_face_cold = None
    t_q_node = None
    t_q_face = None
    host = None
    for node in layout:
        if node["simple"]:
            continue
        if node["z_west"] - _EDGE_TOL_M <= zpf_m <= node["z_east"] + _EDGE_TOL_M:
            host = node
            break
    max_steps = int(math_ceil(t_end_days / dt_days)) + 2
    steps = 0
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
        g_face = None
        for _picard in range(4):
            g_face = conductance(z, layout, h_n, lam_g, lam_ng, latent, special)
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
        q_face = g_face * (t_new[:-1] - t_new[1:])
        e_net += float(q_face[0] - q_face[-1]) * dt_step_s
        enthalpy = h_trial
        enthalpy[0] = latent[0] + c_ng[0] * t_surf if t_surf >= 0.0 else c_g[0] * t_surf
        enthalpy[-1] = latent[-1] + c_ng[-1] * t_bottom if t_bottom >= 0.0 else c_g[-1] * t_bottom
        temperature = temperature_from_enthalpy(enthalpy, latent, c_g, c_ng)
        temperature[0] = t_surf
        temperature[-1] = t_bottom
        t_node = temperature_at(z, temperature, zpf_m)
        face_state = reconstruct_temperature(z, temperature, layout, enthalpy, zpf_m)
        t_face = float(face_state["temperature_c"]) if assembly == "volume" else t_node
        i_node = i_node + surface_frost_increment(t_node_prev, t_node, dt_step)
        i_face = i_face + surface_frost_increment(t_face_prev, t_face, dt_step)
        is_before = is_index
        is_next = is_index + surface_frost_increment(t_surf_prev, t_surf, dt_step)
        q_node = frost_quantity(i_node)
        q_face = frost_quantity(i_face)
        z_temp = front_depth(z, temperature)
        if qpf_target is not None:
            for name, q_prev, q_next in (
                ("noeud", q_prev_node, q_node),
                ("interface", q_prev_face, q_face),
            ):
                if passages[name] is not None or not (q_prev < float(qpf_target) <= q_next):
                    continue
                span = q_next - q_prev
                frac = 0.0 if span == 0.0 else (float(qpf_target) - q_prev) / span
                if z_temp_prev is not None and z_temp is not None:
                    z_interp = z_temp_prev + frac * (z_temp - z_temp_prev)
                else:
                    z_interp = z_temp
                delta_h = float(np.dot(enthalpy[1:-1], dz_cell)) - h_ref
                diagnosed = front_from_enthalpy(z, enthalpy, latent)
                passages[name] = {
                    "temps_j": float(t_days + frac * dt_step),
                    "is_c_j": float(is_before + frac * (is_next - is_before)),
                    "zgel_m": None if z_interp is None else float(z_interp),
                    "zgel_enthalpie_m": diagnosed["depth_m"],
                    "bilan": (float(e_net) - delta_h) / delta_h if delta_h != 0.0 else 0.0,
                }
        i_pf = int(np.argmin(np.abs(z - zpf_m)))
        phase_now = None
        if assembly == "volume" and host is not None:
            phase_now = segment_state(host, float(enthalpy[host["index"]]))
            if t_phase is None and any(item != "non_gele" for item in phase_now["etats"]):
                t_phase = float(t_next)
            reached = phase_now["z_front_m"] is not None and phase_now["z_front_m"] >= zpf_m - _EDGE_TOL_M
            if t_front is None and (reached or phase_now.get("traverse")):
                t_front = float(t_next)
        elif t_phase is None and float(latent[i_pf]) > 0.0 and float(enthalpy[i_pf]) < float(latent[i_pf]) - 1.0:
            t_phase = float(t_next)
        if t_node_cold is None and t_node < -1e-6:
            t_node_cold = float(t_next)
        if t_face_cold is None and t_face < -1e-6:
            t_face_cold = float(t_next)
        if t_q_node is None and q_node > 0.0:
            t_q_node = float(t_next)
        if t_q_face is None and q_face > 0.0:
            t_q_face = float(t_next)
        while target_i < len(targets) and targets[target_i] <= t_next + 1e-9:
            delta_h = float(np.dot(enthalpy[1:-1], dz_cell)) - h_ref
            diagnosed = front_from_enthalpy(z, enthalpy, latent)
            samples.append({
                "t_request_j": targets[target_i],
                "t_j": float(t_next),
                "q_noeud": float(q_node),
                "q_interface": float(q_face),
                "t_noeud_c": float(t_node),
                "t_interface_c": float(t_face),
                "mode_temperature": face_state.get("mode"),
                "z_front_volume_m": face_state.get("z_front_m"),
                "etats": face_state.get("etat"),
                "phi": face_state.get("phi"),
                "zgel_enthalpie_m": diagnosed["depth_m"],
                "zgel_temperature_m": z_temp,
                "is_c_j": float(is_next),
                "e_net_j_m2": float(e_net),
                "delta_h_j_m2": delta_h,
                "bilan": (float(e_net) - delta_h) / delta_h if delta_h != 0.0 else 0.0,
            })
            target_i += 1
        if keep_trace:
            trace.append((float(t_next), float(q_node), float(q_face), float(t_node), float(t_face)))
        t_days = t_next
        t_node_prev = t_node
        t_face_prev = t_face
        t_surf_prev = t_surf
        is_index = is_next
        q_prev_node = q_node
        q_prev_face = q_face
        z_temp_prev = z_temp
    return {
        "samples": samples,
        "steps": steps,
        "n_nodes": int(len(z)),
        "z_max_m": float(z[-1]),
        "assembly": assembly,
        "diagnostic": diagnosis,
        "trace": trace,
        "t_final_j": float(t_days),
        "is_final_c_j": float(is_index),
        "q_final_noeud": float(q_prev_node),
        "q_final_interface": float(q_prev_face),
        "passage_noeud": passages["noeud"],
        "passage_interface": passages["interface"],
        "t_transition_j": t_phase,
        "t_fronte_plateforme_j": t_front,
        "t_noeud_negatif_j": t_node_cold,
        "t_interface_negative_j": t_face_cold,
        "t_q_noeud_j": t_q_node,
        "t_q_interface_j": t_q_face,
        "n_faces_speciales": len(special),
    }

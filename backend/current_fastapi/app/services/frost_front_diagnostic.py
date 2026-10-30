"""Diagnostic de la fronte de gel à partir de l'enthalpie.

Le solveur historique continue d'appeler `front_depth`, qui lit seulement
la température. Ce module ne modifie ni cette fonction ni les résultats
qu'elle renvoie. La reconstruction ci-dessous est réservée au chemin
expérimental.
"""

from __future__ import annotations

from typing import Any, Callable

import numpy as np

from app.services.frost_materials import resolve_layer, volumetric_capacities, volumetric_capacities_h1
from app.services.frost_postprocess import frost_quantity, surface_frost_increment
from app.services.frost_surface import surface_temperature
from app.services.frost_thermal_solver import (
    _column_arrays,
    _conductivity,
    _divergence,
    _face_conductance,
    _mesh,
    _mesh_interfaces_on_faces,
    _SECONDS_PER_DAY,
    front_depth,
    math_ceil,
    temperature_at,
    temperature_from_enthalpy,
    t0_lcpc,
    tsurf_lcpc,
    _solve_temperature,
)

FROZEN = "gele"
TRANSITION = "transition"
UNFROZEN = "non_gele"
INDETERMINATE = "indetermine"


def phase_of_enthalpy(enthalpy: float, latent: float) -> str:
    """A gelé, B en transition, C non gelé.

    Une enthalpie au-dessus du palier latent est non gelée même si la
    température affichée est 0 °C. Sans chaleur latente, la phase est
    indéterminée.
    """
    if float(latent) <= 0.0:
        return INDETERMINATE
    value = float(enthalpy)
    if value <= 0.0:
        return FROZEN
    if value >= float(latent):
        return UNFROZEN
    return TRANSITION


def front_from_enthalpy(z, enthalpy, latent) -> dict[str, Any]:
    """Position de la fronte à partir de la fraction gelée du volume de contrôle.

    Le gel progresse depuis la surface. La fraction gelée d'un nœud en
    transition est φ = 1 − H/L, la même fraction que la conductivité
    harmonique du schéma. L'épaisseur de glace équivalente est la somme des
    φ sur les volumes actifs. Une traînée dont la fraction tombe sous 10⁻⁴
    de celle du premier volume actif est un résidu du palier latent, pas une
    seconde fronte. Aucun calage sur une solution analytique n'est introduit.

    Si la fronte n'a pas atteint le premier volume, ou si le matériau n'a pas
    de chaleur latente, la profondeur n'est pas inventée.
    """
    depths = np.asarray(z, dtype=float)
    stored = np.asarray(enthalpy, dtype=float)
    plateau = np.asarray(latent, dtype=float)
    if depths.size < 3:
        return _front_result(None, "indetermine", "colonne_trop_courte")
    states = [phase_of_enthalpy(stored[i], plateau[i]) for i in range(depths.size)]
    if all(state == INDETERMINATE for state in states):
        return _front_result(None, "indetermine", "pas_de_chaleur_latente")

    last = None
    spread = 0
    first_transition = None
    last_transition = None
    phi_floor = None
    profile: list[tuple[float, float]] = []
    for index in range(1, depths.size - 1):
        state = states[index]
        if state == INDETERMINATE:
            return _front_result(None, "indetermine", "couche_sans_chaleur_latente", states=states)
        if state == UNFROZEN:
            break
        if state == TRANSITION:
            phi = 1.0 - float(stored[index]) / float(plateau[index])
            # La traînée au-delà du premier volume actif est un résidu numérique :
            # sur le palier latent, la fraction tombe de plusieurs ordres de grandeur
            # d'un nœud au suivant. Elle ne déplace pas la fronte.
            if phi_floor is None:
                phi_floor = max(phi * 1e-4, 1.0 / float(plateau[index]))
            elif phi < phi_floor:
                break
            spread += 1
            if first_transition is None:
                first_transition = index
            last_transition = index
            profile.append((float(depths[index]), phi))
        last = index
    if last is None:
        z_west = 0.5 * (depths[0] + depths[1])
        return _front_result(
            None,
            "non_gele",
            "front_non_entree_dans_le_premier_volume",
            states=states,
            borne_sup_m=float(z_west),
        )

    z_west = 0.5 * (depths[last - 1] + depths[last])
    z_east = 0.5 * (depths[last] + depths[last + 1])
    if states[last] == TRANSITION and first_transition is not None:
        depth = 0.5 * (depths[first_transition - 1] + depths[first_transition])
        for node in range(first_transition, last + 1):
            if states[node] != TRANSITION:
                continue
            west = 0.5 * (depths[node - 1] + depths[node])
            east = 0.5 * (depths[node] + depths[node + 1])
            phi = min(1.0, max(0.0, 1.0 - float(stored[node]) / float(plateau[node])))
            if node == first_transition:
                depth = west
            depth += phi * (east - west)
        method = "fraction_volumique"
        status = "transition_etalee" if spread > 1 else "transition"
    else:
        nxt = states[last + 1]
        if nxt in {UNFROZEN, TRANSITION}:
            depth = z_east
            method = "face_entre_volumes"
            status = "gele"
        elif last == depths.size - 2 and states[last] == FROZEN:
            depth = float(depths[-1])
            method = "colonne_gelee"
            status = "colonne_gelee"
        else:
            return _front_result(
                None,
                "indetermine",
                "voisinage_ambigu",
                states=states,
                node=int(last),
                voisin=states[last + 1],
            )
    return _front_result(
        float(depth),
        status,
        method,
        states=states,
        fraction=None if states[last] != TRANSITION else float(1.0 - stored[last] / plateau[last]),
        node=int(last),
        z_west_m=float(z_west),
        z_east_m=float(z_east),
        z_transition_min_m=None if first_transition is None else float(depths[first_transition]),
        z_transition_max_m=None if last_transition is None else float(depths[last_transition]),
        profile=profile,
    )


def _front_result(depth, status, method, **extra) -> dict[str, Any]:
    states = extra.pop("states", None)
    out = {
        "depth_m": None if depth is None else float(depth),
        "status": status,
        "method": method,
    }
    out.update(extra)
    if states is not None:
        out["n_gele"] = states.count(FROZEN)
        out["n_transition"] = states.count(TRANSITION)
        out["n_non_gele"] = states.count(UNFROZEN)
        out["n_indetermine"] = states.count(INDETERMINATE)
    return out


def observe_propagation(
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
    placement: str = "node",
    trace_platform: bool = False,
) -> dict[str, Any]:
    """Même schéma que le solveur, avec la fronte enthalpique en plus.

    Le flux de surface enregistré est celui du schéma, q = G (T0 − T1).
    Le gradient thermique reconstruit avec λ_face / Δz redonne la même valeur :
    les deux lectures ne sont pas indépendantes.
    """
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
    z = _mesh(z_max, dz_fine_m) if placement == "node" else _mesh_interfaces_on_faces(resolved, dz_fine_m)
    _lam_g, _lam_ng, c_g, c_ng, latent = _column_arrays(z, resolved, capacities)
    lam_g, lam_ng = _lam_g, _lam_ng
    surf = t_surface or tsurf_lcpc
    base = t_base or (lambda _t: 14.0)
    initial = t_initial or (lambda depth: t0_lcpc(depth, zpf_m))
    temperature = np.array([initial(float(depth)) for depth in z], dtype=float)
    enthalpy = np.where(temperature >= 0.0, latent + c_ng * temperature, c_g * temperature)
    t_days = 0.0
    i_platform = 0.0
    t_pf_prev = temperature_at(z, temperature, zpf_m)
    q_prev = 0.0
    e_net = 0.0
    dz_cell = 0.5 * (z[2:] - z[:-2])
    h_ref = float(np.dot(enthalpy[1:-1], dz_cell))
    i_pf = int(np.argmin(np.abs(z - float(zpf_m))))
    targets = sorted(float(item) for item in sample_times)
    target_i = 0
    samples: list[dict] = []
    first_step: dict[str, float] | None = None
    t_phase = None
    t_quantity = None
    trace: list[tuple[float, float, float | None, str]] = []
    platform_trace: list[tuple] = []
    width_pf = float(dz_cell[i_pf - 1]) if 0 < i_pf < len(z) - 1 else float("nan")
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
        q_face = g_face * (t_new[:-1] - t_new[1:])
        e_net += float(q_face[0] - q_face[-1]) * dt_step_s
        span = float(z[1] - z[0])
        lambda_face = float(g_face[0] * span)
        q_conductance = float(q_face[0])
        q_gradient = lambda_face * (float(t_new[0]) - float(t_new[1])) / span
        if first_step is None:
            first_step = {
                "dt_days": float(dt_step),
                "q_w_m2": q_conductance,
                "heat_j_m2": q_conductance * dt_step_s,
            }
        enthalpy = h_trial
        enthalpy[0] = latent[0] + c_ng[0] * t_surf if t_surf >= 0.0 else c_g[0] * t_surf
        enthalpy[-1] = latent[-1] + c_ng[-1] * t_bottom if t_bottom >= 0.0 else c_g[-1] * t_bottom
        temperature = temperature_from_enthalpy(enthalpy, latent, c_g, c_ng)
        temperature[0] = t_surf
        temperature[-1] = t_bottom
        t_pf = temperature_at(z, temperature, zpf_m)
        i_next = i_platform + surface_frost_increment(t_pf_prev, t_pf, dt_step)
        q_next = frost_quantity(i_next)
        legacy = front_depth(z, temperature)
        diagnosed = front_from_enthalpy(z, enthalpy, latent)
        phase_pf = phase_of_enthalpy(float(enthalpy[i_pf]), float(latent[i_pf]))
        if t_phase is None and phase_pf in {TRANSITION, FROZEN}:
            t_phase = float(t_next)
        if t_quantity is None and q_next > 0.0:
            t_quantity = float(t_next)
        trace.append((float(t_next), float(q_next), diagnosed["depth_m"], phase_pf))
        if trace_platform and 0 < i_pf < len(q_face):
            latent_pf = float(latent[i_pf])
            stored_pf = float(enthalpy[i_pf])
            if phase_pf == TRANSITION and latent_pf > 0.0:
                phi_pf = 1.0 - stored_pf / latent_pf
            elif phase_pf == FROZEN:
                phi_pf = 1.0
            elif phase_pf == UNFROZEN:
                phi_pf = 0.0
            else:
                phi_pf = float("nan")
            platform_trace.append((
                float(t_next),
                float(temperature[i_pf]),
                stored_pf,
                phi_pf,
                float(q_face[i_pf - 1]),
                float(q_face[i_pf]),
            ))
        while target_i < len(targets) and targets[target_i] <= t_next + 1e-9:
            delta_h = float(np.dot(enthalpy[1:-1], dz_cell)) - h_ref
            samples.append({
                "t_request_j": targets[target_i],
                "t_j": float(t_next),
                "q_zpf": float(q_next),
                "t_pf_c": float(t_pf),
                "zgel_temperature_m": None if legacy is None else float(legacy),
                "zgel_enthalpie_m": diagnosed["depth_m"],
                "front_status": diagnosed["status"],
                "front_method": diagnosed["method"],
                "n_transition": diagnosed.get("n_transition"),
                "z_transition_min_m": diagnosed.get("z_transition_min_m"),
                "z_transition_max_m": diagnosed.get("z_transition_max_m"),
                "fraction": diagnosed.get("fraction"),
                "profile": diagnosed.get("profile"),
                "node": diagnosed.get("node"),
                "voisin": diagnosed.get("voisin"),
                "phase_plateforme": phase_pf,
                "enthalpie_plateforme": float(enthalpy[i_pf]),
                "latent_plateforme": float(latent[i_pf]),
                "z_noeud_plateforme_m": float(z[i_pf]),
                "e_net_j_m2": float(e_net),
                "delta_h_j_m2": delta_h,
                "q_surface_w_m2": q_conductance,
                "q_gradient_w_m2": q_gradient,
                "flux_identiques": abs(q_conductance - q_gradient) <= 1e-6 * max(1.0, abs(q_conductance)),
            })
            target_i += 1
        t_days = t_next
        i_platform = i_next
        t_pf_prev = t_pf
        q_prev = q_next
    return {
        "samples": samples,
        "steps": steps,
        "n_nodes": int(len(z)),
        "z_noeud_plateforme_m": float(z[i_pf]),
        "ecart_noeud_plateforme_m": float(z[i_pf] - float(zpf_m)),
        "t_transition_plateforme_j": t_phase,
        "t_qpf_positif_j": t_quantity,
        "premier_pas": first_step,
        "q_final": float(q_prev),
        "trace": trace,
        "largeur_volume_plateforme_m": width_pf,
        "plateforme": platform_trace,
    }

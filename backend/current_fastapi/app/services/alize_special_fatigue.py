"""Fatigue et dommage de Miner pour une charge spéciale.

Réutilise kr, ks, δ, u et l'inversion NE de la chaîne routière.
N'appelle pas le critère εz routier. Ne déclare pas une conformité.
Les champs mécaniques sont calculés une fois par structure et par état :
les durées et le coefficient de trace ne relancent pas PyMastic.
"""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from app.services.alize_athenza import inverse_ne_admissible
from app.services.alize_reglementaire import (
    RISK_U,
    compute_delta,
    compute_kr,
    compute_sh_detail,
    is_bituminous_layer,
    is_platform_layer,
    ks_for_platform,
    risk_u,
)
from app.services.alize_special_load import compute_special_load_strains, matrix_layer_sets

BANNER = "Résultat dépendant des hypothèses de fatigue et de répartition."
EPS_Z_CRITERION = "NON DEFINI POUR CHARGE SPECIALE"
F_NOTE = "Coefficient de répartition transversal — sensibilité, pas donnée dossier"
F_SCENARIOS = (1.0, 0.75, 0.50, 0.33, 0.25, 0.20, 0.10, 0.05)
KC_SOURCES = ("NF", "catalogue", "fiche_materiau", "hypothese", "autre")
SH_MODES = ("SH_SAISI", "SH_FORMULE_RALAB", "SH_NON_DEFINI")
STATE_ORDER = (
    "av_charge",
    "ar_charge",
    "complet_charge",
    "av_vide",
    "ar_vide",
    "complet_vide",
)
STATE_LABELS = {
    "av_charge": "Avant chargé",
    "ar_charge": "Arrière chargé",
    "complet_charge": "Véhicule chargé complet",
    "av_vide": "Avant vide",
    "ar_vide": "Arrière vide",
    "complet_vide": "Véhicule vide complet",
}
LOADED_STATES = {"av_charge", "ar_charge", "complet_charge"}
EMPTY_STATES = {"av_vide", "ar_vide", "complet_vide"}
LINEARITY_NOTE = (
    "D est proportionnel à f et à la durée sans croissance : "
    "N_i dépend de f et de la durée, N_adm n'en dépend pas "
    "(kc, kr, ks et kθ sont indépendants du trafic)."
)


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def damage_status_label(damage: float) -> str:
    if abs(float(damage) - 1.0) <= 1e-9:
        return "seuil"
    if float(damage) < 1.0:
        return "marge mécanique calculée"
    return "dommage calculé supérieur à 1"


def fmax_from_unit_damage(damage_at_f1: float) -> float:
    """fmax = min(1, 1/D(f=1)). Valable seulement si D est linéaire en f."""
    damage = float(damage_at_f1)
    if not math.isfinite(damage) or damage < 0:
        raise ValueError("Dommage non exploitable pour fmax.")
    if damage == 0:
        return 1.0
    return min(1.0, 1.0 / damage)


def platform_calcul_modulus(platform: dict | None) -> float | None:
    platform = platform or {}
    hosted = platform.get("plateforme") or {}
    arase = platform.get("arase") or {}
    for value in (
        hosted.get("module_plateforme_calcul"),
        arase.get("module"),
        arase.get("E"),
    ):
        number = _num(value)
        if number is not None:
            return number
    return None


def _lower_bituminous_layer(layers: list[dict] | None) -> dict:
    chosen = None
    for layer in layers or []:
        if is_bituminous_layer(layer) and not is_platform_layer(layer):
            chosen = layer
    if not chosen:
        raise ValueError("Aucune couche liée pour la fatigue.")
    thickness = _num(chosen.get("epaisseur"))
    if thickness is None or thickness <= 0:
        raise ValueError("Épaisseur de la couche liée de fatigue absente.")
    return chosen


def resolve_sh(fatigue: dict, layers: list[dict] | None) -> dict[str, Any]:
    mode = str((fatigue or {}).get("sh_mode") or "SH_NON_DEFINI").strip()
    if mode not in SH_MODES:
        raise ValueError("Mode Sh inconnu. Choisir SH_SAISI, SH_FORMULE_RALAB ou SH_NON_DEFINI.")
    layer = _lower_bituminous_layer(layers)
    thickness_m = float(layer["epaisseur"]) / 100.0
    if mode == "SH_NON_DEFINI":
        raise ValueError("Sh non défini : fatigue bloquée. Aucune formule interne n'est appliquée.")
    if mode == "SH_SAISI":
        value = _num(fatigue.get("sh"))
        if value is None:
            raise ValueError("Sh saisi absent.")
        if value < 0:
            raise ValueError("Sh saisi négatif.")
        return {
            "mode": mode,
            "value_m": value,
            "formule": None,
            "epaisseur_m": thickness_m,
            "couche": layer.get("materiau"),
            "source": fatigue.get("sh_source") or "",
            "status": "saisi",
        }
    detail = compute_sh_detail(
        epaisseur_m=thickness_m,
        layer=layer,
        fonction_structurale=layer.get("fonction_structurale") or layer.get("fonction"),
        material_family=layer.get("famille"),
    )
    return {
        "mode": mode,
        "value_m": float(detail["value"]),
        "formule": detail.get("formule"),
        "epaisseur_m": thickness_m,
        "couche": layer.get("materiau"),
        "source": detail.get("source_reference"),
        "status": detail.get("status") or "to_verify",
        "ruleset_id": detail.get("ruleset_id"),
    }


def resolve_cycle(cycle: dict | None) -> dict[str, float]:
    cycle = cycle or {}
    definition = str(cycle.get("definition") or "undefined").strip().lower()
    if definition in {"", "undefined", "non_defini", "à_confirmer", "a_confirmer"}:
        raise ValueError(
            "cycle_definition = undefined. "
            "Le sens d'une rotation n'est pas décidé automatiquement."
        )
    if definition != "explicite":
        raise ValueError("cycle_definition doit être explicite.")
    raw = cycle.get("passages") or {}
    passages: dict[str, float] = {}
    for state in STATE_ORDER:
        value = _num(raw.get(state))
        if value is None or value == 0:
            continue
        if value < 0:
            raise ValueError(f"Passages négatifs pour {STATE_LABELS[state]}.")
        passages[state] = value
    if not passages:
        raise ValueError("Aucun passage par rotation dans le cycle.")
    loaded_axle = passages.get("av_charge", 0) > 0 or passages.get("ar_charge", 0) > 0
    empty_axle = passages.get("av_vide", 0) > 0 or passages.get("ar_vide", 0) > 0
    if passages.get("complet_charge", 0) > 0 and loaded_axle:
        raise ValueError(
            "Double comptage : véhicule chargé complet et essieux chargés sont actifs ensemble."
        )
    if passages.get("complet_vide", 0) > 0 and empty_axle:
        raise ValueError(
            "Double comptage : véhicule vide complet et essieux vides sont actifs ensemble."
        )
    return passages


def _require(fatigue: dict, key: str, label: str) -> float:
    value = _num((fatigue or {}).get(key))
    if value is None:
        raise ValueError(f"{label} absent.")
    return value


def build_fatigue_law(
    fatigue: dict | None,
    *,
    layers: list[dict] | None,
    platform: dict | None,
) -> dict[str, Any]:
    """Facteurs de la loi RaLab. kc, risque et Sh absents bloquent le calcul."""
    fatigue = fatigue or {}
    eps6 = _require(fatigue, "eps6", "ε6")
    slope = _require(fatigue, "b", "b")
    sn = _require(fatigue, "sn", "SN")
    e10 = _require(fatigue, "e10", "E10")
    e_theta = _require(fatigue, "e_theta", "Eθ")
    kc = _require(fatigue, "kc", "kc")
    risque = _require(fatigue, "risque", "risque")
    if eps6 <= 0 or e10 <= 0 or e_theta <= 0 or kc <= 0:
        raise ValueError("ε6, E10, Eθ et kc doivent être strictement positifs.")
    if slope == 0:
        raise ValueError("Pente b nulle : inversion impossible.")
    source = str(fatigue.get("kc_source") or "").strip()
    if source not in KC_SOURCES:
        raise ValueError("Source kc absente. Aucune valeur d'une autre grave n'est reprise.")
    keys = sorted(RISK_U)
    if risque < keys[0] or risque > keys[-1]:
        raise ValueError(
            f"Risque {risque:g} % hors table u ({keys[0]:g}–{keys[-1]:g} %). "
            "Pas d'extrapolation silencieuse, pas de défaut 5 %."
        )
    modulus = platform_calcul_modulus(platform)
    if modulus is None or modulus <= 0:
        raise ValueError("Module PF absent : ks non calculé.")
    sh = resolve_sh(fatigue, layers)
    u = risk_u(risque)
    delta = compute_delta(sn=sn, b=slope, sh_m=sh["value_m"])
    kr = compute_kr(risque_pct=risque, b=slope, sn=sn, sh_m=sh["value_m"])
    ks_info = ks_for_platform(module_plateforme_calcul=modulus)
    ks = ks_info.get("ks")
    if ks is None:
        raise ValueError("ks absent pour le module PF saisi.")
    ktheta = math.sqrt(e10 / e_theta)
    return {
        "eps6": eps6,
        "b": slope,
        "sn": sn,
        "e10": e10,
        "e_theta": e_theta,
        "kc": kc,
        "kc_source": source,
        "kc_source_detail": fatigue.get("kc_source_detail") or "",
        "risque_pct": risque,
        "u": u,
        "u_source": "risk_u — interpolation des bornes RISK_U déjà présentes dans RaLab",
        "sh": sh,
        "delta": delta,
        "kr": kr,
        "ks": ks,
        "ks_source": ks_info.get("ks_source"),
        "ks_table": ks_info.get("ks_table"),
        "ks_status": ks_info.get("ks_status"),
        "ks_rule": ks_info.get("ks_rule"),
        "ks_input": ks_info.get("ks_input"),
        "ktheta": ktheta,
        "module_pf_mpa": modulus,
        "formule": "εadm = ε6·(NE/1e6)^b·kc·kr·ks·√(E10/Eθ)",
    }


def ne_admissible_at(eps_udef: float, law: dict[str, Any]) -> float:
    """Même inversion que inverse_ne_admissible. ε ≤ 0 → capacité infinie."""
    if eps_udef <= 0:
        return math.inf
    found = inverse_ne_admissible(
        eps_calc=float(eps_udef),
        eps6=law["eps6"],
        b=law["b"],
        kc=law["kc"],
        kr=law["kr"],
        ks=law["ks"],
        ktheta=law["ktheta"],
    )
    return float(found["value"])


def cumulative_damage_grid(
    strains_by_state: dict[str, np.ndarray],
    passages: dict[str, float],
    *,
    annual_rotations: float,
    years: float,
    trace_f: float,
    law: dict[str, Any],
) -> np.ndarray:
    """D(X,Y) = Σ N_i / N_adm(ε_i(X,Y)). Pas la somme des maxima de chaque état."""
    if trace_f <= 0 or trace_f > 1:
        raise ValueError("f doit appartenir à ]0 ; 1].")
    if annual_rotations <= 0 or years <= 0:
        raise ValueError("Rotations annuelles ou durée non positives.")
    arrays = [np.asarray(strains_by_state[state], dtype=np.float64) for state in passages]
    if not arrays:
        raise ValueError("Aucun état pour le dommage.")
    shape = arrays[0].shape
    if any(array.shape != shape for array in arrays):
        raise ValueError("Les états n'ont pas la même grille : dommage spatial impossible.")
    damage = np.zeros(shape, dtype=np.float64)
    for state, strain in zip(passages, arrays):
        applied = float(annual_rotations) * float(years) * float(passages[state]) * float(trace_f)
        flat_damage = damage.ravel()
        for index, eps in enumerate(strain.ravel()):
            if eps <= 0 or applied == 0:
                continue
            capacity = ne_admissible_at(float(eps), law)
            flat_damage[index] += applied / capacity
    return damage


def _traffic(params: dict) -> dict[str, Any]:
    raw = (params or {}).get("traffic_special") or {}
    annual = _num(raw.get("annual_rotations"))
    if annual is None or annual <= 0:
        raise ValueError("Rotations annuelles absentes.")
    durations = []
    for value in raw.get("duration_years") or []:
        number = _num(value)
        if number is None or number <= 0:
            raise ValueError("Durée de service illisible.")
        durations.append(number)
    if not durations:
        raise ValueError("Durées de service absentes.")
    custom = _num(raw.get("f"))
    if custom is not None and (custom <= 0 or custom > 1):
        raise ValueError("f doit appartenir à ]0 ; 1].")
    return {
        "annual_rotations": annual,
        "duration_years": durations,
        "f": custom,
        "note": raw.get("rotation_note") or "Définition opérationnelle d'une rotation à confirmer dans le dossier.",
    }


def _wheels_for(params: dict, state: str) -> list[dict]:
    stored = ((params.get("special_states") or {}).get(state) or {}).get("wheels")
    if not stored:
        raise ValueError(
            f"Roues absentes pour {STATE_LABELS[state]}. "
            "Charger un scénario explicitement : ce n'est pas une constante du solveur."
        )
    return stored


def _peak_of(values: list[float | None]) -> float | None:
    usable = [value for value in values if value is not None]
    if not usable:
        return None
    return max(usable)


def damage_from_fields(
    fields_by_state: dict[str, dict[str, Any]],
    passages: dict[str, float],
    law: dict[str, Any],
    traffic: dict[str, Any],
) -> dict[str, Any]:
    strains = {
        state: np.asarray(fields_by_state[state]["eps_t_udef"], dtype=np.float64)
        for state in passages
    }
    vertical = {
        state: np.asarray(fields_by_state[state]["eps_z_udef"], dtype=np.float64)
        for state in passages
    }
    unit = cumulative_damage_grid(
        strains,
        passages,
        annual_rotations=traffic["annual_rotations"],
        years=1.0,
        trace_f=1.0,
        law=law,
    )
    reference = fields_by_state[next(iter(passages))]
    x_m = np.asarray(reference["x_m"], dtype=np.float64)
    y_m = np.asarray(reference["y_m"], dtype=np.float64)
    durations = []
    maps: dict[str, list[float]] = {}
    for years in traffic["duration_years"]:
        grid = unit * float(years)
        index = int(np.argmax(grid))
        dmax = float(grid[index])
        fmax = fmax_from_unit_damage(dmax)
        durations.append({
            "annees": years,
            "n_total": traffic["annual_rotations"] * years,
            "dmax_f1": dmax,
            "lecture_f1": damage_status_label(dmax),
            "fmax": fmax,
            "n_trace_max_par_an": traffic["annual_rotations"] * fmax,
            "rotations_trace_max_par_an": traffic["annual_rotations"] * fmax,
            "x_m": float(x_m[index]),
            "y_m": float(y_m[index]),
            "f_utilisateur": None if traffic["f"] is None else {
                "f": traffic["f"],
                "dmax": dmax * traffic["f"],
                "lecture": damage_status_label(dmax * traffic["f"]),
                "x_m": float(x_m[index]),
                "y_m": float(y_m[index]),
            },
        })
        key = str(int(years)) if float(years).is_integer() else str(years)
        maps[key] = [float(value) for value in grid]
    scenarios = []
    d_year1 = float(np.max(unit))
    for factor in F_SCENARIOS:
        scenarios.append({
            "f": factor,
            "note": F_NOTE,
            "dmax_par_an": d_year1 * factor,
        })
    if traffic["f"] is not None and all(abs(traffic["f"] - factor) > 1e-9 for factor in F_SCENARIOS):
        scenarios.append({
            "f": traffic["f"],
            "note": "Valeur saisie",
            "dmax_par_an": d_year1 * traffic["f"],
        })
    eps_z_envelope = np.maximum.reduce([vertical[state] for state in passages])
    z_index = int(np.argmax(eps_z_envelope))
    return {
        "durees": durations,
        "scenarios_f": scenarios,
        "f_note": F_NOTE,
        "linearite": LINEARITY_NOTE,
        "carte": {
            "n_x": int(reference.get("n_x") or x_m.size),
            "n_y": int(reference.get("n_y") or 1),
            "x_m": [float(value) for value in x_m],
            "y_m": [float(value) for value in y_m],
            "eps_t": {state: fields_by_state[state]["eps_t_udef"] for state in passages},
            "eps_z": {state: fields_by_state[state]["eps_z_udef"] for state in passages},
            "damage_f1": maps,
        },
        "eps_z_max_udef": float(eps_z_envelope[z_index]),
        "x_eps_z_m": float(x_m[z_index]),
        "y_eps_z_m": float(y_m[z_index]),
        "critere_eps_z_admissible": EPS_Z_CRITERION,
    }


def _state_mechanics(layers, platform, params, state: str) -> dict[str, Any]:
    grid = params.get("special_grid")
    if not grid:
        raise ValueError("Grille absente : le dommage spatial utilise la grille saisie, sans raffinement séparé.")
    return compute_special_load_strains(
        layers=layers,
        platform=platform,
        wheels=_wheels_for(params, state),
        grid=grid,
        refine=False,
        include_fields=True,
    )


def run_special_damage_payload(
    *,
    layers: list[dict],
    platform: dict | None = None,
    params: dict | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    params = params or {}
    law = build_fatigue_law(params.get("fatigue_special"), layers=layers, platform=platform)
    passages = resolve_cycle(params.get("cycle_special"))
    traffic = _traffic(params)
    mechanical: dict[str, Any] = {}
    fields: dict[str, Any] = {}
    for state in passages:
        outcome = _state_mechanics(layers, platform, params, state)
        mechanical[state] = {
            "label": STATE_LABELS[state],
            "passages_par_rotation": passages[state],
            "eps_t_udef": outcome["eps_t"]["udef"],
            "x_eps_t_m": outcome["eps_t"]["x_m"],
            "y_eps_t_m": outcome["eps_t"]["y_m"],
            "eps_z_udef": outcome["eps_z"]["udef"],
            "x_eps_z_m": outcome["eps_z"]["x_m"],
            "y_eps_z_m": outcome["eps_z"]["y_m"],
            "elapsed_s": outcome["elapsed_s"],
            "n_kernel_calls": outcome["n_kernel_calls"],
        }
        fields[state] = outcome["fields"]
    spatial = damage_from_fields(fields, passages, law, traffic)
    loaded = [mechanical[state]["eps_t_udef"] for state in passages if state in LOADED_STATES]
    empty = [mechanical[state]["eps_t_udef"] for state in passages if state in EMPTY_STATES]
    return {
        "ok": True,
        "engine": "ralab_miner_charge_speciale_v1",
        "kind": "dommage_spatial_charge_speciale",
        "reglementaire": False,
        "message": BANNER,
        "critere_eps_z_admissible": EPS_Z_CRITERION,
        "elapsed_s": round(time.perf_counter() - started, 3),
        "loi": {
            "eps6": law["eps6"],
            "b": law["b"],
            "sn": law["sn"],
            "e10": law["e10"],
            "e_theta": law["e_theta"],
            "kc": law["kc"],
            "kc_source": law["kc_source"],
            "kc_source_detail": law["kc_source_detail"],
            "risque_pct": law["risque_pct"],
            "u": law["u"],
            "u_source": law["u_source"],
            "kr": law["kr"],
            "delta": law["delta"],
            "ks": law["ks"],
            "ks_source": law["ks_source"],
            "ks_table": law["ks_table"],
            "ks_status": law["ks_status"],
            "ks_rule": law["ks_rule"],
            "ks_input": law["ks_input"],
            "ktheta": law["ktheta"],
            "sh": law["sh"],
            "module_pf_mpa": law["module_pf_mpa"],
            "formule": law["formule"],
            "statuts_saisis": (params.get("fatigue_special") or {}).get("statuts") or {},
        },
        "trafic": traffic,
        "cycle": [{"etat": state, "label": STATE_LABELS[state], "passages_par_rotation": passages[state]} for state in passages],
        "etats": mechanical,
        "eps_t_max_charge_udef": _peak_of(loaded),
        "eps_t_max_vide_udef": _peak_of(empty),
        "eps_t_note": "Pic mécanique de chaque état chargé ou vide. Ce n'est pas une somme de maxima.",
        **spatial,
    }


def run_special_fatigue_matrix_payload(
    *,
    layers: list[dict],
    platform: dict | None = None,
    params: dict | None = None,
    gb_cm: list[float] | None = None,
    gnt_cm: list[float] | None = None,
    variants: list[list[float]] | None = None,
) -> dict[str, Any]:
    params = params or {}
    sets = matrix_layer_sets(layers, variants=variants, gb_cm=gb_cm, gnt_cm=gnt_cm)
    law = build_fatigue_law(params.get("fatigue_special"), layers=layers, platform=platform)
    passages = resolve_cycle(params.get("cycle_special"))
    traffic = _traffic(params)
    started = time.perf_counter()
    rows = []
    for label, cloned in sets:
        fields: dict[str, Any] = {}
        peaks: dict[str, dict[str, Any]] = {}
        for state in passages:
            outcome = _state_mechanics(cloned, platform, params, state)
            fields[state] = outcome["fields"]
            peaks[state] = outcome
        spatial = damage_from_fields(fields, passages, law, traffic)
        by_year = {item["annees"]: item for item in spatial["durees"]}
        loaded = [peaks[state]["eps_t"]["udef"] for state in passages if state in LOADED_STATES]
        empty = [peaks[state]["eps_t"]["udef"] for state in passages if state in EMPTY_STATES]
        year_10 = by_year.get(10.0) or by_year.get(10)
        year_20 = by_year.get(20.0) or by_year.get(20)
        bitume = sum(
            float(layer.get("epaisseur") or 0)
            for layer in cloned
            if is_bituminous_layer(layer) and not is_platform_layer(layer)
        )
        rows.append({
            "structure": label,
            "bitume_cm": bitume,
            "n_couches_finies": peaks[next(iter(passages))]["stack"]["n_couches_finies"],
            "H_mm": peaks[next(iter(passages))]["stack"]["H_mm"],
            "eps_t_charge_udef": _peak_of(loaded),
            "eps_t_vide_udef": _peak_of(empty),
            "eps_z_udef": spatial["eps_z_max_udef"],
            "x_eps_z_m": spatial["x_eps_z_m"],
            "y_eps_z_m": spatial["y_eps_z_m"],
            "dmax_10": None if year_10 is None else year_10["dmax_f1"],
            "fmax_10": None if year_10 is None else year_10["fmax"],
            "x_dmax_10_m": None if year_10 is None else year_10["x_m"],
            "y_dmax_10_m": None if year_10 is None else year_10["y_m"],
            "dmax_20": None if year_20 is None else year_20["dmax_f1"],
            "fmax_20": None if year_20 is None else year_20["fmax"],
            "x_dmax_20_m": None if year_20 is None else year_20["x_m"],
            "y_dmax_20_m": None if year_20 is None else year_20["y_m"],
            "critere_eps_z_admissible": EPS_Z_CRITERION,
        })
    return {
        "ok": True,
        "engine": "ralab_miner_charge_speciale_v1",
        "kind": "matrice_dommage_charge_speciale",
        "reglementaire": False,
        "message": BANNER,
        "critere_eps_z_admissible": EPS_Z_CRITERION,
        "elapsed_s": round(time.perf_counter() - started, 3),
        "rows": rows,
    }

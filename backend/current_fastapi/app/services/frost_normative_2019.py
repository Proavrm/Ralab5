"""Chemin gel NF P 98-086:2019.

run_gel_payload l'appelle quand mode_gel vaut numerique_2019.
Sans ce mode, le calcul reste sur propagate_frost.
"""

from __future__ import annotations

from typing import Any

from app.services.frost_initial import normative_initial_temperature
from app.services.frost_materials import D16_SOURCE, normative_family, normative_properties
from app.services.frost_platform_volume import propagate_split_volume
from app.services.frost_postprocess import assess_qpf_precision, atmospheric_index
from app.services.frost_surface import lcpc_setra_surface
from app.services.frost_thermal_solver import ENGINE_VERSION, propagate_frost

SOL_A_BELOW_PLATFORM_M = 40.0
KCR_METROPOLE_HORS_URBAIN = 0.7
IA_OFFSET_C_J = 10.0
PRODUCTION_DT_DAYS = 0.005
PRODUCTION_DZ_FINE_M = 0.005
PRODUCTION_FINE_DEPTH_M = 4.0
INTERFACE_LEGACY = "legacy"
INTERFACE_MIXED = "mixed_material"
_THERMAL_KEYS = ("rho", "w_pct", "lambda_ng", "lambda_g")
_INTERFACE_MODELS = {INTERFACE_LEGACY, INTERFACE_MIXED}


def _missing_thermal(layer: dict) -> list[str]:
    return [key for key in _THERMAL_KEYS if layer.get(key) in (None, "")]


def _grave_without_table(code: str) -> bool:
    token = str(code or "").upper().replace(" ", "")
    return "0/80" in token or token.startswith("GRAVE")


def complete_normative_layer(layer: dict) -> dict[str, Any]:
    """Complète par le tableau D.16. Une saisie complète reste une saisie."""
    out = dict(layer)
    code = str(out.get("materiau") or out.get("code") or "")
    missing = _missing_thermal(out)
    if not missing:
        out["thermal_source"] = "saisie"
        out["thermal_status"] = "mesure_ou_hypothese"
        return out
    if _grave_without_table(code) or normative_family(code) is None:
        raise ValueError(
            f"Aucune ligne du tableau D.16 pour {code or 'cette couche'}. "
            "Les propriétés thermiques ne sont pas inventées."
        )
    for key, value in normative_properties(code).items():
        if out.get(key) in (None, ""):
            out[key] = value
    out["thermal_source"] = D16_SOURCE
    out["thermal_status"] = "normatif"
    return out


def extend_sol_a(layers: list[dict], zpf_m: float) -> list[dict]:
    """Le massif normatif descend d'au moins 40 m sous la plateforme."""
    prepared = [complete_normative_layer(layer) for layer in layers]
    sol_at = None
    for index, layer in enumerate(prepared):
        code = str(layer.get("materiau") or "")
        if normative_family(code) == "SOL_A":
            sol_at = index
            break
    if sol_at is None:
        total = sum(float(layer["epaisseur_m"]) for layer in prepared)
        support = total - float(zpf_m)
        if support + 1e-9 >= SOL_A_BELOW_PLATFORM_M:
            return prepared
        if abs(total - float(zpf_m)) > 1e-4:
            raise ValueError("La couverture thermique ne coïncide pas avec la profondeur de plateforme.")
        prepared.append(complete_normative_layer({"materiau": "SOL_A", "epaisseur_m": SOL_A_BELOW_PLATFORM_M}))
        return prepared
    cover = sum(float(layer["epaisseur_m"]) for layer in prepared[:sol_at])
    below = sum(float(layer["epaisseur_m"]) for layer in prepared[sol_at:])
    under_platform = cover + below - float(zpf_m)
    if under_platform + 1e-9 < SOL_A_BELOW_PLATFORM_M:
        prepared[sol_at]["epaisseur_m"] = (
            float(prepared[sol_at]["epaisseur_m"]) + SOL_A_BELOW_PLATFORM_M - under_platform
        )
    return prepared


def _result_from_split(
    observed: dict,
    *,
    zpf_m: float,
    qpf: float | None,
    quantity: str,
    dt_days: float,
    dz_fine_m: float,
    kcr: float,
    ia_offset: float,
) -> dict[str, Any]:
    """Met le résultat expérimental dans le même contrat que propagate_frost."""
    passage = observed["passage_interface"] if quantity == "interface" else observed["passage_noeud"]
    samples = []
    for row in observed["samples"]:
        platform_quantity = row["q_interface"] if quantity == "interface" else row["q_noeud"]
        samples.append({
            "t_j": row["t_j"],
            "t_request_j": row["t_request_j"],
            "zgel_m": row["zgel_temperature_m"],
            "zgel_enthalpie_m": row["zgel_enthalpie_m"],
            "q_zpf": platform_quantity,
            "q_noeud": row["q_noeud"],
            "q_interface": row["q_interface"],
            "is_c_j": row["is_c_j"],
            "bilan": row["bilan"],
        })
    if passage is None:
        status = "qpf_non_atteint" if qpf is not None else "calculated"
        temps = float(observed["t_final_j"])
        is_out = float(observed["is_final_c_j"])
        zgel = samples[-1]["zgel_m"] if samples else None
        zgel_enthalpie = samples[-1]["zgel_enthalpie_m"] if samples else None
        q_out = (
            observed["q_final_interface"] if quantity == "interface" else observed["q_final_noeud"]
        )
        bilan = samples[-1]["bilan"] if samples else None
    else:
        status = "calculated"
        temps = float(passage["temps_j"])
        is_out = float(passage["is_c_j"])
        zgel = passage["zgel_m"]
        zgel_enthalpie = passage["zgel_enthalpie_m"]
        q_out = None if qpf is None else float(qpf)
        bilan = passage["bilan"]
    return {
        "status": status,
        "engine_version": ENGINE_VERSION,
        "temps_j": temps,
        "zgel_m": zgel,
        "zgel_enthalpie_m": zgel_enthalpie,
        "is_c_j": is_out,
        "ia_c_j": atmospheric_index(is_out, coefficient_a=kcr, coefficient_b=ia_offset),
        "q_zpf": q_out,
        "qpf": qpf,
        "dt_days": dt_days,
        "dz_fine_m": dz_fine_m,
        "z_max_m": float(observed["z_max_m"]),
        "n_nodes": int(observed["n_nodes"]),
        "steps": int(observed["steps"]),
        "curves": [],
        "source_type": "calculated",
        "calculated_by": "RaLab",
        "samples": samples,
        "bilan_energie": bilan,
        "quantity_used": quantity,
    }


def propagate_frost_2019(
    layers: list[dict],
    *,
    zpf_m: float,
    qpf: float | None,
    t_end_days: float = 80.0,
    dt_days: float = PRODUCTION_DT_DAYS,
    dz_fine_m: float = PRODUCTION_DZ_FINE_M,
    audit: bool = False,
    sample_times: tuple[float, ...] | None = None,
    sample_depths: dict[str, float] | None = None,
    kcr: float = KCR_METROPOLE_HORS_URBAIN,
    ia_offset: float = IA_OFFSET_C_J,
    interface_volume_model: str = INTERFACE_LEGACY,
    mesh_offset_m: float = 0.0,
    fine_depth_m: float = PRODUCTION_FINE_DEPTH_M,
    store_curves: bool = True,
) -> dict[str, Any]:
    """Propagation §6.2.2. run_gel_payload l'appelle seulement si le mode numerique_2019 est demandé.

    L'absence de mode conserve propagate_frost. interface_volume_model vaut
    « legacy » par défaut. « mixed_material » assemble les volumes coupés par
    une interface. Le décalage de maille n'est pas un réglage normatif.
    Kcr = 0,7 est le coefficient de la France métropolitaine hors milieu urbain.
    Il n'est pas ajusté à une agglomération. La discrétisation fine s'arrête
    à fine_depth_m, 4 m par défaut, comme le chemin historique.
    """
    if interface_volume_model not in _INTERFACE_MODELS:
        raise ValueError("Modèle de volume d'interface inconnu.")
    if mesh_offset_m < 0.0:
        raise ValueError("Le décalage de maille ne peut pas être négatif.")
    column = extend_sol_a(layers, zpf_m)
    use_split = interface_volume_model == INTERFACE_MIXED or mesh_offset_m > 0.0
    if not use_split:
        result = propagate_frost(
            column,
            zpf_m=float(zpf_m),
            qpf=qpf,
            t_end_days=t_end_days,
            dt_days=dt_days,
            dz_fine_m=dz_fine_m,
            t_initial=lambda depth, zpf=float(zpf_m): normative_initial_temperature(depth, zpf),
            t_surface=lcpc_setra_surface,
            t_base=lambda _t: 14.0,
            coefficient_a=float(kcr),
            coefficient_b=float(ia_offset),
            capacity_model="h1",
            fine_depth_m=float(fine_depth_m),
            audit=audit,
            sample_times=sample_times,
            sample_depths=sample_depths,
            store_curves=store_curves,
        )
    else:
        quantity = "interface" if interface_volume_model == INTERFACE_MIXED else "noeud"
        observed = propagate_split_volume(
            column,
            zpf_m=float(zpf_m),
            t_end_days=t_end_days,
            dt_days=dt_days,
            dz_fine_m=dz_fine_m,
            t_initial=lambda depth, zpf=float(zpf_m): normative_initial_temperature(depth, zpf),
            t_surface=lcpc_setra_surface,
            t_base=lambda _t: 14.0,
            capacity_model="h1",
            sample_times=tuple(sample_times or ()),
            assembly="volume" if interface_volume_model == INTERFACE_MIXED else "historique",
            offset_m=float(mesh_offset_m),
            qpf_target=qpf,
            keep_trace=False,
        )
        result = _result_from_split(
            observed,
            zpf_m=float(zpf_m),
            qpf=qpf,
            quantity=quantity,
            dt_days=dt_days,
            dz_fine_m=dz_fine_m,
            kcr=float(kcr),
            ia_offset=float(ia_offset),
        )
    out = dict(result)
    out["path"] = "nf_p98_086_2019"
    out["solver_id"] = "propagate_frost_2019"
    out["implementation_version"] = str(out.get("engine_version") or "")
    out["scenario"] = "6.2.2"
    out["phase_change_model"] = "enthalpie"
    out["fine_depth_m"] = float(fine_depth_m)
    out["qualification_status"] = "etude"
    out["profile"] = "6.2.2"
    out["capacity_model"] = "h1"
    out["surface_law"] = "équation 18"
    out["kcr"] = float(kcr)
    out["ia_offset"] = float(ia_offset)
    out["interface_volume_model"] = interface_volume_model
    out["mesh_offset_m"] = float(mesh_offset_m)
    out["sol_a_below_platform_m"] = float(out["z_max_m"]) - float(zpf_m)
    out["precision_qpf"] = assess_qpf_precision()
    out["discretisation_production"] = {
        "dt_days": float(dt_days),
        "dz_fine_m": float(dz_fine_m),
        "fine_depth_m": float(fine_depth_m),
        "motif": (
            "Maille fine jusqu'à 4 m sous la surface, puis maille grossière. "
            "Le contrôle déjà réalisé jusqu'à 10 m sous la plateforme n'a pas déplacé Q. "
            "Une maille millimétrique sur les 40 m du domaine n'est pas retenue."
        ),
    }
    return out

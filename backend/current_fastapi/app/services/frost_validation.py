"""Batterie de qualification gel. Les cibles Alizé restent des références externes."""

from __future__ import annotations

from typing import Any

from app.services.frost_materials import LIBRARY_VERSION
from app.services.frost_platform import compute_qpf
from app.services.frost_postprocess import qualify_relative
from app.services.frost_thermal_solver import ENGINE_VERSION, propagate_frost

_SOL = {"materiau": "SOL_A", "epaisseur_m": 40.0}


def _with_sol(top: list[dict]) -> list[dict]:
    return [*top, dict(_SOL)]


REFERENCES: dict[str, dict[str, Any]] = {
    "ATHENZA_9_GB4": {
        "ia": 89.7, "temps_j": None, "zgel_m": None, "qpf": 5.00, "replay": True,
        "zpf_m": 0.150,
        "layers": _with_sol([
            {"materiau": "BBSG", "epaisseur_m": 0.060},
            {"materiau": "GB4", "epaisseur_m": 0.090},
        ]),
        "platform": {"an": 12.0, "hn_m": 0.500, "qg": 0.0, "qm": 0.0, "qpf": 5.00},
    },
    "ATHENZA_10_GB4": {
        "ia": 92.8, "temps_j": None, "zgel_m": None, "qpf": 5.00, "replay": True,
        "zpf_m": 0.160,
        "layers": _with_sol([
            {"materiau": "BBSG", "epaisseur_m": 0.060},
            {"materiau": "GB4", "epaisseur_m": 0.100},
        ]),
        "platform": {"an": 12.0, "hn_m": 0.500, "qg": 0.0, "qm": 0.0, "qpf": 5.00},
    },
    "A75_GB5": {
        "ia": 225.9, "temps_j": None, "zgel_m": None, "qpf": 9.7, "replay": True,
        "zpf_m": 0.140,
        "layers": _with_sol([
            {"materiau": "BB", "epaisseur_m": 0.070},
            {"materiau": "GB", "epaisseur_m": 0.070},
        ]),
        "platform": {"qpf": 9.7},
    },
    "A75_MARCHE": {
        "ia": 267.3, "temps_j": None, "zgel_m": None, "qpf": 8.5, "replay": True,
        "zpf_m": 0.280,
        "layers": _with_sol([
            {"materiau": "BB", "epaisseur_m": 0.050},
            {"materiau": "GNT", "epaisseur_m": 0.230},
        ]),
        "platform": {"qpf": 8.5},
    },
    "A75_OPTIMISEE": {
        "ia": 349.0, "temps_j": None, "zgel_m": None, "qpf": 10.9, "replay": True,
        "zpf_m": 0.250,
        "layers": _with_sol([
            {"materiau": "BB", "epaisseur_m": 0.070},
            {"materiau": "GNT", "epaisseur_m": 0.180},
        ]),
        "platform": {"qpf": 10.9},
    },
    "MANUEL_ALIZE": {
        "ia": 377.2, "temps_j": None, "zgel_m": None, "qpf": 5.37, "replay": True,
        "zpf_m": 0.710,
        "layers": _with_sol([
            {"materiau": "BB", "epaisseur_m": 0.070},
            {"materiau": "GB", "epaisseur_m": 0.110},
            {"materiau": "GC", "epaisseur_m": 0.180},
            {"materiau": "GNT", "epaisseur_m": 0.350},
        ]),
        "platform": {"qng": 2.24, "qg": 2.68, "qm": 0.45, "qpf": 5.37},
    },
    "COMBRONDE_CHAUSSEE_PL": {
        "ia": 152.325, "temps_j": 21.4626, "zgel_m": 0.485457, "qpf": 6.34, "replay": True,
        "zpf_m": 0.210,
        "layers": [
            {"materiau": "BB", "epaisseur_m": 0.060},
            {"materiau": "GNT", "epaisseur_m": 0.150},
            {
                "materiau": "PF",
                "epaisseur_m": 40.0,
                "rho": 1300.0,
                "w_pct": 32.0,
                "lambda_ng": 1.10,
                "lambda_g": 1.80,
            },
        ],
        "platform": {"an": 12.0, "hn_m": 0.40, "qg": 2.50, "qm": 0.0, "qpf": 6.34},
    },
    "VENISSIEUX": {
        "ia": 166.587, "temps_j": None, "zgel_m": None, "qpf": None, "replay": False,
        "status": "REFERENCE_PARTIELLE_NON_REJOUABLE",
        "reason": "Structure absente. Contrôle historique 166.317 °C.j (−0,16 %). Non rejouable.",
    },
}

for _name, _gb, _zpf, _hn, _qpf, _temps, _zgel, _ia in (
    ("BHNS_NE0", (0.080,), 0.140, 0.60, 6.171, 16.43, 0.41, 117.07),
    ("BHNS_NE1", (0.110,), 0.170, 0.56, 5.702, 16.40, 0.42, 116.83),
    ("BHNS_NE2", (0.120,), 0.180, 0.55, 5.585, 16.49, 0.42, 117.45),
    ("BHNS_NE3", (0.130,), 0.190, 0.53, 5.350, 16.15, 0.42, 115.09),
    ("BHNS_NE4", (0.140,), 0.200, 0.52, 5.234, 16.20, 0.43, 115.48),
    ("BHNS_NE5", (0.150,), 0.210, 0.51, 5.117, 16.30, 0.43, 116.14),
    ("BHNS_NE6", (0.080, 0.080), 0.220, 0.50, 5.000, 16.34, 0.44, 116.46),
    ("BHNS_NE7", (0.080, 0.090), 0.230, 0.49, 4.883, 16.37, 0.44, 116.65),
):
    REFERENCES[_name] = {
        "ia": _ia, "temps_j": _temps, "zgel_m": _zgel, "qpf": _qpf, "replay": True,
        "zpf_m": _zpf,
        "layers": [
            {"materiau": "BB", "epaisseur_m": 0.060},
            *({"materiau": "GB", "epaisseur_m": thickness} for thickness in _gb),
            {"materiau": "SOL_A", "epaisseur_m": 40.0},
        ],
        "platform": {"an": 12.0, "hn_m": _hn, "qg": 0.0, "qm": 0.0, "qpf": _qpf},
    }


def replay_case(name: str, **solver_kwargs) -> dict[str, Any]:
    case = REFERENCES[name]
    if not case.get("replay"):
        return {
            "cas": name,
            "status": case.get("status") or "DONNEES_INSUFFISANTES",
            "reason": case.get("reason"),
            "ia_ref": case.get("ia"),
            "ia": None,
            "delta_ia_pct": None,
            "temps_ref": case.get("temps_j"),
            "temps_j": None,
            "delta_temps_pct": None,
            "zgel_ref": case.get("zgel_m"),
            "zgel_m": None,
            "delta_zgel_m": None,
        }
    platform = case.get("platform") or {}
    qpf_trace = None
    if platform.get("an") is not None and platform.get("hn_m") is not None:
        qpf_trace = compute_qpf(
            an=platform["an"], hn_m=platform["hn_m"],
            qg=platform.get("qg", 0.0), qm=platform.get("qm", 0.0), qpf=platform.get("qpf"),
        )
    result = propagate_frost(
        case["layers"], zpf_m=case["zpf_m"], qpf=float(case["qpf"]),
        t_end_days=solver_kwargs.pop("t_end_days", 70.0),
        **solver_kwargs,
    )
    calculated = result["status"] == "calculated"
    ia_val = result["ia_c_j"] if calculated else None
    temps_val = result["temps_j"] if calculated else None
    zgel_val = result["zgel_m"] if calculated else None
    ia_q = qualify_relative(ia_val, case.get("ia"), kind="ia")
    temps_q = qualify_relative(temps_val, case.get("temps_j"), kind="temps")
    zgel_q = qualify_relative(zgel_val, case.get("zgel_m"), kind="zgel")
    return {
        "cas": name,
        "status": ia_q["status"] if calculated else result["status"],
        "ia_ref": case.get("ia"),
        "ia": ia_val,
        "delta_ia_pct": None if ia_q["delta_rel"] is None else 100.0 * ia_q["delta_rel"],
        "temps_ref": case.get("temps_j"),
        "temps_j": temps_val,
        "delta_temps_pct": None if temps_q["delta_rel"] is None else 100.0 * temps_q["delta_rel"],
        "temps_status": temps_q["status"],
        "zgel_ref": case.get("zgel_m"),
        "zgel_m": zgel_val,
        "delta_zgel_m": zgel_q["delta_abs"],
        "zgel_status": zgel_q["status"],
        "qpf": case["qpf"],
        "qpf_trace": qpf_trace,
        "engine_version": ENGINE_VERSION,
        "library_version": LIBRARY_VERSION,
        "solver_status": result["status"],
        "source_type": "calculated",
    }


def _cell(value: float | None, digits: int) -> str:
    if value is None:
        return "N/A"
    return f"{value:.{digits}f}"


def format_qualification_matrix(rows: list[dict[str, Any]]) -> str:
    header = (
        f"{'Cas':<24} {'Ia ref':>8} {'Ia RaLab':>9} {'dIA %':>8} "
        f"{'t ref':>8} {'t RaLab':>8} {'Z ref':>8} {'Z RaLab':>8} {'Statut'}"
    )
    lines = [header]
    for row in rows:
        if row["cas"] == "VENISSIEUX":
            continue
        lines.append(
            f"{row['cas']:<24} {_cell(row.get('ia_ref'), 3):>8} {_cell(row.get('ia'), 2):>9} "
            f"{_cell(row.get('delta_ia_pct'), 2):>8} {_cell(row.get('temps_ref'), 2):>8} "
            f"{_cell(row.get('temps_j'), 2):>8} {_cell(row.get('zgel_ref'), 3):>8} "
            f"{_cell(row.get('zgel_m'), 3):>8} {row.get('status')}"
        )
    lines.append("VENISSIEUX : REFERENCE_PARTIELLE_NON_REJOUABLE (IA Alize 166.587, structure absente)")
    return "\n".join(lines)


def qualification_rows(**solver_kwargs) -> list[dict[str, Any]]:
    return [replay_case(name, **solver_kwargs) for name in REFERENCES]


def compare_case_2019(name: str, **solver_kwargs) -> dict[str, Any]:
    """Compare un cas du dépôt au scénario 2019. Le solveur historique n'est pas la référence."""
    from app.services.frost_normative_2019 import propagate_frost_2019

    case = REFERENCES[name]
    structure = [
        {"materiau": layer.get("materiau"), "epaisseur_m": layer.get("epaisseur_m")}
        for layer in (case.get("layers") or [])
    ]
    platform = case.get("platform") or {}
    base = {
        "cas": name,
        "structure": structure,
        "hypotheses": {
            "zpf_m": case.get("zpf_m"),
            "qpf": case.get("qpf"),
            "an": platform.get("an"),
            "hn_m": platform.get("hn_m"),
            "qg": platform.get("qg"),
            "qm": platform.get("qm"),
        },
        "qpf": case.get("qpf"),
        "ia_alize": case.get("ia"),
        "ia_ralab_2019": None,
        "ecart_absolu": None,
        "ecart_relatif": None,
        "scenario": "6.2.2",
        "solver_id": "propagate_frost_2019",
    }
    missing = []
    if not case.get("replay"):
        missing.append(case.get("reason") or "cas non rejouable")
    if not case.get("layers") or case.get("zpf_m") in (None, ""):
        missing.append("structure ou profondeur de plateforme absente")
    if case.get("qpf") in (None, ""):
        missing.append("QPF absent")
    if platform.get("an") is None or platform.get("hn_m") is None:
        missing.append("décomposition An, hn, Qg, Qm absente : QPF est utilisé tel qu'il est stocké")
    if missing and (not case.get("replay") or not case.get("layers") or case.get("qpf") in (None, "")):
        base["statut"] = "DONNEES_INSUFFISANTES"
        base["analyse"] = " ".join(missing)
        return base
    solved = propagate_frost_2019(
        case["layers"],
        zpf_m=float(case["zpf_m"]),
        qpf=float(case["qpf"]),
        t_end_days=solver_kwargs.pop("t_end_days", 80.0),
        store_curves=False,
        **solver_kwargs,
    )
    ia = solved.get("ia_c_j") if solved.get("status") == "calculated" else None
    ref = case.get("ia")
    delta = None if ia is None or ref is None else float(ia) - float(ref)
    relative = None if delta is None or not ref else delta / float(ref)
    base.update({
        "statut": "COMPARE" if ia is not None else solved.get("status"),
        "ia_ralab_2019": ia,
        "ecart_absolu": delta,
        "ecart_relatif": relative,
        "temps_j": solved.get("temps_j"),
        "zgel_m": solved.get("zgel_m"),
        "limites": missing,
        "analyse": (
            "Écart entre l'IA stockée comme cible Alizé et l'IA du scénario 2019 sur la structure et le QPF du dépôt. "
            "Le solveur historique n'est pas utilisé. Le dossier ne contient pas le fichier de calcul Alizé ni son profil initial."
        ),
    })
    return base


def comparison_2019_rows(**solver_kwargs) -> list[dict[str, Any]]:
    return [compare_case_2019(name, **solver_kwargs) for name in REFERENCES]

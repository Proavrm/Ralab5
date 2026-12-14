"""2026-RA-078 — lecture au gel des quatre structures de 68 cm.

Le moteur n'est pas modifié. Le calcul 144 n'est pas rouvert. Les valeurs
thermiques absentes du tableau D.16 ne sont pas présentées comme mesurées.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

backend = Path(sys.executable).resolve().parents[2]
if backend.name != "current_fastapi":
    raise SystemExit(f"Interpreteur inattendu: {sys.executable}")
sys.path.insert(0, str(backend))
os.chdir(backend)

from app.services.alize_gel import (
    compute_ia_simplifiee,
    compute_qng,
    infer_thermal_layers,
    run_gel_payload,
)
from app.services.frost_index_fd_p98_087 import bibliotheque_vide
from app.services.frost_materials import normative_properties
from app.services.traced_value import traced

OUT = Path(r"C:\Users\marco\AppData\Local\Temp\ralab_2026_ra_078")
PREVIOUS = OUT / "bbdr_reservoir_gnt_2026_ra_078.json"
GRAIN_DENSITY = 2650.0
POROSITY = 0.30
IR_HRNE = 115.0
IR_HE = 250.0
IR_SOURCE = (
    "NF P 98-086:2019 tableau B.9, station Vichy, département 03, "
    "période 1951-1997. Ce n'est pas l'indice contractuel de Riom."
)
AN_SOURCE = (
    "NF P 98-086:2019 tableau C.9, matériaux non traités granulaires, An = 12. "
    "Il ne s'applique que si une couche non gélive existe."
)
HN_SOURCE = "Aucune couche non gélive de PST ni de forme. hn = 0. La forme complémentaire du RST reste à 0 cm."
QG_INDICATIVE = (
    "NF P 98-086:2019 tableau C.5, (C1)A3 sans essai de gonflement : classe indicative SGp, "
    "p = 0,4 mm/(°C.h)^0,5. Équation 13, configuration b : Qg = 1/p = 2,5. Ce n'est pas une mesure."
)
QG_CONSERVATIVE = (
    "Scénario conservateur, non mesuré : classe SGt, p > 1, équation 13, Qg = 0. "
    "Le tableau C.5 classe pourtant l'A3 en SGp."
)
QM_SOURCE = "NF P 98-086:2019 §6.2.1.5 : épaisseur de couches liées 4 cm, inférieure ou égale à 20 cm, QM = 0."
BB_SOURCE = (
    "Le tableau D.16 et le tableau H.2 n'ont pas de ligne BBDr. "
    "Les valeurs sont celles de la ligne BB, assimilation signalée, pas une mesure Hydrovia."
)
GNT_SOURCE = (
    "NF P 98-086:2019 tableau D.16 et tableau H.2, ligne GNT. "
    "Le 0/20 perméable n'a pas de ligne propre. Ce n'est pas une teneur en eau mesurée."
)
RESERVOIR_SOURCE = (
    "Le matériau réservoir est absent du tableau D.16. "
    "La ligne GNT est une hypothèse documentée de calcul, pas une identification du réservoir."
)

STRUCTURES = (
    {"code": "V0", "gnt_cm": 24.0, "reservoir_cm": 40.0},
    {"code": "V1", "gnt_cm": 29.0, "reservoir_cm": 35.0},
    {"code": "V2", "gnt_cm": 34.0, "reservoir_cm": 30.0},
    {"code": "V3", "gnt_cm": 39.0, "reservoir_cm": 25.0},
)


def mechanical_rows() -> dict[str, dict]:
    payload = json.loads(PREVIOUS.read_text(encoding="utf-8"))
    found = {}
    for row in payload["lignes"]:
        if row["total_cm"] != 68.0:
            continue
        found[row["reservoir_cm"]] = {
            "epsZ_sol": row["epsZ_sol"],
            "cam_0_5": row["lectures"]["CAM 0,5"]["taux_sol_pct"],
            "cam_1_0": row["lectures"]["CAM 1,0"]["taux_sol_pct"],
            "volume_geometrique_m3": row["volume_geometrique_reservoir_m3"],
            "volume_stockage_30pct_m3": row["volume_stockage_porosite_documentaire_30pct_m3"],
        }
    return found


def saturated_reservoir() -> dict[str, float]:
    dry_density = GRAIN_DENSITY * (1.0 - POROSITY)
    water = POROSITY * 1000.0 / dry_density * 100.0
    return {"rho": round(dry_density, 1), "w_pct": round(water, 2)}


def thermal_keys(props: dict) -> dict:
    """Le moteur 1D lit rho_d, lambda_u et lambda_f. Les deux écritures sont conservées."""
    return {
        "rho": props["rho"],
        "rho_d": props["rho"],
        "w_pct": props["w_pct"],
        "lambda_ng": props["lambda_ng"],
        "lambda_g": props["lambda_g"],
        "lambda_u": props["lambda_ng"],
        "lambda_f": props["lambda_g"],
    }


def pavement(gnt_cm: float, reservoir_cm: float, *, reservoir_thermal: str, assign_reservoir: bool) -> list[dict]:
    gnt = normative_properties("GNT")
    bb = normative_properties("BB")
    layers = [
        {
            "materiau": "BBDr",
            "epaisseur_m": 0.04,
            **thermal_keys(bb),
            "a": 0.8,
            "b": 6.0,
            "source_reference": BB_SOURCE,
        },
        {
            "materiau": "GNT permeable 0/20",
            "epaisseur_m": gnt_cm / 100.0,
            **thermal_keys(gnt),
            "a": 0.8,
            "b": 10.0,
            "source_reference": GNT_SOURCE,
        },
    ]
    reservoir = {
        "materiau": "Materiau reservoir",
        "epaisseur_m": reservoir_cm / 100.0,
        "source_reference": RESERVOIR_SOURCE,
    }
    if assign_reservoir:
        reservoir.update({**thermal_keys(gnt), "a": 0.8, "b": 10.0})
        if reservoir_thermal == "saturation_documentaire":
            wet = saturated_reservoir()
            reservoir["rho"] = wet["rho"]
            reservoir["rho_d"] = wet["rho"]
            reservoir["w_pct"] = wet["w_pct"]
            reservoir["source_reference"] = (
                "Porosité documentaire G5 de 30 % et masse volumique des grains "
                "2 650 kg/m³, hypothèse non mesurée. Conductivités empruntées à la ligne GNT du tableau D.16."
            )
    layers.append(reservoir)
    return layers


def gel_inputs(*, qg: float, qg_source: str, hn_m: float, mode: str, layers: list[dict], sol_a: bool) -> dict:
    return {
        "ir": traced(IR_HRNE, "°C.j", source_type="document", status="document", source_reference=IR_SOURCE),
        "an": traced(12.0, "(°C.j)^0.5 / m", source_type="normative", status="normative", source_reference=AN_SOURCE),
        "hn_m": traced(hn_m, "m", source_type="project_reference", status="project_reference", source_reference=HN_SOURCE),
        "qg": traced(qg, "(°C.j)^0.5", source_type="assumed", status="to_confirm", source_reference=qg_source),
        "qm": traced(0.0, "(°C.j)^0.5", source_type="normative", status="normative", source_reference=QM_SOURCE),
        "mode_gel": mode,
        "thermal_layers_mode": "user_input",
        "thermal_layers": layers,
        "sol_a_assumed": sol_a,
    }


def reading(result: dict) -> dict:
    results = result.get("results") or {}
    simple = results.get("simplifie") or {}
    one_d = results.get("alize_1d") or results.get("IA_alize") or {}
    if isinstance(one_d, dict) and "status" in one_d:
        solver = one_d
        ia_1d = None if not isinstance(one_d.get("IA"), dict) else one_d["IA"].get("value")
    else:
        solver = {}
        ia_1d = None
    ia = None if not isinstance(simple.get("IA"), dict) else simple["IA"].get("value")
    qpf = None if not isinstance(results.get("QPF"), dict) else results["QPF"].get("value")
    qng = None if not isinstance(results.get("Qng"), dict) else results["Qng"].get("value")

    def margin(index: float | None, reference: float) -> float | None:
        if index is None:
            return None
        return round(index - reference, 2)

    return {
        "ok": result.get("ok"),
        "warnings": result.get("warnings") or [],
        "Qng": qng,
        "QPF": qpf,
        "IA_h9": None if ia is None else round(ia, 2),
        "marge_h9_hrne": margin(ia, IR_HRNE),
        "avis_h9_hrne": None if ia is None else ("FAVORABLE" if ia >= IR_HRNE else "DEFAVORABLE"),
        "marge_h9_he": margin(ia, IR_HE),
        "avis_h9_he": None if ia is None else ("FAVORABLE" if ia >= IR_HE else "DEFAVORABLE"),
        "h_m": None if not isinstance(simple.get("h_m"), dict) else simple["h_m"].get("value"),
        "couches_h9": (simple.get("IA") or {}).get("details", {}).get("couches"),
        "solveur_1d": solver.get("status"),
        "motif_1d": solver.get("reason"),
        "IA_1d": None if ia_1d is None else round(float(ia_1d), 2),
        "marge_1d_hrne": margin(None if ia_1d is None else float(ia_1d), IR_HRNE),
        "zgel_m": solver.get("zgel_m"),
    }


def smallest_cover(layers: list[dict], qg: float, qg_source: str) -> dict | None:
    """Plus petite couverture non gélive, par pas de 5 cm, dont l'IA H.9 atteint l'HRNE."""
    for step in range(0, 21):
        hn_m = step * 0.05
        outcome = run_gel_payload(
            gel_inputs(qg=qg, qg_source=qg_source, hn_m=hn_m, mode="simplifie_h9", layers=layers, sol_a=False),
            layers=[],
        )
        current = reading(outcome)
        if current["avis_h9_hrne"] == "FAVORABLE":
            qng = compute_qng(an=12.0, hn_m=hn_m)
            return {"hn_m": hn_m, "Qng": qng["value"], **current}
    return None


def main() -> None:
    mechanics = mechanical_rows()
    wet = saturated_reservoir()
    sample = [
        {"materiau": "BBDr", "epaisseur": 4, "fonction": "Roulement"},
        {"materiau": "GNT permeable 0/20", "epaisseur": 24, "fonction": "Base", "famille": "gnt"},
        {"materiau": "Materiau reservoir", "epaisseur": 40, "fonction": "Fondation", "famille": "drainant"},
    ]
    inferred = [
        {
            "materiau": row.get("materiau"),
            "epaisseur_m": None if not isinstance(row.get("epaisseur_m"), dict) else row["epaisseur_m"].get("value"),
            "g9_unknown": bool(row.get("g9_unknown")),
            "ab": [row.get("a"), row.get("b")] if "a" in row else None,
        }
        for row in infer_thermal_layers(sample, include_sol_a=False, catalogue="d16")
    ]
    rows = []
    covers = {}
    for structure in STRUCTURES:
        code = structure["code"]
        unknown = pavement(structure["gnt_cm"], structure["reservoir_cm"], reservoir_thermal="sec", assign_reservoir=False)
        borrowed = pavement(structure["gnt_cm"], structure["reservoir_cm"], reservoir_thermal="sec", assign_reservoir=True)
        saturated = pavement(
            structure["gnt_cm"], structure["reservoir_cm"],
            reservoir_thermal="saturation_documentaire", assign_reservoir=True,
        )
        cases = {
            "h9_reservoir_ignore": run_gel_payload(
                gel_inputs(qg=2.5, qg_source=QG_INDICATIVE, hn_m=0.0, mode="simplifie_h9", layers=unknown, sol_a=False),
                layers=[],
            ),
            "h9_ligne_gnt": run_gel_payload(
                gel_inputs(qg=2.5, qg_source=QG_INDICATIVE, hn_m=0.0, mode="simplifie_h9", layers=borrowed, sol_a=False),
                layers=[],
            ),
            "h9_conservateur": run_gel_payload(
                gel_inputs(qg=0.0, qg_source=QG_CONSERVATIVE, hn_m=0.0, mode="simplifie_h9", layers=borrowed, sol_a=False),
                layers=[],
            ),
        }
        if code in {"V0", "V3"}:
            for label, thermal in (("1d_gnt", borrowed), ("1d_sature", saturated)):
                started = time.perf_counter()
                cases[label] = run_gel_payload(
                    gel_inputs(
                        qg=2.5, qg_source=QG_INDICATIVE, hn_m=0.0,
                        mode="numerique_2019", layers=thermal, sol_a=True,
                    ),
                    layers=[],
                )
                cases[label]["_elapsed_s"] = round(time.perf_counter() - started, 1)
        if code == "V0":
            covers = {
                "indicative_reservoir_ignore": smallest_cover(unknown, 2.5, QG_INDICATIVE),
                "indicative_ligne_gnt": smallest_cover(borrowed, 2.5, QG_INDICATIVE),
                "conservateur_ligne_gnt": smallest_cover(borrowed, 0.0, QG_CONSERVATIVE),
            }
        rows.append({
            "code": code,
            "gnt_cm": structure["gnt_cm"],
            "reservoir_cm": structure["reservoir_cm"],
            "mecanique": mechanics[structure["reservoir_cm"]],
            "lectures": {name: reading(outcome) for name, outcome in cases.items()},
            "durees_1d_s": {name: outcome.get("_elapsed_s") for name, outcome in cases.items() if "_elapsed_s" in outcome},
        })
    payload = {
        "bibliotheque_fd_p98_087": bibliotheque_vide(),
        "indice": {
            "station_tableau_B9": "Vichy",
            "departement": "03",
            "periode": "1951-1997",
            "HRNE": IR_HRNE,
            "HE": IR_HE,
            "source": IR_SOURCE,
            "station_synoptique": "Vichy-Charmeil, indicatif Météo-France 03060001, altitude 249 m",
            "station_locale_citee": "GANNAT, altitude 347 m, existante depuis 1949 ; série d'indice non recalculée",
        },
        "sol": {
            "classe_gtr": "A3m, VBS 6,7, IPI 5,2 à 5,5",
            "classe_indicative": "SGp, p = 0,4, tableau C.5, pas un essai de gonflement",
            "qg_indicatif": 2.5,
            "scenario_conservateur": "SGt, Qg = 0, non mesuré",
            "hn_m": 0.0,
            "an_si_couche_non_gelive": 12.0,
            "qm": 0.0,
        },
        "hypothese_saturation_reservoir": wet,
        "assimilation_automatique_v0": inferred,
        "couverture_complementaire_h9": covers,
        "structures": rows,
    }
    (OUT / "bbdr_gel_2026_ra_078.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print("FD", payload["bibliotheque_fd_p98_087"])
    print("SAT", wet)
    print("ASSIM", json.dumps(inferred, ensure_ascii=False))
    print("COVERS", json.dumps(covers, ensure_ascii=False))
    for row in rows:
        print(row["code"], row["gnt_cm"], row["reservoir_cm"], row["mecanique"]["cam_0_5"], row["mecanique"]["volume_stockage_30pct_m3"])
        for name, item in row["lectures"].items():
            print(
                " ", name,
                "IA", item["IA_h9"], "marge", item["marge_h9_hrne"], item["avis_h9_hrne"],
                "1D", item["solveur_1d"], item["IA_1d"], item["marge_1d_hrne"],
                "h", item["h_m"],
            )


if __name__ == "__main__":
    main()

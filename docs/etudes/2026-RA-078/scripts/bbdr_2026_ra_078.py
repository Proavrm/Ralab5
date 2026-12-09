"""2026-RA-078 — grille BBDr. N'écrit ni le moteur, ni les fiches 138 à 143.

Le module 3 000 MPa est la valeur indiquée au tableau D.10. Il n'est pas dans
le jeu normatif codé de RaLab5 et n'est lié à aucune formulation.
Le coefficient de Poisson 0,35 est une hypothèse de calcul.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path

backend = Path(sys.executable).resolve().parents[2]
if backend.name != "current_fastapi":
    raise SystemExit(f"Interpreteur inattendu: {sys.executable}")
sys.path.insert(0, str(backend))
os.chdir(backend)
for line in (backend / ".env.postgres").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
os.environ["RALAB_DB_ENGINE"] = "postgres"
os.environ["RALAB_DB_PURPOSE"] = "development"
os.environ["RALAB_ALLOW_DEV_DATABASE"] = "1"

from app.services.alize_familles import classify_structure, evaluate_vertical_criteria
from app.services.alize_gel import run_gel_payload
from app.services.alize_material_catalog import NORMATIVE_BITUMINOUS_2019
from app.services.alize_mecanique import run_mecanique_payload
from app.services.alize_reglementaire import (
    compute_eps_z_adm,
    compute_ne,
    compute_npl,
    fatigue_check_status,
    is_bituminous_layer,
    is_unbound_layer,
)
from app.services.alize_sensibilite import avis_taux
from app.services.frost_materials import normative_properties

OUT = Path(r"C:\Users\marco\AppData\Local\Temp\ralab_2026_ra_078")
AREA = 2660.0
NU = 0.35
BB_E = 3000.0
BB_H = 6.0
RES_H = 40.0
SOILS = (10.0, 15.0, 20.0, 30.0)
RES_E = (50.0, 75.0, 100.0, 150.0, 200.0)
BASE_E = (100.0, 150.0, 200.0, 300.0)
VARIANTS = (("D1", 0.0), ("D2", 5.0), ("D3", 10.0), ("D4", 15.0), ("D5", 20.0), ("D6", 24.0))
PARAMS = {"charge_type": "jumelage_fr"}
NPL = compute_npl(mja_pl=5, croissance_pct=0, duree_ans=20)
TRAFFIC = {
    "CAM 0,5": compute_ne(npl=NPL, cam=0.5),
    "CAM 1,0": compute_ne(npl=NPL, cam=1.0),
    "N 43200": 43200.0,
}
ADMISSIBLE = {name: compute_eps_z_adm(ne=ne) for name, ne in TRAFFIC.items()}


def platform(soil: float) -> dict:
    return {
        "poisson": NU,
        "commentaire": "Module de sol paramétrique. Ce n'est pas une classe de plate-forme.",
        "arase": {"E": soil, "module": soil, "module_source": "explicit"},
    }


def couche(ordre: int, fonction: str, materiau: str, famille: str, h: float, e: float, interface: str) -> dict:
    return {
        "ordre": ordre,
        "fonction": fonction,
        "fonction_structurale": "roulement" if fonction == "Roulement" else "",
        "materiau": materiau,
        "famille": famille,
        "epaisseur": h,
        "unite": "cm",
        "module": e,
        "poisson": NU,
        "interface_inf": interface,
    }


def structure(h_base: float, e_base: float | None, e_res: float, *, bb_interface: str, h_res: float = RES_H, h_forme: float = 0.0, e_forme: float = 200.0) -> list[dict]:
    layers = [
        couche(1, "Roulement", "BBDr", "bitumineux", BB_H, BB_E, bb_interface),
    ]
    ordre = 2
    if h_base > 0:
        layers.append(couche(ordre, "Base", "Base granulaire permeable", "drainant", h_base, e_base, "collé"))
        ordre += 1
    layers.append(couche(ordre, "Fondation", "Materiau reservoir", "drainant", h_res, e_res, "collé"))
    ordre += 1
    if h_forme > 0:
        layers.append(couche(ordre, "Forme", "Couche de forme granulaire", "granulaire", h_forme, e_forme, "collé"))
    return layers


def peak(points: list[dict], role: str):
    rows = [point for point in points if point.get("role") == role]
    if not rows:
        return None
    return max(rows, key=lambda point: float(point.get("valeur_udef") or 0))


def run_case(layers: list[dict], soil: float) -> dict:
    outcome = run_mecanique_payload(layers=layers, platform=platform(soil), params=PARAMS, criteria=[], results={})
    if not outcome.get("ok"):
        return {"ok": False, "warnings": outcome.get("warnings") or []}
    results = outcome["results"]
    points = (results.get("mecanique_report") or {}).get("points_calcul") or []
    vertical = evaluate_vertical_criteria(layers=layers, points=points, ne=TRAFFIC["CAM 0,5"])
    soil_strain = results.get("epsZ_calc")
    rates = {}
    for name, adm in ADMISSIBLE.items():
        admissible = float(adm["valeur_admissible"])
        rate = None if soil_strain in (None, "") else round(100.0 * float(soil_strain) / admissible, 2)
        rates[name] = {
            "ne": TRAFFIC[name],
            "admissible": round(admissible, 3),
            "equation": adm["details"]["equation"],
            "taux_sol_pct": rate,
            "avis_elastique": None if rate is None else avis_taux(rate),
        }
    platform_point = peak(points, "surface_plateforme")
    soil_point = peak(points, "sommet_plateforme")
    return {
        "ok": True,
        "epsZ_sol": soil_strain,
        "epsT_bbdr": results.get("epsT_calc"),
        "epsZ_surface_forme": None if platform_point is None else platform_point.get("valeur_udef"),
        "epsZ_point_sol": None if soil_point is None else soil_point.get("valeur_udef"),
        "famille": (vertical.get("famille") or {}).get("famille"),
        "niveau_plateforme_moteur": (vertical.get("plateforme") or {}).get("niveau"),
        "critere_plateforme_moteur": (vertical.get("plateforme") or {}).get("valeur_udef"),
        "avis_plateforme_moteur": (vertical.get("plateforme") or {}).get("avis"),
        "gnt_requis": (vertical.get("gnt") or {}).get("requis"),
        "warnings": outcome.get("warnings") or [],
        "lectures": rates,
        "non_lie": [is_unbound_layer(layer) for layer in layers],
    }


def compact(row: dict) -> dict:
    kept = dict(row)
    kept.pop("warnings", None)
    return kept


rows = []
for code, h_base in VARIANTS:
    bases = (None,) if h_base == 0 else BASE_E
    for soil in SOILS:
        for e_res in RES_E:
            for e_base in bases:
                result = run_case(structure(h_base, e_base, e_res, bb_interface="semi-collé"), soil)
                rows.append({
                    "grille": "principale",
                    "variante": code,
                    "bbdr_cm": BB_H,
                    "base_cm": h_base,
                    "reservoir_cm": RES_H,
                    "forme_cm": 0,
                    "total_cm": BB_H + h_base + RES_H,
                    "e_sol": soil,
                    "e_reservoir": e_res,
                    "e_base": e_base,
                    "interface_bbdr": "semi-collé",
                    **compact(result),
                })

interface_rows = []
for code, h_base in (("D1", 0.0), ("D6", 24.0)):
    for e_res in (50.0, 200.0):
        for iface in ("collé", "semi-collé", "glissant"):
            e_base = None if h_base == 0 else 200.0
            result = run_case(structure(h_base, e_base, e_res, bb_interface=iface), 10.0)
            interface_rows.append({
                "variante": code,
                "e_sol": 10.0,
                "e_reservoir": e_res,
                "e_base": e_base,
                "interface_bbdr": iface,
                "epsZ_sol": result.get("epsZ_sol"),
                "epsT_bbdr": result.get("epsT_bbdr"),
                "taux_cam05": (result.get("lectures") or {}).get("CAM 0,5", {}).get("taux_sol_pct"),
                "warnings": result.get("warnings") or [],
            })

sensitivity = []
for code, h_base in (("D1", 0.0), ("D3", 10.0), ("D6", 24.0)):
    for soil in (10.0, 20.0):
        for e_res in (50.0, 100.0, 200.0):
            e_base = None if h_base == 0 else 150.0
            result = run_case(
                structure(h_base, e_base, e_res, bb_interface="semi-collé", h_res=35.0),
                soil,
            )
            sensitivity.append({
                "variante": code,
                "reservoir_cm": 35.0,
                "base_cm": h_base,
                "e_sol": soil,
                "e_reservoir": e_res,
                "e_base": e_base,
                "epsZ_sol": result.get("epsZ_sol"),
                "taux_cam05": (result.get("lectures") or {}).get("CAM 0,5", {}).get("taux_sol_pct"),
                "avis": (result.get("lectures") or {}).get("CAM 0,5", {}).get("avis_elastique"),
            })

failing = [
    row for row in rows
    if row.get("ok") and (row["lectures"]["CAM 0,5"]["taux_sol_pct"] or 999) > 100.05
]
complementary = []
for row in failing:
    for h_forme in (10.0, 20.0, 30.0):
        result = run_case(
            structure(row["base_cm"], row["e_base"], row["e_reservoir"], bb_interface="semi-collé", h_forme=h_forme),
            row["e_sol"],
        )
        complementary.append({
            "variante": row["variante"],
            "base_cm": row["base_cm"],
            "e_sol": row["e_sol"],
            "e_reservoir": row["e_reservoir"],
            "e_base": row["e_base"],
            "forme_cm": h_forme,
            "e_forme": 200.0,
            "epsZ_sol": result.get("epsZ_sol"),
            "epsZ_surface_forme": result.get("epsZ_surface_forme"),
            "taux_cam05": (result.get("lectures") or {}).get("CAM 0,5", {}).get("taux_sol_pct"),
            "avis": (result.get("lectures") or {}).get("CAM 0,5", {}).get("avis_elastique"),
            "famille": result.get("famille"),
        })

sample_layers = structure(15.0, 200.0, 100.0, bb_interface="semi-collé")
bb = sample_layers[0]
reservoir = sample_layers[-1]
frost = {}
for label in ("BBDr", "Materiau reservoir", "Base granulaire permeable"):
    try:
        frost[label] = {"assimile": normative_properties(label)}
    except ValueError as exc:
        frost[label] = {"refus": str(exc)}
gel = run_gel_payload({}, sample_layers)

probe = {
    "bbdr_bitumineux": is_bituminous_layer(bb),
    "bbdr_non_lie": is_unbound_layer(bb),
    "fatigue_bbdr": fatigue_check_status(bb),
    "reservoir_non_lie": is_unbound_layer(reservoir),
    "base_non_lie": is_unbound_layer(sample_layers[1]),
    "famille": classify_structure(sample_layers),
    "gel": {"ok": gel.get("ok"), "warnings": gel.get("warnings"), "missing": (gel.get("results") or {}).get("missing")},
    "frost_d16": frost,
    "d10_dans_jeu_code": "BBDr" in NORMATIVE_BITUMINOUS_2019,
    "jeu_code": sorted(NORMATIVE_BITUMINOUS_2019),
    "npl": NPL,
    "trafic": TRAFFIC,
    "admissibles": {name: item["valeur_admissible"] for name, item in ADMISSIBLE.items()},
}


def passes(row: dict, ceiling: float = 100.05) -> bool:
    return all((item["taux_sol_pct"] or 999) <= ceiling for item in row["lectures"].values())


def robust(row: dict) -> bool:
    return all((item["taux_sol_pct"] or 999) <= 95.0 for item in row["lectures"].values())


minima = []
for code, _h in VARIANTS:
    for soil in SOILS:
        candidates = [row for row in rows if row["variante"] == code and row["e_sol"] == soil and passes(row)]
        if not candidates:
            minima.append({"variante": code, "e_sol": soil, "passe": False})
            continue
        best = min(candidates, key=lambda row: (row["e_reservoir"], row["e_base"] or 0))
        minima.append({
            "variante": code,
            "e_sol": soil,
            "passe": True,
            "e_reservoir": best["e_reservoir"],
            "e_base": best["e_base"],
            "taux_cam05": best["lectures"]["CAM 0,5"]["taux_sol_pct"],
            "taux_cam10": best["lectures"]["CAM 1,0"]["taux_sol_pct"],
            "taux_n43200": best["lectures"]["N 43200"]["taux_sol_pct"],
            "epsZ_sol": best["epsZ_sol"],
        })

robust_10 = [
    {
        "variante": row["variante"],
        "total_cm": row["total_cm"],
        "e_reservoir": row["e_reservoir"],
        "e_base": row["e_base"],
        "taux_n43200": row["lectures"]["N 43200"]["taux_sol_pct"],
        "epsZ_sol": row["epsZ_sol"],
    }
    for row in rows
    if row["e_sol"] == 10 and robust(row)
]
robust_10.sort(key=lambda row: (row["total_cm"], row["e_reservoir"], row["e_base"] or 0))

quantities = []
for code, h_base in VARIANTS:
    quantities.append({
        "variante": code,
        "bbdr_m3": round(AREA * BB_H / 100.0, 1),
        "base_m3": round(AREA * h_base / 100.0, 1),
        "reservoir_40_m3": round(AREA * RES_H / 100.0, 1),
        "total_m3": round(AREA * (BB_H + h_base + RES_H) / 100.0, 1),
        "total_cm": BB_H + h_base + RES_H,
    })

payload = {
    "hypotheses": {
        "bbdr_e_mpa": BB_E,
        "bbdr_source": "Valeur indiquée NF P 98-086:2019 D.3.5 tableau D.10. Absente du jeu codé RaLab5. Non liée à une formulation.",
        "poisson": NU,
        "interface_principale_bbdr": "semi-collé",
        "interface_granulats": "collé, pour ne pas insérer l'intercalaire fictif. Ce n'est pas une adhérence démontrée.",
        "surface_m2": AREA,
        "reservoir_cm": RES_H,
    },
    "probe": probe,
    "quantites_geometriques_m3": quantities,
    "minima_taux_sol": minima,
    "robustes_sol_10_marge_95": robust_10,
    "interfaces": interface_rows,
    "sensibilite_35cm": sensitivity,
    "complementaires_sur_non_conforme": complementary,
    "lignes": rows,
}
(OUT / "bbdr_parametrique_2026_ra_078.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
with (OUT / "bbdr_parametrique_2026_ra_078.csv").open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=[
        "variante", "base_cm", "e_sol", "e_reservoir", "e_base", "epsZ_sol", "epsT_bbdr", "famille",
        "taux_cam05", "avis_cam05", "taux_cam10", "taux_n43200",
    ])
    writer.writeheader()
    for row in rows:
        writer.writerow({
            "variante": row["variante"],
            "base_cm": row["base_cm"],
            "e_sol": row["e_sol"],
            "e_reservoir": row["e_reservoir"],
            "e_base": row["e_base"],
            "epsZ_sol": row["epsZ_sol"],
            "epsT_bbdr": row["epsT_bbdr"],
            "famille": row["famille"],
            "taux_cam05": row["lectures"]["CAM 0,5"]["taux_sol_pct"],
            "avis_cam05": row["lectures"]["CAM 0,5"]["avis_elastique"],
            "taux_cam10": row["lectures"]["CAM 1,0"]["taux_sol_pct"],
            "taux_n43200": row["lectures"]["N 43200"]["taux_sol_pct"],
        })

print("NPL", NPL)
print("ADM", {name: round(item["valeur_admissible"], 3) for name, item in ADMISSIBLE.items()})
print("PROBE", json.dumps(probe, ensure_ascii=False, default=str))
print("LIGNES", len(rows), "ECHEC", sum(not row.get("ok", True) for row in rows))
print("NON_CONFORME_CAM05", len(failing), "COMPLEMENTAIRES", len(complementary))
print("ROBUSTES_SOL10", len(robust_10))
print("MINIMA")
for item in minima:
    print(item)
print("MEILLEURS_SOL10")
for item in robust_10[:12]:
    print(item)
print("INTERFACES")
for item in interface_rows:
    print(item["variante"], item["interface_bbdr"], item["e_reservoir"], item["epsZ_sol"], item["taux_cam05"])

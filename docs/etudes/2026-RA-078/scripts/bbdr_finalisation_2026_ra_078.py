"""2026-RA-078 — finalisation BBDr. N'écrit ni le moteur, ni les fiches de calcul.

Le module de 3 000 MPa est la valeur de bibliothèque ALIZÉ et du tableau D.10.
Ce n'est pas le module mesuré de la formulation Hydrovia.
La couche de forme complémentaire, lorsqu'elle est présente, a un module
paramétrique de 200 MPa, déjà utilisé dans la phase précédente. Ce n'est pas
une performance mesurée.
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
from app.services.alize_mecanique import run_mecanique_payload
from app.services.alize_reglementaire import (
    compute_eps_z_adm,
    compute_ne,
    compute_npl,
    fatigue_check_status,
    is_unbound_layer,
)
from app.services.alize_sensibilite import avis_taux

OUT = Path(r"C:\Users\marco\AppData\Local\Temp\ralab_2026_ra_078")
ARCHIVE = backend.parents[1] / "storage" / "documents" / "2026-RA-078" / "bbdr_parametrique_2026_ra_078.json"
AREA = 2660.0
NU = 0.35
BB_E = 3000.0
RES_H = 40.0
E_FORME = 200.0
BB_THICKNESSES = (4.0, 5.0, 6.0)
BASES = (15.0, 20.0, 24.0)
FORMS = (0.0, 10.0, 20.0)
SOILS = (10.0, 15.0, 20.0)
RES_E = (50.0, 75.0, 100.0, 150.0, 200.0)
BASE_E = (100.0, 150.0, 200.0, 300.0)
PARAMS = {"charge_type": "jumelage_fr"}
NPL = compute_npl(mja_pl=5, croissance_pct=0, duree_ans=20)
TRAFFIC = {
    "CAM 0,5": compute_ne(npl=NPL, cam=0.5),
    "CAM 1,0": compute_ne(npl=NPL, cam=1.0),
    "N 43200": 43200.0,
}
ADMISSIBLE = {name: compute_eps_z_adm(ne=ne) for name, ne in TRAFFIC.items()}
TARGET = 90.0


def platform(soil: float) -> dict:
    return {
        "poisson": NU,
        "commentaire": "Module de Young du sol. Ce n'est ni un EV2 ni une classe de plate-forme.",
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


def structure(h_bb: float, h_base: float, e_base: float, e_res: float, h_forme: float) -> list[dict]:
    layers = [couche(1, "Roulement", "BBDr", "bitumineux", h_bb, BB_E, "semi-collé")]
    layers.append(couche(2, "Base", "Base granulaire permeable", "drainant", h_base, e_base, "collé"))
    layers.append(couche(3, "Fondation", "Materiau reservoir", "drainant", RES_H, e_res, "collé"))
    if h_forme > 0:
        layers.append(couche(4, "Forme", "Couche de forme granulaire", "granulaire", h_forme, E_FORME, "collé"))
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
            "taux_sol_pct": rate,
            "avis_elastique": None if rate is None else avis_taux(rate),
        }
    platform_point = peak(points, "surface_plateforme")
    return {
        "ok": True,
        "epsZ_sol": soil_strain,
        "epsT_bbdr": results.get("epsT_calc"),
        "epsZ_surface_forme": None if platform_point is None else platform_point.get("valeur_udef"),
        "famille": (vertical.get("famille") or {}).get("famille"),
        "niveau_plateforme_moteur": (vertical.get("plateforme") or {}).get("niveau"),
        "avis_plateforme_moteur": (vertical.get("plateforme") or {}).get("avis"),
        "warnings": outcome.get("warnings") or [],
        "lectures": rates,
    }


def rate(row: dict, name: str):
    return (row.get("lectures") or {}).get(name, {}).get("taux_sol_pct")


rows = []
for h_bb in BB_THICKNESSES:
    for h_base in BASES:
        for h_forme in FORMS:
            for soil in SOILS:
                for e_res in RES_E:
                    for e_base in BASE_E:
                        result = run_case(structure(h_bb, h_base, e_base, e_res, h_forme), soil)
                        rows.append({
                            "bbdr_cm": h_bb,
                            "base_cm": h_base,
                            "reservoir_cm": RES_H,
                            "forme_cm": h_forme,
                            "e_forme": E_FORME if h_forme else None,
                            "total_cm": h_bb + h_base + RES_H + h_forme,
                            "e_sol": soil,
                            "e_reservoir": e_res,
                            "e_base": e_base,
                            **{key: value for key, value in result.items() if key != "warnings"},
                            "ok": result.get("ok", False),
                        })

previous = json.loads(ARCHIVE.read_text(encoding="utf-8"))
previous_index = {
    (row["base_cm"], row["e_sol"], row["e_reservoir"], row["e_base"]): row
    for row in previous["lignes"]
    if row.get("bbdr_cm") == 6 and row.get("forme_cm") == 0 and row.get("base_cm") in BASES and row.get("e_sol") in SOILS
}
mismatches = []
for row in rows:
    if row["bbdr_cm"] != 6 or row["forme_cm"] != 0:
        continue
    old = previous_index.get((row["base_cm"], row["e_sol"], row["e_reservoir"], row["e_base"]))
    if old is None:
        mismatches.append("absent")
        continue
    delta = abs(float(rate(row, "CAM 0,5")) - float(old["lectures"]["CAM 0,5"]["taux_sol_pct"]))
    if delta > 0.05:
        mismatches.append((row["base_cm"], row["e_sol"], row["e_reservoir"], row["e_base"], rate(row, "CAM 0,5"), old["lectures"]["CAM 0,5"]["taux_sol_pct"]))
if mismatches:
    raise SystemExit(f"Ecart avec la grille BBDr déjà archivée : {mismatches[:5]}")

sample = structure(4.0, 15.0, 200.0, 100.0, 0.0)
gel = run_gel_payload({}, sample)
probe = {
    "famille": classify_structure(sample),
    "fatigue_bbdr": fatigue_check_status(sample[0]),
    "base_non_lie": is_unbound_layer(sample[1]),
    "reservoir_non_lie": is_unbound_layer(sample[2]),
    "gel": {"ok": gel.get("ok"), "warnings": gel.get("warnings"), "missing": (gel.get("results") or {}).get("missing")},
    "npl": NPL,
    "trafic": TRAFFIC,
    "admissibles": {name: item["valeur_admissible"] for name, item in ADMISSIBLE.items()},
    "reprises_identiques": len(previous_index),
}


def pareto(candidates: list[dict]) -> list[dict]:
    kept = []
    for row in candidates:
        dominated = any(
            other["e_reservoir"] <= row["e_reservoir"]
            and other["e_base"] <= row["e_base"]
            and (other["e_reservoir"], other["e_base"]) != (row["e_reservoir"], row["e_base"])
            for other in candidates
        )
        if not dominated:
            kept.append(row)
    kept.sort(key=lambda row: (row["e_base"], row["e_reservoir"]))
    return kept


def reading(row: dict) -> dict:
    return {
        "e_reservoir": row["e_reservoir"],
        "e_base": row["e_base"],
        "taux_cam05": rate(row, "CAM 0,5"),
        "taux_cam10": rate(row, "CAM 1,0"),
        "taux_n43200": rate(row, "N 43200"),
        "epsZ_sol": row["epsZ_sol"],
        "epsT_bbdr_elastique": row["epsT_bbdr"],
    }


def candidate(role: str, soil: float, base_cm: float) -> dict:
    """BBDr 4 cm, sans couche de forme.

    4 cm est l'épaisseur moyenne usuelle d'un BBDr 0/6. Les épaisseurs de base
    croissent quand le module du sol diminue. Le front ne retient que les couples
    dont la base reste au plus à 200 MPa et dont le CAM 1,0 reste au plus à 100 %.
    Le couple retenu minimise le plus élevé des deux modules, puis le module du
    réservoir, pour ne pas demander la performance la plus haute à la couche la plus épaisse.
    """
    subset = [
        row for row in rows
        if row["e_sol"] == soil
        and row["bbdr_cm"] == 4.0
        and row["base_cm"] == base_cm
        and row["forme_cm"] == 0.0
        and row["e_base"] <= 200
        and (rate(row, "CAM 0,5") or 999) <= TARGET
        and (rate(row, "CAM 1,0") or 999) <= 100.0
    ]
    front = pareto(subset)
    retained = min(front, key=lambda row: (max(row["e_reservoir"], row["e_base"]), row["e_reservoir"], row["e_base"]))
    return {
        "role": role,
        "e_sol": soil,
        "bbdr_cm": 4.0,
        "base_cm": base_cm,
        "reservoir_cm": RES_H,
        "forme_cm": 0.0,
        "total_cm": 4.0 + base_cm + RES_H,
        "couple_retenu": reading(retained),
        "couples_minimaux": [reading(row) for row in front],
    }


choices = [
    candidate("optimisee_sol_20", 20.0, 15.0),
    candidate("intermediaire_sol_15", 15.0, 20.0),
    candidate("robuste_sol_10", 10.0, 24.0),
]
payload = {
    "hypotheses": {
        "surface_m2": AREA,
        "trafic_pl_j_sens": 5,
        "duree_ans": 20,
        "croissance_pct": 0,
        "cam_principal": 0.5,
        "cam_complementaire": 1.0,
        "risque_pct": 12,
        "bbdr": "BBDr 0/6 classe 1, formulation Hydrovia 50/70, module bibliothèque 3000 MPa à 15 °C et 10 Hz, non mesuré sur la formule",
        "epaisseur_bbdr": "4 cm retenu. Épaisseur moyenne usuelle d'un BBDr 0/6 : 3 à 4 cm. 5 et 6 cm sont calculés et non retenus.",
        "poisson": NU,
        "interface_bbdr": "semi-collé",
        "interface_granulats": "collé, contact continu sans intercalaire fictif, adhérence non démontrée",
        "reservoir_cm": RES_H,
        "e_forme_mpa": E_FORME,
        "seuil_robustesse_rst_cam05_pct": TARGET,
        "seuil_normatif": False,
    },
    "probe": probe,
    "structures_candidates": choices,
    "lignes": rows,
}
(OUT / "bbdr_finalisation_2026_ra_078.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
with (OUT / "bbdr_finalisation_2026_ra_078.csv").open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=[
        "bbdr_cm", "base_cm", "forme_cm", "total_cm", "e_sol", "e_reservoir", "e_base",
        "epsZ_sol", "epsT_bbdr", "epsZ_surface_forme", "taux_cam05", "taux_cam10", "taux_n43200", "famille",
    ])
    writer.writeheader()
    for row in rows:
        writer.writerow({
            "bbdr_cm": row["bbdr_cm"],
            "base_cm": row["base_cm"],
            "forme_cm": row["forme_cm"],
            "total_cm": row["total_cm"],
            "e_sol": row["e_sol"],
            "e_reservoir": row["e_reservoir"],
            "e_base": row["e_base"],
            "epsZ_sol": row["epsZ_sol"],
            "epsT_bbdr": row["epsT_bbdr"],
            "epsZ_surface_forme": row["epsZ_surface_forme"],
            "taux_cam05": rate(row, "CAM 0,5"),
            "taux_cam10": rate(row, "CAM 1,0"),
            "taux_n43200": rate(row, "N 43200"),
            "famille": row.get("famille"),
        })

print("PROBE", json.dumps(probe, ensure_ascii=False, default=str))
print("LIGNES", len(rows), "ECHEC", sum(not row["ok"] for row in rows))
for item in choices:
    print("STRUCTURE", json.dumps(item, ensure_ascii=False))

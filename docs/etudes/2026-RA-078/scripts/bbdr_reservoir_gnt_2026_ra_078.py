"""2026-RA-078 — échange réservoir / GNT perméable à partir du calcul 144.

N'écrit ni le moteur, ni une nouvelle fiche. Les modules 3 000, 150, 100 et 10 MPa
sont ceux du calcul 2026-CALC-AL-0143. La subdivision D.1 est une vérification :
elle ne remplace pas ces modules par le catalogue.
"""
from __future__ import annotations

import csv
import json
import math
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
from app.services.alize_granular import D1_SOUPLE, H_MAX_CM_F1, build_granular_sublayers
from app.services.alize_mecanique import run_mecanique_payload
from app.services.alize_reglementaire import compute_eps_z_adm, compute_ne, compute_npl, is_unbound_layer
from app.services.alize_sensibilite import avis_taux

OUT = Path(r"C:\Users\marco\AppData\Local\Temp\ralab_2026_ra_078")
AREA = 2660.0
POROSITE_DOCUMENTAIRE = 0.30
NU = 0.35
BB_E = 3000.0
BB_H = 4.0
GNT_E = 150.0
RES_E = 100.0
SOIL = 10.0
H_MAX = float(H_MAX_CM_F1)
PASSE_MIN_CM = 10.0
PARAMS = {"charge_type": "jumelage_fr"}
NPL = compute_npl(mja_pl=5, croissance_pct=0, duree_ans=20)
TRAFFIC = {"CAM 0,5": compute_ne(npl=NPL, cam=0.5), "CAM 1,0": compute_ne(npl=NPL, cam=1.0)}
ADMISSIBLE = {name: compute_eps_z_adm(ne=ne) for name, ne in TRAFFIC.items()}
PAIRS = ((24.0, 40.0), (29.0, 35.0), (34.0, 30.0), (39.0, 25.0))


def platform() -> dict:
    return {
        "poisson": NU,
        "commentaire": "Module de Young du sol, 10 MPa. Ce n'est ni un EV2 ni une classe de plate-forme.",
        "arase": {"E": SOIL, "module": SOIL, "module_source": "explicit"},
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


def layers_monolith(h_gnt: float, h_res: float, *, gnt_name: str, gnt_family: str) -> list[dict]:
    return [
        couche(1, "Roulement", "BBDr", "bitumineux", BB_H, BB_E, "semi-collé"),
        couche(2, "Base", gnt_name, gnt_family, h_gnt, GNT_E, "collé"),
        couche(3, "Fondation", "Materiau reservoir", "drainant", h_res, RES_E, "collé"),
    ]


def split_equal(thickness: float) -> list[float] | None:
    if thickness <= 0:
        return []
    count = max(1, math.ceil(thickness / H_MAX))
    lift = thickness / count
    if lift < PASSE_MIN_CM or lift > H_MAX + 1e-9:
        return None
    return [round(lift, 2)] * count


def engine_slices(thickness: float) -> list[float]:
    remaining = float(thickness)
    slices = []
    while remaining > 1e-9:
        lift = min(H_MAX, remaining)
        slices.append(round(lift, 2))
        remaining -= lift
    return slices


def run_case(layers: list[dict]) -> dict:
    outcome = run_mecanique_payload(layers=layers, platform=platform(), params=PARAMS, criteria=[], results={})
    if not outcome.get("ok"):
        return {"ok": False, "warnings": outcome.get("warnings") or []}
    results = outcome["results"]
    points = (results.get("mecanique_report") or {}).get("points_calcul") or []
    vertical = evaluate_vertical_criteria(layers=layers, points=points, ne=TRAFFIC["CAM 0,5"])
    strain = results.get("epsZ_calc")
    lectures = {}
    for name, adm in ADMISSIBLE.items():
        admissible = float(adm["valeur_admissible"])
        rate = None if strain in (None, "") else round(100.0 * float(strain) / admissible, 2)
        lectures[name] = {"taux_sol_pct": rate, "avis_elastique": None if rate is None else avis_taux(rate)}
    return {
        "ok": True,
        "epsZ_sol": strain,
        "lectures": lectures,
        "famille": (vertical.get("famille") or {}).get("famille"),
        "gnt_cm": (vertical.get("famille") or {}).get("gnt_cm"),
        "niveau_plateforme_moteur": (vertical.get("plateforme") or {}).get("niveau"),
        "gnt_non_lie": is_unbound_layer(layers[1]),
        "reservoir_non_lie": is_unbound_layer(layers[2]),
    }


def storage(h_res: float) -> dict:
    geometric = round(AREA * h_res / 100.0, 1)
    return {
        "volume_geometrique_reservoir_m3": geometric,
        "volume_stockage_porosite_documentaire_30pct_m3": round(geometric * POROSITE_DOCUMENTAIRE, 1),
    }


reference = run_case(layers_monolith(24.0, 40.0, gnt_name="Grave de base perméable", gnt_family="drainant"))
if abs(float(reference["epsZ_sol"]) - 1489.23) > 0.05:
    raise SystemExit(f"Le rappel du calcul 144 diffère : {reference['epsZ_sol']}")

rows = []
for h_gnt0, h_res in PAIRS:
    h_gnt = h_gnt0
    while h_gnt >= 4.0 - 1e-9:
        result = run_case(layers_monolith(h_gnt, h_res, gnt_name="GNT permeable 0/20", gnt_family="gnt"))
        passes = split_equal(h_gnt)
        rows.append({
            "gnt_cm": h_gnt,
            "reservoir_cm": h_res,
            "total_cm": BB_H + h_gnt + h_res,
            "passes_gnt_10_a_25": passes,
            "decoupe_moteur_25": engine_slices(h_gnt),
            "passes_reservoir_10_a_25": split_equal(h_res),
            "decoupe_moteur_reservoir_25": engine_slices(h_res),
            **storage(h_res),
            **result,
        })
        h_gnt -= 5.0

same = run_case(layers_monolith(24.0, 40.0, gnt_name="GNT permeable 0/20", gnt_family="gnt"))
split_reservoir = run_case([
    couche(1, "Roulement", "BBDr", "bitumineux", BB_H, BB_E, "semi-collé"),
    couche(2, "Base", "GNT permeable 0/20", "gnt", 24.0, GNT_E, "collé"),
    couche(3, "Fondation", "Materiau reservoir", "drainant", 20.0, RES_E, "collé"),
    couche(4, "Fondation", "Materiau reservoir", "drainant", 20.0, RES_E, "collé"),
])
progression = {}
for code, law in D1_SOUPLE.items():
    if code not in {"CG1", "CG2", "CG3"}:
        continue
    built = build_granular_sublayers(
        epaisseur_cm=40.0,
        e_support=SOIL,
        k=law["k"],
        emax=law["emax"],
        h_max_cm=H_MAX,
        material_family="GNT",
        fonction="fondation",
        categorie=code,
        source=D1_SOUPLE["source"],
        materiau="GNT",
    )
    progression[code] = [
        {"cm": item["epaisseur_cm"], "mpa": item["module"]["value"]}
        for item in built["sublayers"]
    ]

payload = {
    "hypotheses": {
        "calcul_reference": "2026-CALC-AL-0143",
        "calculation_id": 144,
        "bbdr_cm": BB_H,
        "bbdr_e_mpa": BB_E,
        "gnt_e_mpa": GNT_E,
        "reservoir_e_mpa": RES_E,
        "sol_e_mpa": SOIL,
        "interfaces": "BBDr semi-collé, GNT collé, réservoir collé, comme le calcul 144",
        "porosite_documentaire": "30 % du complément G5, appliquée au seul réservoir. Les vides de la GNT ne sont pas comptés.",
        "h_max_cm": H_MAX,
        "passe_min_constructive_cm": PASSE_MIN_CM,
    },
    "rappel_calcul_144": reference,
    "meme_geometrie_nommee_gnt": same,
    "reservoir_40_en_deux_passes_de_20": split_reservoir,
    "progression_d1_depuis_sol_10_non_utilisee": progression,
    "ratio_gnt_sur_reservoir": GNT_E / RES_E,
    "ratio_reservoir_sur_sol": RES_E / SOIL,
    "lignes": rows,
}
(OUT / "bbdr_reservoir_gnt_2026_ra_078.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
with (OUT / "bbdr_reservoir_gnt_2026_ra_078.csv").open("w", encoding="utf-8", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=[
        "gnt_cm", "reservoir_cm", "total_cm", "epsZ_sol", "taux_cam05", "taux_cam10",
        "famille", "volume_geometrique_m3", "volume_stockage_30pct_m3", "passes_gnt",
    ])
    writer.writeheader()
    for row in rows:
        writer.writerow({
            "gnt_cm": row["gnt_cm"],
            "reservoir_cm": row["reservoir_cm"],
            "total_cm": row["total_cm"],
            "epsZ_sol": row["epsZ_sol"],
            "taux_cam05": row["lectures"]["CAM 0,5"]["taux_sol_pct"],
            "taux_cam10": row["lectures"]["CAM 1,0"]["taux_sol_pct"],
            "famille": row["famille"],
            "volume_geometrique_m3": row["volume_geometrique_reservoir_m3"],
            "volume_stockage_30pct_m3": row["volume_stockage_porosite_documentaire_30pct_m3"],
            "passes_gnt": "" if row["passes_gnt_10_a_25"] is None else "+".join(str(item) for item in row["passes_gnt_10_a_25"]),
        })

print("RAPPEL", reference["epsZ_sol"], reference["lectures"]["CAM 0,5"]["taux_sol_pct"], reference["famille"])
print("NOM_GNT", same["epsZ_sol"], same["lectures"]["CAM 0,5"]["taux_sol_pct"], same["famille"], same["gnt_non_lie"], same["reservoir_non_lie"])
print("SPLIT", split_reservoir["epsZ_sol"])
print("D1", json.dumps(progression, ensure_ascii=False))
for row in rows:
    if row["total_cm"] in {68.0, 63.0, 58.0, 53.0} or row["gnt_cm"] in {24.0, 19.0, 14.0}:
        print(
            row["gnt_cm"], row["reservoir_cm"], row["total_cm"],
            row["epsZ_sol"],
            row["lectures"]["CAM 0,5"]["taux_sol_pct"],
            row["lectures"]["CAM 1,0"]["taux_sol_pct"],
            row["famille"],
            row["passes_gnt_10_a_25"],
        )

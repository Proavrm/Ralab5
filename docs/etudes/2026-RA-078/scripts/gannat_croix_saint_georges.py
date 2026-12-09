"""2026-RA-078 Gannat — étude paramétrique. N'écrit ni le moteur, ni la base.

Les modules du matériau drainant et du sol sont des scénarios.
Le coefficient de Poisson 0,35 est une hypothèse de calcul, pas une mesure.
"""

from __future__ import annotations

import csv
import json
import os
import sys
import traceback
from pathlib import Path


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


ROOT = Path(r"C:\Users\marco\OneDrive\Área de Trabalho\Logiciels labo marco\RaLab5-Beta")
BACKEND = ROOT / "backend" / "current_fastapi"
sys.path.insert(0, str(BACKEND))
load_env(ROOT / ".env")
load_env(BACKEND / ".env.postgres")
os.environ["RALAB_DB_ENGINE"] = "postgres"
os.environ["RALAB_DB_PURPOSE"] = "development"
os.environ["RALAB_ALLOW_DEV_DATABASE"] = "1"

from app.services.alize_familles import evaluate_vertical_criteria, gnt_vertical_check_required  # noqa: E402
from app.services.alize_gel import run_gel_payload  # noqa: E402
from app.services.alize_granular import D1_SOUPLE, build_granular_sublayers  # noqa: E402
from app.services.alize_mecanique import run_mecanique_payload  # noqa: E402
from app.services.alize_reglementaire import (  # noqa: E402
    compute_eps_t_adm,
    compute_eps_z_adm,
    compute_ne,
    compute_npl,
    run_reglementaire_payload,
)
from app.services.frost_index_fd_p98_087 import bibliotheque_vide  # noqa: E402
from app.services.frost_materials import normative_properties  # noqa: E402

OUT = Path(r"C:\Users\marco\AppData\Local\Temp\ralab_2026_ra_078")
AREA = 2660.0
NU = 0.35
PARAMS = {"charge_type": "jumelage_fr", "temperature_equivalente_c": 15, "frequence_hz": 10}
SOILS = (10.0, 15.0, 20.0, 30.0)
DRAIN_E = (50.0, 75.0, 100.0, 150.0, 200.0, 250.0)
DRAIN_H = (30.0, 35.0, 40.0)
FORM_H = (0.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0)
GNT_BASE_H = (24.0, 20.0, 18.0, 15.0, 12.0)
CG1 = D1_SOUPLE["CG1"]
CG3 = D1_SOUPLE["CG3"]


def traced_num(value):
    if isinstance(value, dict):
        return float(value["value"])
    return float(value)


def progression(ep_cm: float, e_support: float, *, k: float, emax: float, source: str, categorie: str):
    if ep_cm <= 0:
        return []
    built = build_granular_sublayers(
        epaisseur_cm=ep_cm,
        e_support=e_support,
        k=k,
        emax=emax,
        categorie=categorie,
        source=source,
        fonction="fondation",
        materiau="GNT",
    )
    if not built.get("applied"):
        raise RuntimeError(built.get("warnings"))
    return [(float(row["epaisseur_cm"]), traced_num(row["module"])) for row in built["sublayers"]]


def layer(ordre, name, cm, module, *, famille, fonction, interface="collé"):
    return {
        "ordre": ordre,
        "materiau": name,
        "famille": famille,
        "fonction": fonction,
        "fonction_structurale": "roulement" if fonction == "Roulement" else ("assise" if "GB4" in name else "support"),
        "epaisseur": cm,
        "unite": "cm",
        "module": module,
        "poisson": NU,
        "interface_inf": interface,
    }


def bb(cm, module, ordre=1):
    row = layer(ordre, "BB", cm, module, famille="bitumineux", fonction="Roulement")
    row["e15"] = module
    row["e_theta"] = module
    row["e10"] = round(module * 1.33, 1)
    return row


def gnt(ordre, name, cm, module):
    return layer(ordre, name, cm, module, famille="gnt", fonction="Assise")


def soil_platform(module):
    return {
        "poisson": NU,
        "classe_plateforme": "sol_support",
        "arase": {"E": module, "module": module, "materiau": "Sol support", "poisson": NU},
        "plateforme": {"module_plateforme_calcul": module, "classe_plateforme": "sol_support"},
    }


def pf2_platform():
    return {
        "poisson": NU,
        "classe_plateforme": "PF2",
        "arase": {"E": 50.0, "module": 50.0, "materiau": "PF2", "poisson": NU},
        "plateforme": {
            "classe_plateforme": "PF2",
            "classe_plateforme_visee": "PF2",
            "module_plateforme_calcul": 50.0,
        },
    }


def stack_pavement(bb_e, foundation_e, *, gnt_base_cm=15.0, gnt_fond_cm=17.0):
    rows = [bb(6.0, bb_e)]
    rows.append(gnt(2, "GNT categorie 1 base", gnt_base_cm, CG1["emax"]))
    order = 3
    for thickness, modulus in progression(
        gnt_fond_cm,
        foundation_e,
        k=CG1["k"],
        emax=CG1["emax"],
        source=D1_SOUPLE["source"] + " — fondation, progression depuis le support",
        categorie="CG1",
    ):
        rows.append(gnt(order, "GNT categorie 1 fondation", thickness, modulus))
        order += 1
    return rows


def add_drain_and_form(rows, *, drain_cm, drain_e, form_cm, soil_e, drain_is_platform: bool):
    order = max(row["ordre"] for row in rows) + 1
    if drain_cm > 0:
        name = "Couche de forme drainante" if drain_is_platform else "Materiau drainant"
        rows.append(layer(
            order, name, drain_cm, drain_e,
            famille="drainant",
            fonction="Forme drainante" if drain_is_platform else "Fondation drainante",
        ))
        order += 1
    # Une seule couche porte le libellé reconnu « couche de forme » : la surface de plate-forme.
    form_name = "Grave complementaire" if drain_is_platform else "Couche de forme granulaire"
    for thickness, modulus in progression(
        form_cm,
        soil_e,
        k=CG3["k"],
        emax=CG3["emax"],
        source=D1_SOUPLE["source"] + " — grave complémentaire, hypothèse CG3 faute de catégorie G2",
        categorie="CG3",
    ):
        rows.append(layer(
            order, form_name, thickness, modulus,
            famille="granulaire", fonction="Forme",
        ))
        order += 1
    return rows


def peak(points, role):
    rows = [p for p in points if p.get("role") == role and p.get("composante") == "eps_z"]
    if not rows:
        return None
    return max(rows, key=lambda p: float(p["valeur_udef"]))


def analyse(layers, platform, ne):
    mech = run_mecanique_payload(layers=layers, platform=platform, params=PARAMS)
    report = mech.get("report") or {}
    points = report.get("points_calcul") or []
    vertical = evaluate_vertical_criteria(layers=layers, points=points, ne=ne)
    gnt = peak(points, "sommet_gnt")
    platform_point = (vertical.get("plateforme") or {})
    return {
        "ok": bool(mech.get("ok")),
        "warnings": list(mech.get("warnings") or []),
        "eps_t": (mech.get("results") or {}).get("epsT_calc"),
        "eps_z_moteur": (mech.get("results") or {}).get("epsZ_calc"),
        "plateforme": platform_point,
        "arase": vertical.get("arase_mecanique"),
        "gnt": None if gnt is None else {
            "valeur_udef": gnt.get("valeur_udef"),
            "materiau": gnt.get("materiau"),
            "requis": (vertical.get("gnt") or {}).get("requis"),
            "avis": (vertical.get("gnt") or {}).get("avis"),
        },
        "charge": report.get("charge"),
        "E": (report.get("stack") or {}).get("E_mpa"),
        "nu": (report.get("stack") or {}).get("nu"),
    }


def compact(row):
    pf = row["plateforme"] or {}
    return {
        "famille": row["famille"],
        "sol_mpa": row["sol_mpa"],
        "drain_e_mpa": row["drain_e_mpa"],
        "drain_cm": row["drain_cm"],
        "forme_cm": row["forme_cm"],
        "gnt_base_cm": row["gnt_base_cm"],
        "gnt_fond_cm": row["gnt_fond_cm"],
        "bb_e_mpa": row["bb_e_mpa"],
        "eps_z_plateforme": pf.get("valeur_udef"),
        "eps_z_adm": pf.get("valeur_admissible_udef"),
        "taux_plateforme_pct": pf.get("taux_pct"),
        "avis_plateforme": pf.get("avis"),
        "niveau": pf.get("niveau"),
        "eps_z_arase": None if not row["arase"] else row["arase"].get("valeur_udef"),
        "eps_z_gnt": None if not row["gnt"] else row["gnt"].get("valeur_udef"),
        "gnt_requis": None if not row["gnt"] else row["gnt"].get("requis"),
        "eps_t": row["eps_t"],
        "warnings": row["warnings"],
    }


def volume(cm):
    return round(AREA * cm / 100.0, 3)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    npl = compute_npl(mja_pl=5, croissance_pct=0, duree_ans=20, progression="geometrique")
    ne_05 = compute_ne(npl=npl, cam=0.5)
    ne_10 = compute_ne(npl=npl, cam=1.0)
    adm = {name: compute_eps_z_adm(ne=value) for name, value in (
        ("cam_0.5", ne_05), ("cam_1.0", ne_10), ("g2_43200", 43200.0),
    )}
    traffic = {
        "npl": npl,
        "ne_cam_0.5": ne_05,
        "ne_cam_1.0": ne_10,
        "admissibles": {
            key: {
                "udef": round(float(item["valeur_admissible"]), 3),
                "equation": item["details"]["equation"],
                "A": item["details"]["A"],
            }
            for key, item in adm.items()
        },
    }
    print("TRAFIC", json.dumps(traffic), flush=True)
    reg = run_reglementaire_payload(
        traffic={"mja_pl": 5, "croissance_pct": 0, "duree_ans": 20, "cam": 0.5, "risque": 12, "progression": "geometrique"},
        platform=pf2_platform(),
        params=PARAMS,
        layers=stack_pavement(7000.0, 50.0),
    )
    print("CONTROLE_NE", (reg.get("results") or {}).get("ne"), (reg.get("results") or {}).get("epsZ_adm"), flush=True)

    rows = []

    def keep(kind, layers, platform, **meta):
        try:
            result = analyse(layers, platform, ne_05)
        except Exception as exc:  # noqa: BLE001 — une configuration non calculable reste un résultat
            rows.append({**meta, "famille": kind, "ok": False, "erreur": str(exc)})
            return
        rows.append({
            "famille": kind,
            "ok": result["ok"],
            "warnings": result["warnings"],
            "eps_t": result["eps_t"],
            "eps_z_moteur": result["eps_z_moteur"],
            "plateforme": result["plateforme"],
            "arase": result["arase"],
            "gnt": result["gnt"],
            "E": result["E"],
            **meta,
        })

    for bb_e in (7000.0, 11000.0):
        keep(
            "reference_pf2",
            stack_pavement(bb_e, 50.0),
            pf2_platform(),
            bb_e_mpa=bb_e, sol_mpa=None, drain_e_mpa=None, drain_cm=0, forme_cm=0,
            gnt_base_cm=15, gnt_fond_cm=17, modele="demi-espace PF2 50 MPa, sans couche de forme",
        )
        print("REF_PF2", bb_e, rows[-1]["plateforme"].get("taux_pct"), flush=True)

    for soil in SOILS:
        for form in (50.0, 60.0):
            layers = stack_pavement(7000.0, soil)
            # La fondation de la référence explicite s'appuie sur la grave, pas sur le sol.
            # On reconstruit donc la fondation depuis le module supérieur de la grave.
            grave = progression(form, soil, k=CG3["k"], emax=CG3["emax"], source="CG3", categorie="CG3")
            e_under_pavement = grave[0][1] if grave else soil
            layers = stack_pavement(7000.0, e_under_pavement)
            add_drain_and_form(layers, drain_cm=0, drain_e=0, form_cm=form, soil_e=soil, drain_is_platform=False)
            keep(
                "reference_explicite", layers, soil_platform(soil),
                bb_e_mpa=7000, sol_mpa=soil, drain_e_mpa=None, drain_cm=0, forme_cm=form,
                gnt_base_cm=15, gnt_fond_cm=17, modele="sol + grave CG3, PF2 non comptée une seconde fois",
            )
    print("REFERENCES", len(rows), flush=True)

    for soil in SOILS:
        for drain_h in DRAIN_H:
            for drain_e in DRAIN_E:
                fondation = progression(
                    17.0, drain_e, k=CG1["k"], emax=CG1["emax"], source="CG1", categorie="CG1",
                )
                pavement = [bb(6.0, 7000.0), gnt(2, "GNT categorie 1 base", 15.0, CG1["emax"])]
                order = 3
                for thickness, modulus in fondation:
                    pavement.append(gnt(order, "GNT categorie 1 fondation", thickness, modulus))
                    order += 1
                for form in FORM_H:
                    layers = [dict(item) for item in pavement]
                    add_drain_and_form(
                        layers, drain_cm=drain_h, drain_e=drain_e, form_cm=form,
                        soil_e=soil, drain_is_platform=True,
                    )
                    keep(
                        "famille_1", layers, soil_platform(soil),
                        bb_e_mpa=7000, sol_mpa=soil, drain_e_mpa=drain_e, drain_cm=drain_h,
                        forme_cm=form, gnt_base_cm=15, gnt_fond_cm=17,
                    )
        print("F1 sol", soil, "cumul", len(rows), flush=True)

    for soil in SOILS:
        for gnt_h in GNT_BASE_H:
            for drain_h in DRAIN_H:
                for drain_e in DRAIN_E:
                    for form in FORM_H:
                        layers = [
                            bb(6.0, 7000.0),
                            gnt(2, "GNT categorie 1 base", gnt_h, CG1["emax"]),
                        ]
                        add_drain_and_form(
                            layers, drain_cm=drain_h, drain_e=drain_e, form_cm=form,
                            soil_e=soil, drain_is_platform=False,
                        )
                        keep(
                            "famille_2", layers, soil_platform(soil),
                            bb_e_mpa=7000, sol_mpa=soil, drain_e_mpa=drain_e, drain_cm=drain_h,
                            forme_cm=form, gnt_base_cm=gnt_h, gnt_fond_cm=0,
                        )
        print("F2 sol", soil, "cumul", len(rows), flush=True)

    def admissible(row):
        avis = (row.get("plateforme") or {}).get("avis")
        return avis in {"FAVORABLE", "FAVORABLE, marge faible"}

    minima = []
    groups = {}
    for row in rows:
        if row["famille"] not in {"famille_1", "famille_2"}:
            continue
        key = (row["famille"], row["sol_mpa"], row["drain_cm"], row["gnt_base_cm"])
        groups.setdefault(key, []).append(row)
    inversions = []
    for key, group in groups.items():
        ordered = sorted(group, key=lambda item: (item["drain_e_mpa"], item["forme_cm"]))
        previous = None
        for item in ordered:
            rate = (item.get("plateforme") or {}).get("taux_pct")
            if previous is not None and rate is not None and previous[0] == item["forme_cm"] and previous[1] < item["drain_e_mpa"] and rate > previous[2] + 0.2:
                inversions.append({"cle": key, "precedent": previous, "taux": rate, "drain_e": item["drain_e_mpa"]})
            if rate is not None:
                previous = (item["forme_cm"], item["drain_e_mpa"], rate)
        passing = [item for item in group if admissible(item)]
        if not passing:
            minima.append({"cle": list(key), "admissible": False})
            continue
        best = min(passing, key=lambda item: (item["forme_cm"], item["drain_e_mpa"], (item["plateforme"] or {}).get("taux_pct") or 999))
        minima.append({"cle": list(key), "admissible": True, **compact(best)})

    gb_rows = []
    for gb_cm in (8.0, 10.0, 12.0):
        for soil in (15.0, 20.0):
            for drain_e in (100.0, 200.0):
                for form in (0.0, 30.0):
                    gb = layer(2, "GB4", gb_cm, 11000.0, famille="bitumineux", fonction="Assise")
                    gb.update({
                        "fonction_structurale": "assise",
                        "e15": 11000.0, "e_theta": 11000.0, "e10": 14300.0,
                        "eps6": 100.0, "b": -0.2, "sn": 0.30, "kc": 1.3,
                    })
                    layers = [bb(6.0, 7000.0), gb]
                    add_drain_and_form(
                        layers, drain_cm=35.0, drain_e=drain_e, form_cm=form,
                        soil_e=soil, drain_is_platform=False,
                    )
                    result = analyse(layers, soil_platform(soil), ne_05)
                    fatigue = compute_eps_t_adm(
                        ne=ne_05, materiau="GB4", layer=gb, params=PARAMS, risque_pct=12,
                        platform_module=drain_e, layers=layers,
                    )
                    et = result["eps_t"]
                    adm_t = float(fatigue["valeur_admissible"])
                    rate_t = None if et is None else round(100.0 * float(et) / adm_t, 2)
                    gb_rows.append({
                        "gb_cm": gb_cm, "sol_mpa": soil, "drain_e_mpa": drain_e, "forme_cm": form,
                        "eps_t": et, "eps_t_adm": round(adm_t, 3), "taux_fatigue_pct": rate_t,
                        "ks": fatigue["details"].get("ks"), "kr": fatigue["details"].get("kr"),
                        "plateforme": result["plateforme"], "warnings": result["warnings"],
                    })
                    print("GB4", gb_cm, soil, drain_e, form, rate_t, (result["plateforme"] or {}).get("taux_pct"), flush=True)

    gel_layers = stack_pavement(7000.0, 50.0)
    gel = run_gel_payload({"mode_gel": "simplifie_h9"}, gel_layers)
    drain_thermal = None
    try:
        normative_properties("Materiau drainant")
    except ValueError as exc:
        drain_thermal = str(exc)

    payload = {
        "affaire": "2026-RA-078",
        "trafic": traffic,
        "controle_reglementaire": {
            "ne": (reg.get("results") or {}).get("ne"),
            "epsZ_adm": (reg.get("results") or {}).get("epsZ_adm"),
        },
        "materiaux": {
            "bb": "Dossier : BB 6 cm, classe non précisée. Bornes D.9 BBSG 7 000 et 11 000 MPa, hypothèse.",
            "gnt_base": {"E_MPa": CG1["emax"], "source": "D.1 CG1 Emax et D.2 E=Emax en base souple"},
            "gnt_fondation": {"k": CG1["k"], "emax": CG1["emax"], "source": D1_SOUPLE["source"]},
            "grave_complementaire": {"k": CG3["k"], "emax": CG3["emax"], "statut": "hypothèse CG3, catégorie absente de la G2"},
            "drainant": "modules paramétriques, aucune performance certifiée",
            "poisson": {"valeur": NU, "statut": "hypothèse de calcul, non mesurée"},
            "interfaces": "collé explicite",
        },
        "gnt_critere": gnt_vertical_check_required(famille="souple", ne=ne_05, has_gnt=True),
        "gel": {
            "ok": gel.get("ok"),
            "warnings": gel.get("warnings"),
            "missing": (gel.get("results") or {}).get("missing"),
            "bibliotheque_gel": bibliotheque_vide(),
            "drainant_d16": drain_thermal,
            "ir_gannat": None,
            "verdict": "Vérification au gel non concluante.",
        },
        "inversions_taux": inversions[:30],
        "nb_inversions": len(inversions),
        "rows": [compact(row) if row.get("plateforme") is not None else row for row in rows],
        "minima": minima,
        "gb4": gb_rows,
    }
    (OUT / "resultats.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    with (OUT / "comparatif.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "famille", "sol_mpa", "drain_e_mpa", "drain_cm", "forme_cm", "gnt_base_cm",
            "taux_plateforme_pct", "avis_plateforme", "eps_z_plateforme", "eps_z_arase",
            "volume_drain_m3", "volume_forme_m3", "volume_gnt_m3", "volume_bb_m3",
        ])
        writer.writeheader()
        for item in minima:
            if not item.get("admissible"):
                continue
            writer.writerow({
                "famille": item["famille"],
                "sol_mpa": item["sol_mpa"],
                "drain_e_mpa": item["drain_e_mpa"],
                "drain_cm": item["drain_cm"],
                "forme_cm": item["forme_cm"],
                "gnt_base_cm": item["gnt_base_cm"],
                "taux_plateforme_pct": item["taux_plateforme_pct"],
                "avis_plateforme": item["avis_plateforme"],
                "eps_z_plateforme": item["eps_z_plateforme"],
                "eps_z_arase": item["eps_z_arase"],
                "volume_drain_m3": volume(item["drain_cm"] or 0),
                "volume_forme_m3": volume(item["forme_cm"] or 0),
                "volume_gnt_m3": volume((item["gnt_base_cm"] or 0) + (item.get("gnt_fond_cm") or 0)),
                "volume_bb_m3": volume(6),
            })
    print("WROTE", OUT, "rows", len(rows), "inversions", len(inversions), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise

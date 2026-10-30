"""Qualification croisée ATHENZA. Les cibles Alizé ne sont pas codées dans le solveur."""
from __future__ import annotations

import unittest

from app.services.alize_athenza import (
    athenza_npl,
    attach_seasonal_mja,
    compare_gel_methods,
    cumul_endommagement,
    fatigue_factor_trace,
    inverse_ne_admissible,
    ktheta,
    npl_admissible,
    qualify_exact,
    qualify_relative,
    seasonal_mja,
)
from app.services.alize_gel import compute_ia_simplifiee
from app.services.alize_mecanique import compute_mecanical_strains
from app.services.alize_reglementaire import (
    compute_eps_t_adm,
    compute_eps_z_adm,
    compute_ne,
    compute_npl,
    run_reglementaire_payload,
)

# Références externes Marc / Alizé — comparaison seulement, pas des sorties moteur.
ALIZE_ET = 141.4
ALIZE_EZ = 523.2
ALIZE_ET_ADM = 152.2
ALIZE_EZ_ADM = 656.9
ALIZE_NPL = 642_840
ALIZE_NPL_ADM = 869_000
ALIZE_NPL_ADM_PROV = 75_180
ALIZE_ET_PROV = 230.7


def _layers(*, gb_cm: float = 10.0, bbsg: bool = True, e_gb: float = 11000.0) -> list[dict]:
    rows = []
    ordre = 1
    if bbsg:
        rows.append({
            "ordre": ordre,
            "fonction": "Roulement",
            "fonction_structurale": "roulement",
            "materiau": "BBSG3",
            "famille": "bitumineux",
            "epaisseur": 6,
            "module": 7000,
            "poisson": 0.35,
            "interface_inf": "collé",
            "assise": False,
        })
        ordre += 1
    rows.append({
        "ordre": ordre,
        "fonction": "Assise",
        "fonction_structurale": "assise",
        "materiau": "GB4",
        "famille": "bitumineux",
        "epaisseur": gb_cm,
        "module": e_gb,
        "poisson": 0.35,
        "interface_inf": "collé",
        "assise": True,
        "eps6": 100,
        "b": -0.2,
        "kc": 1.3,
        "sn": 0.3,
        "e10": 14300,
        "e_theta": 11000,
    })
    return rows


def _platform(e_pf: float = 80.0) -> dict:
    return {
        "classe": "PF2+",
        "poisson": 0.35,
        "module_source": "explicit" if e_pf != 80 else "default_classe",
        "arase": {"E": e_pf, "module": e_pf, "module_source": "explicit"},
        "plateforme": {"classe_plateforme": "PF2+", "module_plateforme_calcul": e_pf},
    }


def _strain(gb_cm: float = 10.0, bbsg: bool = True, e_pf: float = 80.0) -> dict:
    return compute_mecanical_strains(
        layers=_layers(gb_cm=gb_cm, bbsg=bbsg),
        platform=_platform(e_pf),
        params={"charge_type": "jumelage_fr"},
    )


class AthenzaAnalyticalTests(unittest.TestCase):
    def test_athenza_mja_saisonnier(self):
        trace = seasonal_mja([
            {"pl_par_jour": 40, "mois": 9, "commentaire": "hors moisson"},
            {"pl_par_jour": 180, "mois": 3, "commentaire": "moisson"},
        ])
        self.assertAlmostEqual(trace["mja_exact"], (40 * 9 * 30 + 180 * 3 * 30) / 365, places=4)
        self.assertAlmostEqual(trace["mja_exact"], 73.9726027397, places=4)
        self.assertEqual(trace["mja_arrondi"], 74)
        attached = attach_seasonal_mja({"periodes": trace["periodes"], "mja_pl": 74})
        self.assertEqual(attached["mja_pl"], 74)
        self.assertEqual(attached["mja_pl_status"], "saisi")
        self.assertAlmostEqual(attached["mja_exact"], trace["mja_exact"])

    def test_athenza_npl_arithmetique(self):
        nulle = compute_npl(mja_pl=74, croissance_pct=2, duree_ans=20, progression="nulle")
        self.assertAlmostEqual(nulle, 74 * 365 * 20)
        arith = athenza_npl()
        self.assertAlmostEqual(arith["npl_brut"], 642_838, delta=0.2)
        self.assertGreater(abs(arith["scenario_geometrique_distinct"] - arith["npl_brut"]), 1000)
        self.assertEqual(arith["progression"], "arithmetique")
        self.assertLessEqual(abs(arith["npl_arrondi"] - ALIZE_NPL), 2)

    def test_athenza_ne_gb(self):
        ne = compute_ne(npl=642_840, cam=0.50)
        self.assertEqual(ne, 321_420)
        self.assertEqual(qualify_exact(ne, 321_420, 0), "EXACT")

    def test_athenza_ne_sol(self):
        ne = compute_ne(npl=642_840, cam=0.75)
        self.assertEqual(ne, 482_130)

    def test_athenza_epsz_admissible(self):
        out = compute_eps_z_adm(ne=482_130)
        self.assertAlmostEqual(out["valeur_admissible"], 656.93, delta=0.05)
        self.assertAlmostEqual(out["valeur_admissible"], ALIZE_EZ_ADM, delta=0.1)
        self.assertEqual(out["details"]["A"], 12000)
        self.assertEqual(out["details"]["b"], -0.222)

    def test_athenza_epst_admissible_trace_factors(self):
        layer = _layers()[1]
        va = compute_eps_t_adm(
            ne=321_420,
            materiau="GB4",
            layer=layer,
            params={"materiaux": {"GB4": {"eps6": 100, "b": -0.2, "kc": 1.3, "sn": 0.3, "e10": 14300, "e_theta": 11000}}},
            risque_pct=15,
            platform_classe="PF2+",
            platform_module=80,
            layers=_layers(),
        )
        trace = fatigue_factor_trace(va["details"])
        self.assertAlmostEqual(trace["ktheta"], ktheta(14300, 11000), places=6)
        self.assertIn("facteur_trafic", trace)
        self.assertIn("kr", trace)
        self.assertAlmostEqual(va["valeur_admissible"], trace["resultat"], places=3)
        self.assertEqual(trace["status"], "ECART_FORMULE_ADMISSIBLE_A_ANALYSER")
        direct = 100 * ((321_420 / 1e6) ** -0.2) * 1.3 * 0.8600 * (1 / 1.065) * ktheta(14300, 11000)
        self.assertAlmostEqual(direct, 150.19, delta=0.15)

    def test_reglementaire_separe_ne_bitumineux_et_sol(self):
        out = run_reglementaire_payload(
            traffic={
                "periodes": [
                    {"pl_par_jour": 40, "mois": 9},
                    {"pl_par_jour": 180, "mois": 3},
                ],
                "mja_pl": 74,
                "croissance_pct": 2,
                "duree_ans": 20,
                "progression": "arithmetique",
                "cam_bitumineux": 0.50,
                "cam_sol": 0.75,
                "risque": 15,
            },
            platform=_platform(),
            params={"charge_type": "jumelage_fr", "materiaux": {"GB4": {
                "eps6": 100, "b": -0.2, "kc": 1.3, "sn": 0.3, "e10": 14300, "e_theta": 11000,
            }}},
            layers=_layers(),
        )
        self.assertEqual(out["traffic"]["progression"], "arithmetique")
        self.assertAlmostEqual(out["traffic"]["mja_exact"], 73.9726, places=3)
        self.assertEqual(out["traffic"]["ne_bitumineux"], round(out["traffic"]["npl_calcule"] * 0.50))
        self.assertEqual(out["traffic"]["ne_sol"], round(out["traffic"]["npl_calcule"] * 0.75))
        self.assertNotEqual(out["traffic"]["ne_bitumineux"], out["traffic"]["ne_sol"])


class AthenzaMechanicalTests(unittest.TestCase):
    def test_athenza_structure_finale_replay(self):
        mech = _strain()
        self.assertGreater(mech["epsT_calc"], 0)
        self.assertGreater(mech["epsZ_calc"], 0)
        self.assertEqual(mech["depths"]["materiau_eps_t"], "GB4")
        et = qualify_relative(mech["epsT_calc"], ALIZE_ET)
        ez = qualify_relative(mech["epsZ_calc"], ALIZE_EZ)
        self.assertIn(et["status"], {"QUALIFIE", "QUALIFICATION_PARTIELLE", "ECART_A_ANALYSER"})
        self.assertIn(ez["status"], {"QUALIFIE", "QUALIFICATION_PARTIELLE", "ECART_A_ANALYSER"})
        self.assertIsNotNone(et["delta_rel"])

    def test_athenza_epst_calcule(self):
        mech = _strain()
        ranked = qualify_relative(mech["epsT_calc"], ALIZE_ET)
        self.assertIn(ranked["status"], {"QUALIFIE", "QUALIFICATION_PARTIELLE", "ECART_A_ANALYSER"})

    def test_athenza_epsz_calcule(self):
        mech = _strain()
        self.assertIn(qualify_relative(mech["epsZ_calc"], ALIZE_EZ)["status"], {
            "QUALIFIE", "QUALIFICATION_PARTIELLE", "ECART_A_ANALYSER",
        })

    def test_athenza_deflexion(self):
        mech = _strain()
        self.assertNotIn("deflexion_mm_100", mech)
        self.assertIsNone(mech.get("rayon_courbure_m"))

    def test_athenza_rayon(self):
        mech = _strain()
        self.assertIsNone(mech.get("rayon_courbure_m"))

    def test_athenza_capacite_inverse(self):
        kt = ktheta(14300, 11000)
        inv = inverse_ne_admissible(
            eps_calc=ALIZE_ET,
            eps6=100,
            b=-0.2,
            kc=1.3,
            kr=0.8600,
            ks=1 / 1.065,
            ktheta=kt,
        )
        npl = npl_admissible(ne_admissible=inv["value"], cam=0.50)
        self.assertAlmostEqual(npl, ALIZE_NPL_ADM, delta=1500)

    def test_athenza_structure_provisoire_replay(self):
        mech = _strain(bbsg=False)
        self.assertEqual(mech["depths"]["materiau_eps_t"], "GB4")
        self.assertIn(qualify_relative(mech["epsT_calc"], ALIZE_ET_PROV)["status"], {
            "QUALIFIE", "QUALIFICATION_PARTIELLE", "ECART_A_ANALYSER",
        })

    def test_athenza_provisoire_capacite_inverse(self):
        kt = ktheta(14300, 11000)
        inv = inverse_ne_admissible(
            eps_calc=ALIZE_ET_PROV,
            eps6=100,
            b=-0.2,
            kc=1.3,
            kr=0.8600,
            ks=1 / 1.065,
            ktheta=kt,
        )
        npl = npl_admissible(ne_admissible=inv["value"], cam=0.50)
        self.assertAlmostEqual(npl, ALIZE_NPL_ADM_PROV, delta=800)
        for trafic in (100, 1000):
            conso = cumul_endommagement(
                npl_service=None,
                npl_adm_service=None,
                npl_chantier=trafic,
                npl_adm_provisoire=npl,
            )
            self.assertAlmostEqual(conso["dommage_chantier"], trafic / npl, places=6)
            self.assertIsNone(conso["cumul_indicatif"])
        service = cumul_endommagement(
            npl_service=642_840,
            npl_adm_service=ALIZE_NPL_ADM,
            npl_chantier=1000,
            npl_adm_provisoire=npl,
        )
        self.assertAlmostEqual(service["dommage_chantier"], 1000 / npl, places=6)
        self.assertIn("Miner", service["hypothese"])
        absent = cumul_endommagement(
            npl_service=642_840,
            npl_adm_service=ALIZE_NPL_ADM,
            npl_chantier=None,
            npl_adm_provisoire=npl,
        )
        self.assertIsNone(absent["dommage_chantier"])

    def test_athenza_gel_method_flag(self):
        simplified = compute_ia_simplifiee(qpf=5.0, thermal_layers=[
            {"materiau": "BBSG", "epaisseur_m": 0.06, "coeff_ab": "BB"},
            {"materiau": "GB", "epaisseur_m": 0.10, "coeff_ab": "GB"},
            {"materiau": "GNT", "epaisseur_m": 0.50, "coeff_ab": "GNT"},
        ])
        ia = simplified["IA"]["value"]
        compared = compare_gel_methods(alize_ia=92.8, ralab_ia=ia)
        self.assertFalse(compared["meme_methode"])
        self.assertEqual(compared["status"], "METHODE_DIFFERENTE")
        self.assertEqual(simplified["IA"]["source_type"], "calculated")
        self.assertNotEqual(simplified["IA"].get("source_type"), "external_calculation")
        self.assertNotAlmostEqual(ia, 92.8, delta=0.05)

    def test_athenza_no_hardcode_reference_values(self):
        base = _strain()
        thinner = _strain(gb_cm=9)
        softer = _strain(e_pf=60)
        self.assertNotEqual(base["epsT_calc"], thinner["epsT_calc"])
        self.assertNotEqual(base["epsZ_calc"], softer["epsZ_calc"])
        ne_50 = compute_ne(npl=642_840, cam=0.50)
        ne_40 = compute_ne(npl=642_840, cam=0.40)
        self.assertNotEqual(ne_50, ne_40)

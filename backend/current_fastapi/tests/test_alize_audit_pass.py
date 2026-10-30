"""Passe audit Cournon/ASELYS : gouvernance, domaine, PF, interfaces, stale.

Aucune recalage du solveur PyMastic / Burmister.
"""

from __future__ import annotations

import unittest

from app.services.alize_coherence import (
    DOMAIN_UNAVAILABLE_MESSAGE,
    QUALIFICATION_EXCLUDED_CALCULATION_IDS,
    calculation_input_signature,
    guard_no_layer_fusion,
    is_qualification_excluded,
    reconcile_result_status,
    resolve_dimensioning_domain,
    stamp_current_results,
)
from app.services.alize_mecanique import run_complet_payload
from app.services.alize_reglementaire import (
    KS_RULESET_NF_P98_086,
    _pf_classe_key,
    extract_platform_levels,
    ks_for_platform,
    material_params,
    normalize_interface_type,
    resolve_fonction_structurale,
    resolve_layer_interfaces,
    resolve_platform_young_e,
    run_reglementaire_payload,
)
from app.services.alize_riom_case import RIOM_TRAFFIC, riom_gel, riom_layers, riom_params, riom_platform


COURNON_TRAFFIC = {
    "mja_pl": 200,
    "croissance_pct": 0,
    "duree_ans": 20,
    "cam": 1.0,
    "risque": 5,
    "progression": "geometrique",
}
COURNON_PARAMS = {
    "charge_type": "jumelage_fr",
    "temperature": 15,
    "norme": "NF P98-086",
    "materiaux": {"GB4": {"eps6": 111, "e10": 18200, "e_theta": 14600, "kc": 1.3, "sn": 0.3, "b": -0.2}},
}


def cournon_layers(h_cm: float, e_gb: float = 14600) -> list[dict]:
    return [
        {
            "ordre": 1,
            "fonction": "Roulement",
            "fonction_structurale": "roulement",
            "materiau": "BBSG3",
            "famille": "bitumineux",
            "epaisseur": 5,
            "module": 7000,
            "poisson": 0.35,
            "interface_inf": "collé",
            "assise": False,
        },
        {
            "ordre": 2,
            "fonction": "Assise",
            "fonction_structurale": "assise",
            "materiau": "GB4",
            "famille": "bitumineux",
            "epaisseur": h_cm,
            "module": e_gb,
            "poisson": 0.35,
            "interface_inf": "collé",
            "assise": True,
        },
    ]


def cournon_platform(classe, e):
    return {
        "arase": {"E": e, "module": e, "module_source": "explicit"},
        "plateforme": {
            "classe_plateforme": classe,
            "classe_plateforme_visee": classe,
            "module_plateforme_calcul": e,
        },
        "module_source": "explicit",
        "poisson": 0.35,
    }


class LegacyPlatformTests(unittest.TestCase):
    def test_legacy_classe_migrates_to_classe_plateforme(self):
        levels = extract_platform_levels({"classe": "PF2", "arase": {"E": 50}})
        self.assertEqual(levels["classe_plateforme"], "PF2")
        self.assertEqual(levels["classe_plateforme_source"], "legacy_alias")
        self.assertEqual(levels["legacy_classe_raw"], "PF2")
        ks = ks_for_platform(classe_plateforme=levels["classe_plateforme"])
        self.assertAlmostEqual(ks["ks"], 1.0 / 1.1)
        self.assertNotIn("classe=", str(ks.get("ks_input") or "").replace("classe_plateforme", ""))

    def test_ks_does_not_read_legacy_alias_directly(self):
        info = ks_for_platform(classe_plateforme=None, module_plateforme_calcul=None)
        self.assertIsNone(info["ks"])
        out = run_reglementaire_payload(
            traffic={"mja_pl": 200, "duree_ans": 20, "cam": 1, "risque": 5},
            platform={"classe": "PF2", "arase": {"E": 50, "module": 50, "module_source": "explicit"}},
            params={"charge_type": "jumelage_fr", "materiaux": COURNON_PARAMS["materiaux"]},
            layers=cournon_layers(12),
        )
        self.assertTrue(any("legacy_alias" in w for w in out.get("warnings") or []), out.get("warnings"))
        self.assertEqual(out["params"].get("classe_plateforme"), "PF2")
        self.assertEqual(out["params"].get("classe_plateforme_source"), "legacy_alias")


class Pf2PlusTests(unittest.TestCase):
    def test_pf2_plus_is_not_pf2(self):
        self.assertEqual(_pf_classe_key("PF2"), "PF2")
        self.assertEqual(_pf_classe_key("PF2+"), "PF2+")
        self.assertEqual(_pf_classe_key("PF2PLUS"), "PF2+")
        self.assertEqual(_pf_classe_key("PF2QS"), "PF2QS")
        self.assertNotEqual(_pf_classe_key("PF2+"), "PF2")

    def test_pf2_plus_without_e_defaults_to_80(self):
        out = resolve_platform_young_e({"classe": "PF2+"})
        self.assertAlmostEqual(out["E"], 80.0)
        self.assertEqual(out["platform_E_status"], "default")
        self.assertEqual(out["platform_E_source_type"], "default_classe")
        self.assertEqual(out["platform_E_source_reference"], "PF2+/PF2QS")
        self.assertEqual(out["pf2_family_key"], "PF2+")
        info = ks_for_platform(classe_plateforme="PF2+")
        self.assertAlmostEqual(info["ks"], 1.0 / 1.065)
        levels = extract_platform_levels({"classe": "PF2+"})
        self.assertEqual(levels["classe_plateforme"], "PF2+")
        self.assertEqual(levels["classe_plateforme_source"], "legacy_alias")

    def test_pf2qs_without_e_defaults_to_80(self):
        out = resolve_platform_young_e({"plateforme": {"classe_plateforme": "PF2QS"}})
        self.assertAlmostEqual(out["E"], 80.0)
        self.assertEqual(out["platform_E_status"], "default")
        self.assertEqual(out["platform_E_source_reference"], "PF2+/PF2QS")
        self.assertEqual(out["pf2_family_key"], "PF2QS")
        info = ks_for_platform(classe_plateforme="PF2QS")
        self.assertAlmostEqual(info["ks"], 1.0 / 1.065)

    def test_pf2_plus_engineer_90_is_traced_override(self):
        out = resolve_platform_young_e({
            "classe": "PF2+",
            "arase": {"E": 90, "module_source": "explicit"},
            "module_source": "explicit",
            "plateforme": {"classe_plateforme": "PF2+", "module_plateforme_calcul": 90},
        })
        self.assertAlmostEqual(out["E"], 90.0)
        self.assertEqual(out["platform_E_status"], "override_ingenieur")
        self.assertEqual(out["platform_E_source_type"], "engineer_override")
        self.assertEqual(out["classe_plateforme"], "PF2+")
        self.assertNotEqual(out["classe_plateforme"], "PF2")
        self.assertTrue(any("80" in w for w in out["warnings"]))
        info = ks_for_platform(module_plateforme_calcul=90)
        self.assertAlmostEqual(info["ks"], 1.0 / 1.065)
        self.assertIn("80 ≤ E < 120", info["ks_rule"])

    def test_pf2_plus_engineer_60_uses_e_band(self):
        out = resolve_platform_young_e({
            "classe": "PF2+",
            "arase": {"E": 60, "module_source": "explicit"},
            "module_source": "explicit",
            "plateforme": {"classe_plateforme": "PF2+", "module_plateforme_calcul": 60},
        })
        self.assertAlmostEqual(out["E"], 60.0)
        self.assertEqual(out["platform_E_status"], "override_ingenieur")
        self.assertEqual(out["classe_plateforme"], "PF2+")
        self.assertTrue(any("diffère du défaut" in w for w in out["warnings"]))
        info = ks_for_platform(module_plateforme_calcul=60)
        self.assertAlmostEqual(info["ks"], 1.0 / 1.1)
        self.assertIn("50 ≤ E < 80", info["ks_rule"])

    def test_reglementaire_override_ks_follows_retained_e(self):
        out = run_reglementaire_payload(
            traffic=COURNON_TRAFFIC,
            platform={
                "classe": "PF2+",
                "arase": {"E": 60, "module": 60, "module_source": "explicit"},
                "plateforme": {"classe_plateforme": "PF2+", "module_plateforme_calcul": 60},
                "module_source": "explicit",
            },
            params=COURNON_PARAMS,
            layers=cournon_layers(12),
        )
        self.assertAlmostEqual(out["params"]["platform_E"], 60.0)
        self.assertEqual(out["params"]["platform_E_status"], "override_ingenieur")
        self.assertEqual(out["params"]["classe_plateforme"], "PF2+")
        self.assertAlmostEqual(out["params"]["ks"]["ks"], 1.0 / 1.1)
        self.assertEqual(out["params"]["ks"]["platform_E_status"], "override_ingenieur")


class InterfaceTests(unittest.TestCase):
    def test_empty_interface_is_unknown(self):
        gb = {"materiau": "GB4", "famille": "bitumineux"}
        pf = {"famille": "plateforme", "materiau": "PF2"}
        self.assertEqual(normalize_interface_type(None, gb, pf), "unknown")
        self.assertEqual(normalize_interface_type("", gb, pf), "unknown")
        self.assertEqual(normalize_interface_type("collé", gb, pf), "collé")

    def test_unknown_interface_blocks_mechanical(self):
        layers = cournon_layers(12)
        layers[1]["interface_inf"] = ""
        layers[0]["interface_inf"] = None
        info = resolve_layer_interfaces(layers)
        self.assertTrue(info["unknown_blocks_calculation"])
        self.assertEqual(info["interfaces"][0]["status"], "unknown")
        out = run_complet_payload(
            traffic=COURNON_TRAFFIC,
            platform=cournon_platform("PF2qs", 80),
            params=COURNON_PARAMS,
            layers=layers,
        )
        self.assertFalse(out["ok"])
        joined = " ".join(out.get("warnings") or [])
        self.assertIn("Interface unknown", joined)
        self.assertNotIn("CAM manquant", joined)
        self.assertIsNone((out.get("results") or {}).get("epsZ_calc"))
        self.assertNotIn("mecanique_report", out.get("results") or {})


class DomainTests(unittest.TestCase):
    def test_airport_flexible_does_not_launch_pymastic(self):
        layers = [
            {
                "ordre": 1,
                "fonction": "Roulement",
                "materiau": "BBA",
                "famille": "bitumineux",
                "epaisseur": 5,
                "module": 5400,
                "poisson": 0.35,
                "interface_inf": "collé",
            },
            {
                "ordre": 2,
                "fonction": "Assise",
                "materiau": "GB",
                "famille": "bitumineux",
                "epaisseur": 8,
                "module": 9000,
                "poisson": 0.35,
                "interface_inf": "collé",
            },
        ]
        traffic = {"traffic_type": "aeronautique", "aeronefs": [{"type": "A320"}]}
        info = resolve_dimensioning_domain(traffic=traffic, layers=layers)
        self.assertEqual(info["dimensioning_domain"], "airport_flexible")
        out = run_complet_payload(
            traffic=traffic,
            platform=cournon_platform("PF2", 50),
            params={"charge_type": "jumelage_fr"},
            layers=layers,
        )
        self.assertFalse(out["ok"])
        joined = " ".join(out.get("warnings") or [])
        self.assertIn(DOMAIN_UNAVAILABLE_MESSAGE, joined)
        self.assertIn("airport_flexible", joined)
        self.assertNotIn("CAM absent", joined)
        self.assertNotIn("CAM manquant", joined)
        self.assertIsNone((out.get("results") or {}).get("epsZ_calc"))
        self.assertEqual(out["results"].get("dimensioning_domain"), "airport_flexible")

    def test_rigid_does_not_launch_pymastic(self):
        layers = [
            {
                "ordre": 1,
                "fonction": "Dalles",
                "materiau": "BC6",
                "famille": "beton",
                "epaisseur": 20,
                "module": 30000,
                "poisson": 0.25,
                "interface_inf": "collé",
            }
        ]
        info = resolve_dimensioning_domain(layers=layers, traffic={"cam": 1, "mja_pl": 100, "duree_ans": 20})
        self.assertEqual(info["dimensioning_domain"], "rigid")
        out = run_complet_payload(
            traffic={"mja_pl": 100, "duree_ans": 20, "cam": 1, "risque": 5},
            platform=cournon_platform("PF3", 120),
            params={"charge_type": "jumelage_fr"},
            layers=layers,
        )
        self.assertFalse(out["ok"])
        joined = " ".join(out.get("warnings") or [])
        self.assertIn(DOMAIN_UNAVAILABLE_MESSAGE, joined)
        self.assertIn("rigid", joined)
        self.assertNotIn("CAM absent", joined)
        self.assertIsNone((out.get("results") or {}).get("epsZ_calc"))

    def test_aselys_rigid_is_airport_rigid(self):
        layers = [
            {
                "ordre": 1,
                "materiau": "BC6",
                "fonction": "Dalles",
                "epaisseur": 25,
                "module": 30000,
                "interface_inf": "collé",
            }
        ]
        traffic = {"traffic_type": "aeronautique", "aeronefs": [{"type": "B737"}]}
        info = resolve_dimensioning_domain(traffic=traffic, layers=layers)
        self.assertEqual(info["dimensioning_domain"], "airport_rigid")
        out = run_complet_payload(traffic=traffic, platform={}, params={}, layers=layers)
        self.assertFalse(out["ok"])
        self.assertIn(DOMAIN_UNAVAILABLE_MESSAGE, " ".join(out.get("warnings") or []))
        self.assertEqual(out["results"].get("dimensioning_domain"), "airport_rigid")
        layers = [
            {
                "ordre": 1,
                "fonction": "Dalles",
                "materiau": "BC6",
                "famille": "beton",
                "epaisseur": 20,
                "module": 30000,
                "poisson": 0.25,
                "interface_inf": "collé",
            }
        ]
        info = resolve_dimensioning_domain(layers=layers, traffic={"cam": 1, "mja_pl": 100, "duree_ans": 20})
        self.assertEqual(info["dimensioning_domain"], "rigid")
        out = run_complet_payload(
            traffic={"mja_pl": 100, "duree_ans": 20, "cam": 1, "risque": 5},
            platform=cournon_platform("PF3", 120),
            params={"charge_type": "jumelage_fr"},
            layers=layers,
        )
        self.assertFalse(out["ok"])
        joined = " ".join(out.get("warnings") or [])
        self.assertIn(DOMAIN_UNAVAILABLE_MESSAGE, joined)
        self.assertIn("rigid", joined)
        self.assertNotIn("E manquant", joined)
        self.assertIsNone((out.get("results") or {}).get("epsZ_calc"))


class FonctionStructuraleTests(unittest.TestCase):
    def test_fondation_is_not_assise(self):
        self.assertEqual(resolve_fonction_structurale({"fonction": "Fondation"}), "fondation")
        self.assertEqual(resolve_fonction_structurale({"fonction_structurale": "fondation"}), "fondation")
        self.assertNotEqual(resolve_fonction_structurale({"fonction": "Fondation"}), "assise")

    def test_gb4_assise_computes_eps_t_when_complete(self):
        out = run_complet_payload(
            traffic=COURNON_TRAFFIC,
            platform=cournon_platform("PF2qs", 80),
            params=COURNON_PARAMS,
            layers=cournon_layers(12),
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        self.assertIsNotNone(out["results"].get("epsT_adm"))
        self.assertIsNotNone(out["results"].get("epsT_calc"))
        self.assertGreater(out["results"]["epsT_calc"], 0)
        depths = (out["results"].get("mecanique_report") or {}).get("depths") or {}
        self.assertEqual(depths.get("materiau_eps_t"), "GB4")

    def test_incomplete_fatigue_is_not_calculable(self):
        layer = {
            "materiau": "EME classe 2",
            "fonction_structurale": "assise",
            "famille": "bitumineux",
            "epaisseur": 10,
            "module": 14000,
        }
        mp = material_params(layer["materiau"], layer, {})
        self.assertEqual(mp.get("identite"), "EME2")
        self.assertFalse(mp.get("_fatigue_complete"))
        self.assertIsNone(mp.get("eps6"))
        out = run_reglementaire_payload(
            traffic=COURNON_TRAFFIC,
            platform=cournon_platform("PF2qs", 80),
            params={"charge_type": "jumelage_fr"},
            layers=[
                {
                    "ordre": 1,
                    "fonction": "Assise",
                    "fonction_structurale": "assise",
                    "materiau": "EME classe 2",
                    "famille": "bitumineux",
                    "epaisseur": 10,
                    "module": 14000,
                    "poisson": 0.35,
                    "interface_inf": "collé",
                    "assise": True,
                }
            ],
        )
        joined = " ".join(out.get("warnings") or [])
        self.assertIn("VERIFICATION FATIGUE NON CALCULABLE", joined)
        self.assertIsNone((out.get("results") or {}).get("epsT_adm"))


class EmeAliasTests(unittest.TestCase):
    def test_eme_classe_2_identity_without_invented_params(self):
        mp = material_params("EME classe 2")
        self.assertEqual(mp.get("identite"), "EME2")
        self.assertTrue(mp.get("_identity_only"))
        self.assertFalse(mp.get("_fatigue_complete"))
        for key in ("eps6", "b", "kc", "sn"):
            self.assertIsNone(mp.get(key))
        self.assertIsNone(mp.get("e10"))
        self.assertIsNone(mp.get("e_theta"))


class LayerFusionTests(unittest.TestCase):
    def test_does_not_merge_9_plus_10(self):
        layers = [
            {"ordre": 1, "materiau": "GNT", "fonction": "fondation", "epaisseur": 9, "module": 200, "interface_inf": "aucune", "famille": "GNT/Sols"},
            {"ordre": 2, "materiau": "GNT", "fonction": "fondation", "epaisseur": 10, "module": 200, "interface_inf": "aucune", "famille": "GNT/Sols"},
        ]
        kept = guard_no_layer_fusion(layers)
        self.assertEqual(len(kept), 2)
        self.assertEqual([c["epaisseur"] for c in kept], [9, 10])


class ResultCoherenceTests(unittest.TestCase):
    def _base_out(self, e_gb=14000, h=12):
        return run_complet_payload(
            traffic=COURNON_TRAFFIC,
            platform=cournon_platform("PF2qs", 80),
            params=COURNON_PARAMS,
            layers=cournon_layers(h, e_gb),
        )

    def test_module_change_marks_stale(self):
        out = self._base_out(e_gb=14000)
        self.assertTrue(out["ok"], out.get("warnings"))
        self.assertEqual(out["results"]["result_status"], "current")
        new_sig = calculation_input_signature(
            traffic=out["traffic"],
            platform=cournon_platform("PF2qs", 80),
            params=out["params"],
            layers=cournon_layers(12, 14600),
        )
        reconciled = reconcile_result_status(out["results"], current_signature=new_sig)
        self.assertEqual(reconciled["result_status"], "stale")
        self.assertNotEqual(out["results"]["calculation_input_signature"], new_sig)

    def test_thickness_change_marks_stale(self):
        out = self._base_out(e_gb=14600, h=12)
        self.assertEqual(out["results"]["result_status"], "current")
        new_sig = calculation_input_signature(
            traffic=out["traffic"],
            platform=cournon_platform("PF2qs", 80),
            params=out["params"],
            layers=cournon_layers(11, 14600),
        )
        reconciled = reconcile_result_status(out["results"], current_signature=new_sig)
        self.assertEqual(reconciled["result_status"], "stale")

    def test_unchanged_inputs_remain_current(self):
        out = self._base_out(e_gb=14600, h=12)
        same = calculation_input_signature(
            traffic=out["traffic"],
            platform=cournon_platform("PF2qs", 80),
            params=out["params"],
            layers=cournon_layers(12, 14600),
        )
        reconciled = reconcile_result_status(out["results"], current_signature=same)
        self.assertEqual(reconciled["result_status"], "current")
        self.assertEqual(out["results"]["calculation_input_signature"], same)

    def test_missing_signature_is_legacy(self):
        results = stamp_current_results({"epsZ_calc": 400, "epsZ_adm": 500}, signature="abc")
        results.pop("calculation_input_signature")
        results.pop("mechanical_input_signature", None)
        reconciled = reconcile_result_status(results, current_signature="abc")
        self.assertEqual(reconciled["result_status"], "legacy")


class BenchmarkExclusionTests(unittest.TestCase):
    def test_id_23_excluded(self):
        self.assertIn(23, QUALIFICATION_EXCLUDED_CALCULATION_IDS)
        self.assertTrue(is_qualification_excluded(23))
        self.assertFalse(is_qualification_excluded(43))


class RiomUnchangedTests(unittest.TestCase):
    def test_riom_ez_unchanged(self):
        out = run_complet_payload(
            traffic=RIOM_TRAFFIC,
            platform=riom_platform(),
            params=riom_params(),
            layers=riom_layers(eeq_mpa=150),
            gel=riom_gel(),
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        self.assertAlmostEqual(out["results"]["epsZ_calc"], 678.07, places=2)
        self.assertAlmostEqual(out["results"]["epsZ_adm"], 698.799, delta=0.01)
        self.assertIsNone((out["results"].get("ks") or {}).get("ks"))


class CournonUnchangedTests(unittest.TestCase):
    def test_e2_e3_f1_not_recaled(self):
        cases = (
            ("E2", 12, "PF2qs", 80, 109.65, 108.404, 421.75, 513.683),
            ("E3", 11, "PF2qs", 80, 119.16, 109.481, 464.69, 513.683),
            ("F1", 12, None, 90, 106.51, 108.404, 402.03, 513.683),
        )
        for name, h, classe, e, et, et_adm, ez, ez_adm in cases:
            out = run_complet_payload(
                traffic=COURNON_TRAFFIC,
                platform=cournon_platform(classe, e),
                params=COURNON_PARAMS,
                layers=cournon_layers(h),
            )
            self.assertTrue(out["ok"], f"{name} {out.get('warnings')}")
            self.assertAlmostEqual(out["results"]["epsT_calc"], et, places=2, msg=name)
            self.assertAlmostEqual(out["results"]["epsT_adm"], et_adm, places=3, msg=name)
            self.assertAlmostEqual(out["results"]["epsZ_calc"], ez, places=2, msg=name)
            self.assertAlmostEqual(out["results"]["epsZ_adm"], ez_adm, places=3, msg=name)

    def test_ks_ruleset_verified_against_2019_c2(self):
        self.assertEqual(KS_RULESET_NF_P98_086["status"], "verified_against_NF_P98_086_2019_C2")
        self.assertEqual(KS_RULESET_NF_P98_086["table"], "C.2")
        bands = KS_RULESET_NF_P98_086["by_E_bands"]
        self.assertAlmostEqual(bands[0]["ks"], 1.0 / 1.2)
        self.assertAlmostEqual(bands[1]["ks"], 1.0 / 1.1)
        self.assertAlmostEqual(bands[2]["ks"], 1.0 / 1.065)
        self.assertAlmostEqual(bands[3]["ks"], 1.0)

    def test_gtlh_not_assimilated_to_gnt(self):
        from app.services.alize_reglementaire import is_unbound_layer

        self.assertFalse(is_unbound_layer({"materiau": "GTLH", "fonction": "fondation"}))
        info = resolve_dimensioning_domain(
            layers=[{"materiau": "GTLH", "fonction": "fondation", "epaisseur": 20}],
        )
        self.assertEqual(info["dimensioning_domain"], "road_semirigid")


class NoSilentCopyTests(unittest.TestCase):
    def test_stamp_fields_present(self):
        out = run_complet_payload(
            traffic=COURNON_TRAFFIC,
            platform=cournon_platform("PF2qs", 80),
            params=COURNON_PARAMS,
            layers=cournon_layers(12),
        )
        r = out["results"]
        self.assertEqual(r["result_status"], "current")
        self.assertTrue(r.get("calculation_input_signature"))
        self.assertTrue(r.get("calculated_at"))
        self.assertEqual(r.get("engine_version"), "ralab_complet_v1")
        self.assertEqual(r.get("dimensioning_domain"), "road_flexible")


if __name__ == "__main__":
    unittest.main()

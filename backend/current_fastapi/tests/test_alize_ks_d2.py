"""ks — Tableau D.2 NF P98-086:2011 (bandes E) + structure à assise bitumineuse.

RIOM n'est pas le cas d'apprentissage : pas d'assise liée, ks resté None.
Les valeurs D.2 ne sont pas recalées. Édition 2019 : page non recoupée.
"""

from __future__ import annotations

import unittest

from app.services.alize_mecanique import run_complet_payload
from app.services.alize_reglementaire import (
    KS_RULESET_NF_P98_086,
    fatigue_role_applies,
    index_of_layer_resting_on_platform,
    ks_applies_to_layer,
    ks_for_platform,
    run_reglementaire_payload,
)


GB_TRAFFIC = {
    "mja_pl": 150,
    "duree_ans": 20,
    "croissance_pct": 0,
    "cam": 0.8,
    "risque": 5,
    "progression": "geometrique",
}

GB_PARAMS = {
    "charge_type": "jumelage_fr",
    "norme": "NF P98-086",
    "materiaux": {
        "GB3": {"eps6": 100, "b": -0.2, "kc": 1.3, "sn": 0.30, "e10": 9000, "e_theta": 9000},
        "GB4": {"eps6": 100, "b": -0.2, "kc": 1.3, "sn": 0.30, "e10": 11000, "e_theta": 11000},
    },
}


def gb_layers() -> list[dict]:
    return [
        {
            "ordre": 1,
            "fonction": "Roulement",
            "fonction_structurale": "roulement",
            "materiau": "BBSG3",
            "famille": "bitumineux",
            "epaisseur": 5,
            "unite": "cm",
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
            "epaisseur": 8,
            "unite": "cm",
            "module": 11000,
            "poisson": 0.35,
            "interface_inf": "collé",
            "assise": True,
        },
    ]


def gb_platform_pf2() -> dict:
    return {
        "arase": {"E": 50, "module": 50, "module_source": "catalogue_accepte"},
        "plateforme": {
            "classe_plateforme": "PF2",
            "classe_plateforme_visee": "PF2",
            "module_plateforme_calcul": 50,
        },
        "module_source": "catalogue_accepte",
        "poisson": 0.35,
    }


class TableauD2BandTests(unittest.TestCase):
    def test_ruleset_is_2019_annexe_c2(self):
        self.assertEqual(KS_RULESET_NF_P98_086["status"], "verified_against_NF_P98_086_2019_C2")
        self.assertEqual(KS_RULESET_NF_P98_086["edition_2019"], "verified_against_NF_P98_086_2019")
        self.assertEqual(KS_RULESET_NF_P98_086["table"], "C.2")
        self.assertIn("2019", KS_RULESET_NF_P98_086["source"])

    def test_e_bands_matrix(self):
        cases = (
            (30.0, 1.0 / 1.2),
            (49.9, 1.0 / 1.2),
            (50.0, 1.0 / 1.1),
            (79.9, 1.0 / 1.1),
            (80.0, 1.0 / 1.065),
            (119.9, 1.0 / 1.065),
            (120.0, 1.0),
            (200.0, 1.0),
        )
        for e_mpa, ks in cases:
            info = ks_for_platform(module_plateforme_calcul=e_mpa)
            self.assertAlmostEqual(info["ks"], ks, places=6, msg=f"E={e_mpa}")
            self.assertNotIn("arase", str(info.get("ks_input") or ""))

    def test_classe_is_shortcut_via_conventional_e(self):
        expected = {
            "PF1": 1.0 / 1.2,
            "PF2": 1.0 / 1.1,
            "PF2qs": 1.0 / 1.065,
            "PF3": 1.0,
            "PF4": 1.0,
        }
        for classe, ks in expected.items():
            info = ks_for_platform(classe_plateforme=classe)
            self.assertAlmostEqual(info["ks"], ks, places=6, msg=classe)
            self.assertIn("classe", info["ks_rule"])
            self.assertIn("E conv.", info["ks_rule"])

    def test_absent_inputs_yield_none(self):
        info = ks_for_platform()
        self.assertIsNone(info["ks"])

    def test_classe_wins_over_conflicting_module(self):
        info = ks_for_platform(classe_plateforme="PF2qs", module_plateforme_calcul=30)
        self.assertAlmostEqual(info["ks"], 1.0 / 1.065)
        self.assertIn("ks_conflict", info)

    def test_visee_is_not_an_input(self):
        info = ks_for_platform(classe_plateforme=None, module_plateforme_calcul=None)
        self.assertIsNone(info["ks"])


class KsLayerOnPlatformTests(unittest.TestCase):
    def test_gb4_rests_on_platform(self):
        layers = gb_layers()
        self.assertFalse(fatigue_role_applies(layers[0]))
        self.assertTrue(fatigue_role_applies(layers[1]))
        self.assertEqual(index_of_layer_resting_on_platform(layers), 1)
        self.assertFalse(ks_applies_to_layer(layers, layers[0]))
        self.assertTrue(ks_applies_to_layer(layers, layers[1]))

    def test_upper_assise_does_not_take_d2_ks(self):
        layers = [
            {
                "ordre": 1,
                "fonction": "Assise",
                "fonction_structurale": "assise",
                "materiau": "GB3",
                "famille": "bitumineux",
                "epaisseur": 6,
                "module": 9000,
                "assise": True,
            },
            {
                "ordre": 2,
                "fonction": "Assise",
                "fonction_structurale": "assise",
                "materiau": "GB4",
                "famille": "bitumineux",
                "epaisseur": 8,
                "module": 11000,
                "assise": True,
            },
        ]
        out = run_reglementaire_payload(
            traffic=GB_TRAFFIC,
            platform=gb_platform_pf2(),
            params=GB_PARAMS,
            layers=layers,
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        crits = [c for c in out["criteria"] if c["critere"] == "fatigue_epsilonT"]
        self.assertEqual({c["materiau"] for c in crits}, {"GB3", "GB4"})
        by_mat = {c["materiau"]: c for c in crits}
        self.assertIn("ks=1 hors PF", by_mat["GB3"]["commentaire"])
        self.assertIn("couche sur PF", by_mat["GB4"]["commentaire"])
        gb4_va = next(c for c in out["report"]["criteria"] if c.get("materiau") == "GB4" and c.get("type") == "epsilonT")
        gb3_va = next(c for c in out["report"]["criteria"] if c.get("materiau") == "GB3" and c.get("type") == "epsilonT")
        self.assertAlmostEqual(gb4_va["details"]["ks"], 1.0 / 1.1, places=5)
        self.assertAlmostEqual(gb3_va["details"]["ks"], 1.0, places=5)
        self.assertTrue(gb4_va["details"]["ks_on_platform_layer"])
        self.assertFalse(gb3_va["details"]["ks_on_platform_layer"])


class GbAssiseStructureTests(unittest.TestCase):
    def test_roulement_bbsg_no_fatigue_gb4_has_ks_pf2(self):
        out = run_reglementaire_payload(
            traffic=GB_TRAFFIC,
            platform=gb_platform_pf2(),
            params=GB_PARAMS,
            layers=gb_layers(),
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        ks = (out.get("params") or {}).get("ks") or {}
        self.assertAlmostEqual(ks.get("ks"), 1.0 / 1.1, places=5)
        self.assertEqual(out["params"].get("ks_layer"), "GB4")
        self.assertEqual(out["params"].get("classe_plateforme"), "PF2")
        crits = [c for c in out["criteria"] if c["critere"] == "fatigue_epsilonT"]
        self.assertEqual([c["materiau"] for c in crits], ["GB4"])
        self.assertAlmostEqual(out["results"]["epsT_adm"], crits[0]["valeur_admissible"])

    def test_visee_without_calcul_does_not_create_ks(self):
        platform = {
            "arase": {"E": 50, "module": 50, "module_source": "explicit"},
            "plateforme": {
                "classe_plateforme": None,
                "classe_plateforme_visee": "PF2",
                "module_plateforme_calcul": None,
            },
            "module_source": "explicit",
            "poisson": 0.35,
        }
        out = run_reglementaire_payload(
            traffic=GB_TRAFFIC,
            platform=platform,
            params=GB_PARAMS,
            layers=gb_layers(),
        )
        self.assertIsNone((out.get("params") or {}).get("ks", {}).get("ks"))
        self.assertTrue(any("ks absent" in w or "ks non déterminé" in w for w in out.get("warnings") or []))

    def test_complet_gb_produces_eps_t_at_gb4_base(self):
        out = run_complet_payload(
            layers=gb_layers(),
            traffic=GB_TRAFFIC,
            platform=gb_platform_pf2(),
            params=GB_PARAMS,
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        self.assertEqual(out["results"].get("ks_layer"), "GB4")
        self.assertAlmostEqual((out["results"].get("ks") or {}).get("ks"), 1.0 / 1.1, places=5)
        self.assertIsNotNone(out["results"].get("epsT_adm"))
        self.assertIsNotNone(out["results"].get("epsT_calc"))
        self.assertGreater(out["results"]["epsT_calc"], 0)
        depths = (out["results"].get("mecanique_report") or {}).get("depths") or {}
        self.assertEqual(depths.get("materiau_eps_t"), "GB4")


if __name__ == "__main__":
    unittest.main()

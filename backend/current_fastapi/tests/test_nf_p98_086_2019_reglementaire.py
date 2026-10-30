"""Chaîne réglementaire NF P98-086:2019 — Sh, kr, ks, kθ, εz. Le noyau mécanique n'est pas modifié."""

from __future__ import annotations

import math
import unittest

from app.services.alize_material_catalog import prepare_characterization
from app.services.alize_mecanique import compute_mecanical_strains
from app.services.alize_reglementaire import (
    compute_delta,
    compute_eps_t_adm,
    compute_eps_z_adm,
    compute_kr,
    compute_sh_m,
    ks_for_platform,
    risk_u,
)


class ShEquationD3Tests(unittest.TestCase):
    def test_plateaus_and_ramp(self):
        expected = {
            0.08: 0.010,
            0.10: 0.010,
            0.14: 0.022,
            0.15: 0.025,
            0.16: 0.025,
            0.20: 0.025,
        }
        for h_m, sh in expected.items():
            self.assertAlmostEqual(compute_sh_m(epaisseur_m=h_m), sh, places=6, msg=h_m)

    def test_pf2qs_reglage_is_not_automatic(self):
        self.assertAlmostEqual(compute_sh_m(epaisseur_m=0.20), 0.025, places=6)
        self.assertAlmostEqual(
            compute_sh_m(epaisseur_m=0.20, reglage_pf2qs=True),
            0.015,
            places=6,
        )


class KrEquation11Tests(unittest.TestCase):
    def test_u_at_10_percent_is_signed(self):
        self.assertAlmostEqual(risk_u(10), -1.282, places=6)

    def test_gb4_14_and_16_cm(self):
        for h_m, sh in ((0.14, 0.022), (0.16, 0.025)):
            self.assertAlmostEqual(compute_sh_m(epaisseur_m=h_m), sh, places=6)
            delta = math.sqrt(0.30 ** 2 + (2.0 * sh / 0.20) ** 2)
            expected = 10 ** (-(-1.282) * (-0.20) * delta)
            got = compute_kr(risque_pct=10, b=-0.20, sn=0.30, sh_m=sh)
            self.assertAlmostEqual(got, expected, places=8, msg=h_m)
            self.assertLess(got, 1.0)
            self.assertAlmostEqual(compute_delta(sn=0.30, b=-0.20, sh_m=sh), delta, places=8)

    def test_16_cm_differs_from_the_old_unbounded_formula(self):
        old_sh = 0.3 * 0.16 - 0.02
        new_sh = compute_sh_m(epaisseur_m=0.16)
        old_kr = 10 ** (-1.282 * 0.20 * math.sqrt(0.30 ** 2 + (2.0 * old_sh / 0.20) ** 2))
        new_kr = compute_kr(risque_pct=10, b=-0.20, sn=0.30, sh_m=new_sh)
        self.assertNotAlmostEqual(old_kr, new_kr, places=4)
        self.assertGreater(new_kr, old_kr)


class KsAnnexeC2Tests(unittest.TestCase):
    def test_bands_match_table_c2(self):
        self.assertAlmostEqual(ks_for_platform(module_plateforme_calcul=49.9)["ks"], 1 / 1.2)
        self.assertAlmostEqual(ks_for_platform(module_plateforme_calcul=50)["ks"], 1 / 1.1)
        self.assertAlmostEqual(ks_for_platform(module_plateforme_calcul=80)["ks"], 1 / 1.065)
        self.assertAlmostEqual(ks_for_platform(module_plateforme_calcul=120)["ks"], 1.0)

    def test_ks_uses_the_unbound_layer_directly_below(self):
        layers = [
            {"ordre": 1, "materiau": "GB4", "fonction": "Assise", "epaisseur": 14, "module": 11000,
             "famille": "bitumineux", "eps6": 100, "b": -0.2, "kc": 1.3, "sn": 0.3, "e10": 14300, "e_theta": 11000},
            {"ordre": 2, "materiau": "GNT", "fonction": "fondation", "epaisseur": 20, "module": 200, "famille": "GNT/Sols"},
        ]
        gb4 = layers[0]
        va = compute_eps_t_adm(
            ne=1_000_000,
            materiau="GB4",
            layer=gb4,
            params={},
            risque_pct=10,
            platform_classe="PF2",
            platform_module=50,
            layers=layers,
        )
        self.assertAlmostEqual(va["details"]["ks"], 1.0, places=6)
        self.assertIn("120", va["details"]["ks_rule"])
        self.assertEqual(va["details"].get("ks_support"), "couche_non_liee_immediate")


class CharacterizationModeTests(unittest.TestCase):
    def test_absent_mode_does_not_fill(self):
        layer, notes = prepare_characterization({"materiau": "GB4"}, {}, "GB4")
        self.assertEqual(notes, [])
        self.assertNotIn("b", layer)

    def test_laboratory_does_not_replace(self):
        layer, notes = prepare_characterization(
            {"materiau": "GB4", "b": -0.09, "eps6": 125},
            {"mode_caracterisation": "laboratoire"},
            "GB4",
        )
        self.assertEqual(layer["b"], -0.09)
        self.assertEqual(layer["eps6"], 125)
        self.assertNotIn("kc", layer)
        self.assertTrue(any("laboratoire" in note.lower() for note in notes))

    def test_conventional_gb4_forfait_without_class_minimum(self):
        layer, notes = prepare_characterization(
            {"materiau": "GB4", "e15": 12000},
            {"mode_caracterisation": "conventionnel", "retenir_minimum_classe": True, "temperature_equivalente_c": 15},
            "GB4",
        )
        self.assertEqual(layer["b"], -0.2)
        self.assertEqual(layer["sn"], 0.3)
        self.assertEqual(layer["kc"], 1.3)
        self.assertNotIn("eps6", layer)
        self.assertAlmostEqual(layer["e10"], 12000 * 1.30, places=6)
        self.assertEqual(layer["e_theta"], 12000)
        self.assertTrue(any("classe 4" in note.lower() or "classe 4" in note for note in notes))

    def test_ratio_not_applied_without_explicit_15c(self):
        layer, _notes = prepare_characterization(
            {"materiau": "GB3", "e15": 9000},
            {"mode_caracterisation": "conventionnel"},
            "GB3",
        )
        self.assertNotIn("e10", layer)
        self.assertNotIn("e_theta", layer)

    def test_gb3_and_bbsg3_ratios(self):
        gb3, _ = prepare_characterization(
            {"e15": 9000},
            {"mode_caracterisation": "normatif", "temperature_equivalente_c": 15},
            "GB3",
        )
        bbsg, _ = prepare_characterization(
            {"e15": 7000},
            {"mode_caracterisation": "normatif", "theta_eq_15": True},
            "BBSG3",
        )
        self.assertAlmostEqual(gb3["e10"], 9000 * 1.32, places=6)
        self.assertAlmostEqual(bbsg["e10"], 7000 * 1.33, places=6)
        self.assertEqual(bbsg["kc"], 1.1)


class EpsZEquationTests(unittest.TestCase):
    def test_threshold_250000(self):
        low = compute_eps_z_adm(ne=250_000)
        high = compute_eps_z_adm(ne=250_001)
        self.assertEqual(low["details"]["A"], 16000.0)
        self.assertEqual(low["details"]["equation"], "29")
        self.assertEqual(high["details"]["A"], 12000.0)
        self.assertEqual(high["details"]["equation"], "28")
        self.assertAlmostEqual(low["valeur_admissible"], 16000 * (250_000 ** -0.222), places=6)


class AnnexIUnchangedTests(unittest.TestCase):
    def _layer(self, ordre, name, h_m, e):
        return {
            "ordre": ordre,
            "materiau": name,
            "epaisseur": h_m,
            "unite": "m",
            "module": e,
            "poisson": 0.35,
            "interface_inf": "collé",
        }

    def test_eight_points_and_gnt_not_promoted(self):
        nu = 0.35
        case = compute_mecanical_strains(
            layers=[self._layer(1, "BBM", 0.04, 5500), self._layer(2, "GNT", 0.15, 600)],
            platform={"classe": "PF2", "module_pf": 50.0, "poisson": nu},
            params={"charge_type": "jumelage_fr"},
        )
        self.assertEqual(case["epsZ_calc"], 1812.19)
        self.assertEqual(case["epsT_calc"], 145.09)
        gnt = [
            row for row in case["points_calcul"]
            if row["role"] == "sommet_gnt" and row["position"] == "axe_roue"
        ][0]
        self.assertEqual(gnt["valeur_udef"], 711.62)
        self.assertEqual(gnt["point_critique"], "max_interface")
        self.assertNotEqual(case["epsZ_calc"], gnt["valeur_udef"])

        structures = [
            (
                [self._layer(1, "BBTM", 0.025, 3000), self._layer(2, "BBSG2", 0.06, 7000),
                 self._layer(3, "GB3", 0.13, 9000), self._layer(4, "GB3", 0.13, 9000)],
                {"classe": "PF2", "module_pf": 50.0, "poisson": nu},
                59.7,
                208.84,
            ),
            (
                [self._layer(1, "BBTM", 0.025, 3000), self._layer(2, "EME2", 0.12, 14000)],
                {"classe": "PF3", "module_pf": 120.0, "poisson": nu},
                128.01,
                470.09,
            ),
            (
                [self._layer(1, "BBTM", 0.025, 3000), self._layer(2, "EME2", 0.11, 14000),
                 self._layer(3, "EME2", 0.12, 14000)],
                {"classe": "PF4", "module_pf": 200.0, "poisson": nu},
                50.47,
                154.05,
            ),
        ]
        for layers, platform, et, ez in structures:
            out = compute_mecanical_strains(
                layers=layers,
                platform=platform,
                params={"charge_type": "jumelage_fr"},
            )
            self.assertEqual(out["epsT_calc"], et)
            self.assertEqual(out["epsZ_calc"], ez)


if __name__ == "__main__":
    unittest.main()

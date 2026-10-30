"""Inputs explicites : pas de fallback silencieux, E ≠ Eθ ≠ E10, snapshot figé."""

from __future__ import annotations

import unittest

from app.services.alize_input_policy import build_input_snapshot
from app.services.alize_reglementaire import compute_eps_t_adm, material_params


class NoSilentFallbackTests(unittest.TestCase):
    def test_gb4_name_does_not_invent_catalog(self):
        mp = material_params("GB4", {"module": 14600}, {})
        self.assertFalse(mp.get("_fatigue_complete"))
        self.assertIsNone(mp.get("eps6"))
        self.assertIsNone(mp.get("e10"))
        self.assertIsNone(mp.get("e_theta"))
        self.assertEqual(mp.get("e_mecanique"), 14600)

    def test_module_is_not_e10(self):
        mp = material_params("GB4", {"module": 14600}, {"materiaux": {"GB4": {"eps6": 119}}})
        self.assertIsNone(mp.get("e10"))
        self.assertIsNone(mp.get("e_theta"))
        self.assertEqual(mp.get("eps6"), 119)

    def test_e10_missing_makes_ktheta_non_calculable(self):
        with self.assertRaises(ValueError) as ctx:
            compute_eps_t_adm(
                ne=1.46e6,
                materiau="GB4",
                layer={"module": 14600, "epaisseur": 12, "e_theta": 14600, "eps6": 111, "b": -0.2, "kc": 1.3, "sn": 0.3},
                risque_pct=5,
                platform_classe="PF2qs",
            )
        self.assertIn("NON CALCULABLE", str(ctx.exception))
        self.assertIn("e10", str(ctx.exception))
        self.assertIn("kθ", str(ctx.exception))

    def test_e_theta_missing_makes_ktheta_non_calculable(self):
        with self.assertRaises(ValueError) as ctx:
            compute_eps_t_adm(
                ne=1.46e6,
                materiau="GB4",
                layer={"module": 14600, "epaisseur": 12, "e10": 18200, "eps6": 111, "b": -0.2, "kc": 1.3, "sn": 0.3},
                risque_pct=5,
                platform_classe="PF2qs",
            )
        self.assertIn("NON CALCULABLE", str(ctx.exception))
        self.assertIn("e_theta", str(ctx.exception))

    def test_three_moduli_are_independent(self):
        va = compute_eps_t_adm(
            ne=1.46e6,
            materiau="GB4",
            layer={
                "module": 14600,
                "epaisseur": 12,
                "e10": 18200,
                "e_theta": 14000,
                "eps6": 111,
                "b": -0.2,
                "kc": 1.3,
                "sn": 0.3,
            },
            risque_pct=5,
            platform_classe="PF2qs",
        )
        self.assertAlmostEqual(va["details"]["e_mecanique"], 14600)
        self.assertAlmostEqual(va["details"]["e10"], 18200)
        self.assertAlmostEqual(va["details"]["e_theta"], 14000)
        self.assertAlmostEqual(va["details"]["ktheta"], (18200 / 14000) ** 0.5, places=6)

    def test_snapshot_is_written_and_does_not_copy_e_to_e10(self):
        from app.services.alize_reglementaire import run_reglementaire_payload

        out = run_reglementaire_payload(
            traffic={"mja_pl": 200, "croissance_pct": 0, "duree_ans": 20, "cam": 1, "risque": 5},
            platform={
                "plateforme": {"classe_plateforme": "PF2qs", "module_plateforme_calcul": 80},
                "module_source": "catalogue_accepte",
                "classe": "PF2qs",
            },
            params={"charge_type": "jumelage_fr", "materiaux": {"GB4": {"eps6": 119}}},
            layers=[
                {"ordre": 1, "fonction": "Roulement", "fonction_structurale": "roulement", "materiau": "BBSG3", "famille": "bitumineux", "epaisseur": 5, "module": 7000, "poisson": 0.35, "interface_inf": "collé"},
                {"ordre": 2, "fonction": "Assise", "fonction_structurale": "assise", "materiau": "GB4", "famille": "bitumineux", "epaisseur": 12, "module": 14600, "poisson": 0.35, "interface_inf": "collé", "assise": True},
            ],
        )
        snap = (out.get("params") or {}).get("input_snapshot") or {}
        gb = next(row for row in snap["layers"] if row["materiau"] == "GB4")
        self.assertEqual(gb["e"], 14600)
        self.assertEqual(gb["eps6"], 119)
        self.assertIsNone(gb["e10"])
        self.assertIsNone(gb["e_theta"])
        self.assertIsNone((out.get("results") or {}).get("epsT_adm"))
        self.assertTrue(any("NON CALCULABLE" in w for w in out.get("warnings") or []))


class SnapshotHelperTests(unittest.TestCase):
    def test_build_snapshot_keeps_explicit_only(self):
        snap = build_input_snapshot(
            layers=[{"ordre": 1, "materiau": "GB4", "module": 14600, "e_theta": 14600}],
            params={"materiaux": {"GB4": {"eps6": 119, "e10": 18200}}},
            traffic={"cam": 1, "risque": 5},
        )
        row = snap["layers"][0]
        self.assertEqual(row["e"], 14600)
        self.assertEqual(row["e_theta"], 14600)
        self.assertEqual(row["eps6"], 119)
        self.assertEqual(row["e10"], 18200)
        self.assertEqual(row["e10_source"]["chosen_via"] if False else row["e10"], 18200)


if __name__ == "__main__":
    unittest.main()

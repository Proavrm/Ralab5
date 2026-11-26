"""Comparaison 2019 / cibles Alizé. Le solveur historique n'est pas appelé."""

from __future__ import annotations

import unittest

from app.services.frost_validation import compare_case_2019


class Alize2019ComparisonTests(unittest.TestCase):
    def test_venissieux_est_insuffisant(self):
        row = compare_case_2019("VENISSIEUX")
        self.assertEqual(row["statut"], "DONNEES_INSUFFISANTES")
        self.assertIsNone(row["ia_ralab_2019"])
        self.assertIn("Structure absente", row["analyse"])

    def test_le_scenario_2019_est_appele(self):
        calls = {}

        def solver(layers, **kwargs):
            calls["layers"] = layers
            calls["kwargs"] = kwargs
            return {"status": "calculated", "ia_c_j": 90.0, "temps_j": 12.0, "zgel_m": 0.2}

        import app.services.frost_normative_2019 as normative

        original = normative.propagate_frost_2019
        normative.propagate_frost_2019 = solver
        try:
            row = compare_case_2019("ATHENZA_9_GB4")
        finally:
            normative.propagate_frost_2019 = original
        self.assertEqual(calls["kwargs"]["store_curves"], False)
        self.assertEqual(row["solver_id"], "propagate_frost_2019")
        self.assertEqual(row["ia_alize"], 89.7)
        self.assertAlmostEqual(row["ia_ralab_2019"], 90.0)
        self.assertAlmostEqual(row["ecart_absolu"], 0.3)
        self.assertFalse(row["limites"])

    def test_support_nomme_pf_reste_comparable(self):
        from app.services.frost_normative_2019 import extend_sol_a
        from app.services.frost_validation import REFERENCES

        case = REFERENCES["COMBRONDE_CHAUSSEE_PL"]
        column = extend_sol_a(case["layers"], case["zpf_m"])
        self.assertEqual(column[2]["materiau"], "PF")
        self.assertGreaterEqual(sum(layer["epaisseur_m"] for layer in column) - case["zpf_m"], 40.0)

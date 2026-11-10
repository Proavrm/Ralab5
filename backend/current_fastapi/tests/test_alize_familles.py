"""Familles 2019 et critères εz. Le cas RIOM 150 MPa reste à 678 µdéf à l'arase."""

from __future__ import annotations

import unittest

from app.services.alize_familles import classify_structure, evaluate_vertical_criteria, gnt_vertical_check_required
from app.services.alize_mecanique import compute_mecanical_strains
from app.services.alize_reglementaire import fatigue_check_status
from app.services.alize_riom_case import riom_layers, riom_params, riom_platform


class FamilleSoupleTests(unittest.TestCase):
    def test_riom_est_souple(self):
        info = classify_structure(riom_layers())
        self.assertEqual(info["famille"], "souple")
        self.assertEqual(info["bitume_cm"], 5.0)
        self.assertEqual(info["gnt_cm"], 15.0)
        self.assertTrue(info["couche_de_forme"])
        self.assertFalse(info["assise_liee"])

    def test_exemption_gnt_reserve_au_faible_trafic(self):
        low = gnt_vertical_check_required(famille="souple", ne=250_000, has_gnt=True)
        high = gnt_vertical_check_required(famille="souple", ne=365_000, has_gnt=True)
        self.assertFalse(low["requis"])
        self.assertTrue(high["requis"])

    def test_assise_bitumineuse_n_est_pas_souple(self):
        layers = [
            {"materiau": "BBSG3", "famille": "bitumineux", "fonction_structurale": "roulement", "epaisseur": 6, "unite": "cm"},
            {"materiau": "GB3", "famille": "bitumineux", "fonction_structurale": "assise", "epaisseur": 10, "unite": "cm"},
        ]
        self.assertEqual(classify_structure(layers)["famille"], "bitumineuse")

    def test_fatigue_roulement_non_applicable_et_assise_obligatoire(self):
        roulement = fatigue_check_status(riom_layers()[0])
        self.assertEqual(roulement["statut"], "non_applicable")
        self.assertIn("D.3.4", roulement["reference"])
        assise = fatigue_check_status(
            {"materiau": "GB3", "famille": "bitumineux", "fonction_structurale": "assise"}
        )
        self.assertEqual(assise["statut"], "obligatoire")


class RiomCriteresTests(unittest.TestCase):
    def test_arase_inchangee_et_criteres_distincts(self):
        layers = riom_layers(eeq_mpa=150)
        mech = compute_mecanical_strains(layers=layers, platform=riom_platform(), params=riom_params())
        self.assertAlmostEqual(mech["epsZ_calc"], 677.9, delta=1.0)
        self.assertEqual(mech["stack"]["H_mm"], [50.0, 150.0, 520.0])
        verdict = evaluate_vertical_criteria(layers=layers, points=mech["points_calcul"], ne=365000)
        self.assertTrue(verdict["gnt"]["requis"])
        self.assertGreater(verdict["gnt"]["taux_pct"], 100.0)
        self.assertEqual(verdict["gnt"]["avis"], "NON CONFORME")
        self.assertNotEqual(verdict["plateforme"]["z_mm"], mech["depths"]["z_eps_z_mm"])
        self.assertGreater(verdict["plateforme"]["taux_pct"], 100.0)
        self.assertAlmostEqual(verdict["arase_mecanique"]["valeur_udef"], 678.07, delta=0.05)


class ModeleConventionnelTests(unittest.TestCase):
    def test_vingt_centimetres_non_substitues_aux_quinze(self):
        from app.services.alize_familles import epaisseur_base_conventionnelle_cm, trace_modele_souple

        rule = epaisseur_base_conventionnelle_cm(365000)
        self.assertEqual(rule["epaisseur_cm"], 20.0)
        self.assertFalse(rule["appliquee"])
        self.assertEqual(epaisseur_base_conventionnelle_cm(100000)["epaisseur_cm"], 15.0)
        trace = trace_modele_souple(riom_layers(), ne=365000)
        self.assertEqual(trace["geometrie_reelle"]["gnt_cm"], 15.0)
        self.assertTrue(trace["geometrie_reelle"]["forme_distincte_de_la_gnt"])
        self.assertFalse(trace["module_gnt"]["progression_k"])
        self.assertEqual(trace["module_gnt"]["retenu_mpa"], 200.0)
        self.assertIn("CG3", trace["module_gnt"]["correspondance_d1"])

    def test_complet_separe_les_criteres_sans_changer_larase(self):
        from app.services.alize_mecanique import run_complet_payload
        from app.services.alize_riom_case import RIOM_TRAFFIC, riom_gel

        out = run_complet_payload(
            traffic=RIOM_TRAFFIC,
            platform=riom_platform(),
            params=riom_params(),
            layers=riom_layers(eeq_mpa=150),
            gel=riom_gel(),
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        self.assertAlmostEqual(out["results"]["epsZ_calc"], 677.9, delta=1.0)
        self.assertLess(out["results"]["taux_ez_pct"], 100)
        codes = {c["critere"]: c for c in out["criteria"]}
        self.assertEqual(codes["gnt_epsilonZ"]["statut"], "Non conforme")
        self.assertEqual(codes["surface_plateforme_epsilonZ"]["statut"], "Non conforme")
        self.assertAlmostEqual(codes["gnt_epsilonZ"]["valeur_calculee"], 1179.32, delta=0.05)
        self.assertAlmostEqual(codes["surface_plateforme_epsilonZ"]["valeur_calculee"], 909.77, delta=0.05)
        self.assertIn("εz GNT NON CONFORME", out["results"]["conclusion"])
        self.assertIn("εz plateforme NON CONFORME", out["results"]["conclusion"])
        self.assertEqual(out["results"]["modele_normatif"]["modele_conventionnel_83"]["epaisseur_cm"], 20.0)
        self.assertFalse(out["results"]["modele_normatif"]["modele_conventionnel_83"]["appliquee"])


if __name__ == "__main__":
    unittest.main()

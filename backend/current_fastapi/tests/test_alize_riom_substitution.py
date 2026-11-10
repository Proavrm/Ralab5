"""DCE et variante RIOM. Ne relâche pas le calage 678 µdéf de la variante."""

import unittest

from app.services.alize_familles import (
    classify_structure,
    epaisseur_base_conventionnelle_cm,
    gnt_vertical_check_required,
)
from app.services.alize_reglementaire import compute_eps_z_adm
from app.services.alize_riom_case import riom_layers
from app.services.alize_riom_planche import NAASRA_CBR_FACTOR, cbr_modulus_estimates
from app.services.alize_riom_substitution import comparaison_cam, comparaison_dce_variante, hypothese_eeq_depuis_cbr


class TestCbrNaasra(unittest.TestCase):
    def test_naasra_at_opn(self):
        soaked = next(row for row in cbr_modulus_estimates() if row["cbri"] == 51.5)
        self.assertEqual(soaked["e_naasra_mpa"], round(NAASRA_CBR_FACTOR * (51.5 ** 0.5), 1))
        self.assertLess(soaked["e_naasra_mpa"], soaked["e_powell_1984_mpa"])
        self.assertLess(soaked["e_powell_1984_mpa"], soaked["e_heukelom_klomp_mpa"])

    def test_150_stays_an_hypothesis(self):
        hypothesis = hypothese_eeq_depuis_cbr()
        self.assertTrue(hypothesis["eeq_150_mpa"]["dans_l_intervalle_powell"])
        self.assertFalse(hypothesis["eeq_150_mpa"]["mesure"])
        self.assertFalse(hypothesis["heukelom_retenu"])
        self.assertEqual(hypothesis["borne_prudente_powell_mpa"], 142.7)


class TestReglageDoesNotDropGnt(unittest.TestCase):
    def test_relabel_keeps_the_check(self):
        layers = riom_layers(eeq_mpa=150)
        layers[1]["fonction"] = "Réglage supérieur"
        family = classify_structure(layers)
        rule = gnt_vertical_check_required(
            famille=family["famille"],
            ne=365000,
            has_gnt=family["gnt_cm"] > 0,
        )
        self.assertEqual(family["famille"], "souple")
        self.assertTrue(rule["requis"])


class TestDceVariante(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = comparaison_dce_variante(eeq_values=[150.0, 219.3])

    def test_variante_reference_unchanged(self):
        row = next(item for item in self.report["modele_A_variante"] if item["Eeq_mpa"] == 150.0)
        self.assertEqual(row["H_mm"], [50.0, 150.0, 520.0])
        self.assertEqual(row["E_mpa"], [11728.0, 200.0, 150.0, 30.0])
        self.assertEqual(row["arase"]["valeur_udef"], 678.07)
        self.assertEqual(row["gnt_critere"]["valeur_udef"], 1179.32)
        self.assertEqual(row["plateforme"]["valeur_udef"], 909.77)
        self.assertEqual(row["gnt_critere"]["avis"], "NON CONFORME")
        self.assertEqual(row["plateforme"]["avis"], "NON CONFORME")

    def test_dce_keeps_its_thicknesses_and_both_gnt_checks(self):
        row = next(item for item in self.report["modele_A_dce"] if item["Eeq_mpa"] == 150.0)
        self.assertEqual(row["H_mm"], [50.0, 150.0, 180.0, 400.0])
        self.assertEqual(row["E_mpa"][1], 200.0)
        self.assertEqual(len(row["granulaire"]), 2)
        self.assertGreater(row["granulaire"][0]["taux_pct"], 100.0)
        self.assertGreater(row["granulaire"][1]["taux_pct"], 100.0)
        self.assertEqual(row["plateforme"]["avis"], "FAVORABLE")

    def test_high_powell_does_not_clear_the_gnt(self):
        row = next(item for item in self.report["modele_A_variante"] if item["Eeq_mpa"] == 219.3)
        self.assertEqual(row["gnt_critere"]["avis"], "NON CONFORME")

    def test_cg3_matches_200_and_stiffer_categories_stay_scenarios(self):
        by_cat = {item["categorie"]: item for item in self.report["fondation_d2_scenarios"]}
        self.assertEqual(by_cat["CG3"]["e_fondation_mpa"], 200.0)
        self.assertGreater(by_cat["CG1"]["e_fondation_mpa"], 200.0)
        self.assertIn("CG1 et CG2", self.report["coherence_fondation"])

    def test_model_b_is_not_the_dynaplaque_reading(self):
        result = self.report["modele_B_pf2qs_80_mpa"]["resultat"]
        self.assertEqual(result["E_mpa"], [11728.0, 200.0, 80.0])
        self.assertEqual(result["plateforme"]["avis"], "NON CONFORME")
        self.assertIn("demi-espace", result["arase"]["avis"])


class TestCamThresholds(unittest.TestCase):
    def test_ne_73000_selects_equation_29_and_drops_the_gnt_check(self):
        adm = compute_eps_z_adm(ne=73_000)
        self.assertEqual(adm["details"]["equation"], "29")
        self.assertEqual(adm["details"]["A"], 16000.0)
        self.assertAlmostEqual(adm["valeur_admissible"], 1331.9, delta=0.05)
        rule = gnt_vertical_check_required(famille="souple", ne=73_000, has_gnt=True)
        self.assertFalse(rule["requis"])
        base = epaisseur_base_conventionnelle_cm(73_000)
        self.assertEqual(base["epaisseur_cm"], 15.0)
        self.assertFalse(base["appliquee"])

    def test_ne_365000_selects_equation_28_and_keeps_the_gnt_check(self):
        adm = compute_eps_z_adm(ne=365_000)
        self.assertEqual(adm["details"]["equation"], "28")
        self.assertEqual(adm["details"]["A"], 12000.0)
        self.assertAlmostEqual(adm["valeur_admissible"], 698.8, delta=0.05)
        rule = gnt_vertical_check_required(famille="souple", ne=365_000, has_gnt=True)
        self.assertTrue(rule["requis"])
        base = epaisseur_base_conventionnelle_cm(365_000)
        self.assertEqual(base["epaisseur_cm"], 20.0)
        self.assertFalse(base["appliquee"])


class TestCamOnStructures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = comparaison_cam(eeq_values=[142.7, 150.0, 219.3])

    def test_same_strains_two_admissibles(self):
        by_cam = {item["cam"]: item for item in self.report["cas"]}
        low = next(row for row in by_cam[0.2]["variante"] if row["Eeq_mpa"] == 150.0)
        high = next(row for row in by_cam[1.0]["variante"] if row["Eeq_mpa"] == 150.0)
        self.assertEqual(low["H_mm"], [50.0, 150.0, 520.0])
        self.assertEqual(high["H_mm"], low["H_mm"])
        self.assertEqual(low["arase"]["valeur_udef"], 678.07)
        self.assertEqual(high["arase"]["valeur_udef"], 678.07)
        self.assertEqual(low["gnt_critere"]["requis"], False)
        self.assertEqual(low["gnt_critere"]["avis"], "NON REQUIS")
        self.assertEqual(low["plateforme"]["avis"], "FAVORABLE")
        self.assertEqual(high["gnt_critere"]["avis"], "NON CONFORME")
        self.assertEqual(high["plateforme"]["avis"], "NON CONFORME")
        self.assertEqual(low["granulaire"][0]["statut"], "informatif")
        self.assertEqual(high["granulaire"][0]["statut"], "reglementaire")

    def test_powell_bounds_do_not_clear_cam_1(self):
        high = next(item for item in self.report["cas"] if item["cam"] == 1.0)
        for eeq in (142.7, 219.3):
            row = next(item for item in high["variante"] if item["Eeq_mpa"] == eeq)
            self.assertEqual(row["gnt_critere"]["avis"], "NON CONFORME")

"""Archive de l'indice B. Les chiffres historiques ne servent pas a recaler le solveur."""

import unittest

from app.services.alize_riom_indice_b import CASE_ID, indice_b_original


class TestIndiceBOriginal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cas = indice_b_original()

    def test_identite_et_geometrie_figees(self):
        cas = self.cas
        self.assertEqual(cas["cas"], CASE_ID)
        self.assertEqual(cas["geometrie_cm"], [5, 15, 52])
        self.assertEqual(cas["modules_mpa"]["Eeq"], 150)
        self.assertFalse(cas["structure_modifiee"])
        self.assertFalse(cas["indice_c"])
        self.assertFalse(cas["conformite_declaree"])

    def test_reproduction_mecanique(self):
        cas = self.cas
        sol = cas["sollicitations"]
        self.assertAlmostEqual(sol["epsZ_arase"], 677.9, delta=1.0)
        self.assertEqual(sol["position_arase"], "centre_jumelage")
        self.assertAlmostEqual(sol["z_arase_mm"], 720.01, places=2)
        self.assertEqual(cas["cam_1"]["equation"], "28")
        self.assertAlmostEqual(cas["cam_1"]["eps_z_adm"], 698.8, places=1)
        self.assertAlmostEqual(cas["seuil_historique_mpa"], 137.4, delta=1.0)
        self.assertEqual(sol["position_traction"], "axe_roue")
        self.assertEqual(sol["sommet_gnt"]["position"], "axe_roue")
        self.assertEqual(sol["surface_forme"]["position"], "axe_roue")

    def test_les_deux_trafics_restent_separes(self):
        cas = self.cas
        self.assertEqual(cas["trafic_indice_b"]["NE"], 365000)
        self.assertEqual(cas["trafic_g2"]["NE"], 73000)
        self.assertTrue(cas["cam_1"]["gnt_requis"])
        self.assertFalse(cas["cam_02"]["gnt_requis"])
        self.assertEqual(cas["cam_02"]["equation"], "29")
        self.assertEqual(cas["cam_1"]["plateforme"], "NON CONFORME")
        self.assertEqual(cas["cam_02"]["plateforme"], "FAVORABLE")

    def test_gel_et_planche_ne_valident_pas_la_note(self):
        cas = self.cas
        gel = cas["gel_sgn"]
        self.assertAlmostEqual(gel["QPF"], 5.234, places=3)
        self.assertNotAlmostEqual(gel["IA_simplifiee"], 116.9, delta=1.0)
        self.assertAlmostEqual(gel["IA_1d"], 115.59, delta=0.2)
        self.assertFalse(gel["essai_sgn"])
        self.assertFalse(cas["portances_validation_chantier"])
        statuts = {row["statut"] for row in cas["matrice"]}
        self.assertIn("calcul_original_reproduit", statuts)
        self.assertIn("hypothese_conditionnelle", statuts)
        self.assertIn("donnee_experimentale_manquante", statuts)
        self.assertNotIn("erreur_demontree", statuts)

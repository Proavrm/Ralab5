"""Precision du gel SGn. Le solveur n'est pas recale sur 116,9 ni sur 133."""

import unittest

from app.services.alize_riom_gel_precision import precision_gel_sgn


class TestPrecisionGelSgn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = precision_gel_sgn()

    def test_an_12_reste_une_hypothese(self):
        an = self.out["an"]
        self.assertEqual(an["valeur"], 12.0)
        self.assertEqual(an["classe"], "hypothese_de_calcul")
        self.assertFalse(an["directement_applicable"])
        self.assertFalse(an["assimilation_justifiee"])

    def test_chaine_et_ecart_avec_la_note(self):
        chaine = self.out["chaine"]
        self.assertAlmostEqual(chaine["QPF"], 5.234, places=3)
        self.assertAlmostEqual(chaine["IA_simplifiee"], 57.96, places=2)
        self.assertAlmostEqual(chaine["IA_1d"], 115.59, places=2)
        self.assertTrue(chaine["conversion_IS_IA_coherente"])
        self.assertAlmostEqual(self.out["ecart_indice_b"]["ecart_c_j"], -1.31, places=2)
        self.assertFalse(self.out["ecart_indice_b"]["erreur_demontree"])
        self.assertFalse(self.out["conformite_demontree"])

    def test_la_marge_ne_depasse_pas_leffet_de_maille(self):
        bande = self.out["enveloppe_discretisation"]
        self.assertAlmostEqual(self.out["marge_ir"], 0.59, places=2)
        self.assertLess(self.out["marge_ir"], bande["IA_max"] - bande["IA_min"])
        self.assertTrue(bande["marge_perdue_a_10_mm"])
        self.assertAlmostEqual(self.out["convergence"]["dt_0_0025"]["IA"], 115.57, places=2)
        self.assertEqual(self.out["references_independantes"][0]["statut"], "QUALIFIE")


# Suite exécutée au pas stable 0,00125 j, plus le point 0,625 mm au pas 0,005 j qui sort de la série.
SUITE_EXECUTEE = [
    {"dz_mm": 10.0, "dt_j": 0.005, "IA": 115.54},
    {"dz_mm": 5.0, "dt_j": 0.005, "IA": 116.18},
    {"dz_mm": 2.5, "dt_j": 0.005, "IA": 116.46},
    {"dz_mm": 1.25, "dt_j": 0.005, "IA": 116.55},
    {"dz_mm": 0.625, "dt_j": 0.005, "IA": 110.32},
    {"dz_mm": 1.25, "dt_j": 0.0025, "IA": 116.68},
    {"dz_mm": 0.625, "dt_j": 0.0025, "IA": 116.72},
    {"dz_mm": 10.0, "dt_j": 0.00125, "IA": 115.53},
    {"dz_mm": 5.0, "dt_j": 0.00125, "IA": 116.19},
    {"dz_mm": 2.5, "dt_j": 0.00125, "IA": 116.52},
    {"dz_mm": 1.25, "dt_j": 0.00125, "IA": 116.68},
    {"dz_mm": 0.625, "dt_j": 0.00125, "IA": 116.77},
    {"dz_mm": 0.625, "dt_j": 0.000625, "IA": 116.77},
]


class TestConvergenceNormative(unittest.TestCase):
    def test_le_point_instable_nest_pas_la_reference(self):
        from app.services.alize_riom_gel_precision import reference_stable, richardson_triplets

        ref = reference_stable(SUITE_EXECUTEE)
        self.assertEqual(ref["dz_mm"], 0.625)
        self.assertEqual(ref["dt_j"], 0.000625)
        self.assertAlmostEqual(ref["IA"], 116.77, places=2)
        analyse = richardson_triplets(SUITE_EXECUTEE)
        self.assertFalse(analyse["ordre_unique"])
        self.assertIsNone(analyse["IA_extrapole_unique"])
        self.assertEqual(analyse["plage_IA"], [116.83, 116.89])

    def test_scenario_normatif_a_5_mm_et_rejeux(self):
        from app.services.alize_riom_gel_precision import controle_normatif_riom

        out = controle_normatif_riom()
        self.assertAlmostEqual(out["qpf"], 5.234, places=3)
        self.assertAlmostEqual(out["maille_5_mm"]["IA"], 116.18, places=2)
        self.assertAlmostEqual(out["g2_pro"]["IA"], 142.24, places=2)
        self.assertFalse(out["g2_pro"]["calage"])
        statuts = {row["cas"]: row["statut"] for row in out["qualifications"]}
        self.assertEqual(statuts["COMBRONDE_CHAUSSEE_PL"], "QUALIFIE")
        self.assertEqual(statuts["ATHENZA_9_GB4"], "NON_QUALIFIE")
        self.assertFalse(out["correspondance_an"])

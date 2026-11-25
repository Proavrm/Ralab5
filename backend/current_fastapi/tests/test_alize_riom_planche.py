"""Planche RIOM : pas d'Eeq identifié, sensibilité sur le moteur existant."""

from __future__ import annotations

import unittest

from app.services.alize_riom_planche import (
    build_report,
    cbr_modulus_estimates,
    inverse_capabilities,
    planche_mesures,
)


class RiomPlancheDonneesTests(unittest.TestCase):
    def test_inversion_non_faite(self):
        caps = inverse_capabilities()
        self.assertFalse(caps["calage_inverse"])
        self.assertIsNone(caps["eeq_identifie_mpa"])
        self.assertFalse(caps["facteur_ev2_vers_e"]["applique_ici"])
        self.assertNotIn("deplacement", " ".join(caps["sorties_pymastic"]).lower())

    def test_cbr_estime_pas_mesure(self):
        rows = {row["cbri"]: row for row in cbr_modulus_estimates()}
        soaked = rows[51.5]
        self.assertEqual(soaked["nature_cbri"].split("—")[0].strip(), "mesure")
        self.assertEqual(soaked["nature_module"], "estimation")
        self.assertAlmostEqual(soaked["e_heukelom_klomp_mpa"], 515.0, places=1)
        self.assertAlmostEqual(soaked["e_powell_1984_mpa"], round(17.6 * (51.5 ** 0.64), 1), places=1)
        self.assertNotEqual(soaked["e_heukelom_klomp_mpa"], 91.2)

    def test_planche_j18_est_une_portance(self):
        planche = planche_mesures()
        last = planche["campagnes"][-1]
        self.assertEqual(last["campagne"], "J+18")
        self.assertEqual(last["moyenne_mpa"], 91.2)
        self.assertGreaterEqual(last["min_mpa"], 80.0)
        self.assertEqual(planche["epaisseur_m"], 0.50)
        self.assertIn("pas un module", planche["grandeur"])


class RiomPlancheCalculTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = build_report()

    def test_reproductibilite_150(self):
        row = next(
            item for item in self.report["mecanique"]
            if item["Eeq_mpa"] == 150 and item["epaisseur_machefer_cm"] == 52 and item["E_arase_mpa"] == 30
        )
        self.assertAlmostEqual(row["epsZ_arase_udef"], 677.9, delta=1.0)
        self.assertAlmostEqual(row["taux_arase_pct"], 97.0, delta=0.2)
        self.assertEqual(row["H_mm"], [50.0, 150.0, 520.0])
        self.assertEqual(row["E_mpa"][2], 150.0)
        self.assertIsNone(self.report["inverse"]["eeq_identifie_mpa"])

    def test_epaisseur_520_reduit_la_deformation_a_module_egal(self):
        def pick(ep):
            return next(
                item for item in self.report["mecanique"]
                if item["Eeq_mpa"] == 150 and item["epaisseur_machefer_cm"] == ep and item["E_arase_mpa"] == 30
            )
        thin = pick(50)
        thick = pick(52)
        self.assertEqual(thin["E_mpa"][2], thick["E_mpa"][2])
        self.assertGreater(thin["epsZ_arase_udef"], thick["epsZ_arase_udef"])
        self.assertEqual(thin["H_mm"][2], 500.0)
        self.assertEqual(thick["H_mm"][2], 520.0)

    def test_arase_plus_souple_augmente_ez(self):
        def pick(e_arase):
            return next(
                item for item in self.report["mecanique"]
                if item["Eeq_mpa"] == 150 and item["epaisseur_machefer_cm"] == 52 and item["E_arase_mpa"] == e_arase
            )
        self.assertGreater(pick(20)["epsZ_arase_udef"], pick(30)["epsZ_arase_udef"])
        self.assertGreater(pick(30)["epsZ_arase_udef"], pick(80)["epsZ_arase_udef"])

    def test_gel_non_recale_et_fatigue_absente(self):
        gel = self.report["gel"]
        self.assertAlmostEqual(gel["IA_simplifiee_ralab"], 98.50, delta=0.05)
        self.assertEqual(gel["IA_indice_B"], 116.9)
        self.assertFalse(gel["conformite_declaree"])
        self.assertEqual(gel["marge_externe_ia_moins_ir"], 1.9)
        fatigue = self.report["fatigue_bbme"]
        self.assertEqual(fatigue["avis"], "non_applicable")
        self.assertIn("eps6", fatigue["champs_absents_de_la_fiche"])
        self.assertIsNone(fatigue["eps_t_adm"])

    def test_visa_ne_declare_pas_un_eeq(self):
        by_point = {item["point"]: item for item in self.report["visa_03"]}
        self.assertEqual(by_point[1]["resultats"]["NE"], 365000)
        self.assertIsNone(by_point[2]["resultats"]["eeq_identifie_mpa"])
        self.assertIn("n'est pas identifié", by_point[2]["conclusion"])
        self.assertIsNone(self.report["portance_tete_gnt"]["ev2_predit_mpa"])
        self.assertFalse(self.report["solveur_modifie"])


if __name__ == "__main__":
    unittest.main()

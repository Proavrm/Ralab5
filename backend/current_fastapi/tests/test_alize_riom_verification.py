"""Seuils, portances et gel RIOM. Les formules ne sont pas ajustées au résultat visé."""

import unittest

from app.services.alize_sensibilite import find_smallest_above_threshold
from app.services.frost_materials import library_properties
from app.services.frost_platform import qg_configuration_b
from app.services.alize_riom_verification import (
    compare_portance_sources,
    equation_14_hp,
    cloture_gel,
    gel_cas,
    module_minimal_cam_02,
    portances_riom,
    qpf_minimal_pour_ir,
    reference_g2_pro,
    thermique_variante,
    validation_chantier_autorisee,
)


class TestSeuilNumerique(unittest.TestCase):
    def test_plus_petite_abscisse_sous_le_seuil(self):
        found = find_smallest_above_threshold(lambda x: 2000.0 - 10.0 * x, limit=1000.0, lo=0.0, hi=200.0, steps=20)
        self.assertTrue(found["atteint"])
        self.assertAlmostEqual(found["x"], 100.0, delta=0.2)
        self.assertLessEqual(found["value"], 1000.0)

    def test_borne_haute_insuffisante(self):
        found = find_smallest_above_threshold(lambda x: 50.0 - x, limit=-10.0, lo=0.0, hi=10.0, steps=8)
        self.assertFalse(found["atteint"])
        self.assertIsNone(found["x"])


class TestPortances(unittest.TestCase):
    def test_simulation_ne_valide_pas_le_chantier(self):
        self.assertFalse(validation_chantier_autorisee("simule"))
        self.assertFalse(validation_chantier_autorisee("non_verifie"))
        report = compare_portance_sources(
            [
                {
                    "source": "simulation",
                    "provenance": "simule",
                    "campagnes": ("J+18",),
                    "points": {"P01": (80,)},
                }
            ]
        )
        self.assertFalse(report["validation_chantier"])

    def test_classeur_local_reprend_la_note_sans_devenir_une_mesure(self):
        report = portances_riom()
        self.assertFalse(report["controle"]["validation_chantier"])
        last = report["comparaison_note"][-1]
        self.assertEqual(last["campagne"], "J+18")
        self.assertTrue(last["meme_serie_arrondie"])
        self.assertIn("SBA Comparatif portances.xlsx", report["sources_absentes"])


class TestGel(unittest.TestCase):
    def test_sgp_retire_les_machefers_de_hn_et_ne_declare_pas_la_conformite(self):
        gel = gel_cas()
        by_name = {row["cas"]: row for row in gel["lignes"]}
        variant = by_name["Variante — 52 cm de mâchefers classés SGp"]
        eq = gel["equation_14"]
        by_hp = {row["hp_m"]: row for row in eq["limites_hp"]}
        self.assertEqual(by_hp[0.0]["Qg"], 0.0)
        self.assertAlmostEqual(by_hp[0.2]["Qg"], 1.6, places=3)
        self.assertAlmostEqual(by_hp[0.4]["Qg"], 2.5)
        self.assertAlmostEqual(by_hp[0.52]["Qg"], 2.5)
        self.assertGreater(eq["protection_hp_0_52"], eq["limites_hp"][-1]["seuil"])
        self.assertAlmostEqual(eq["QPF_equation_17"], 2.5)
        self.assertEqual(eq["equation_13_sur_le_support"], 0.0)
        self.assertTrue(eq["equation_13_non_utilisee"])
        self.assertAlmostEqual(variant["Qg"], 2.5)
        self.assertEqual(variant["Qng"], 0.0)
        self.assertGreater(variant["IA"], 12.6)
        self.assertLess(variant["IA"], 115.0)
        self.assertEqual(variant["conclusion"], "non déclaré favorable")
        sgn = by_name["Variante — SGn avec An = 12"]
        self.assertFalse(sgn["retenu"])
        self.assertLess(sgn["IA"], 115.0)
        self.assertFalse(gel["conformite_variante"])
        self.assertAlmostEqual(qg_configuration_b(0.4)["value"], 2.5)
        self.assertAlmostEqual(eq["Ap_a_partir_duquel_Qg_est_plafonne"], 5.733, places=2)
        sous_plafond = equation_14_hp(0.52, ap=5.0)
        self.assertLess(sous_plafond["value"], 2.5)
        self.assertAlmostEqual(sous_plafond["value"], sous_plafond["protection"])

    def test_reference_g2_et_variante_sans_double_comptage(self):
        g2 = reference_g2_pro()
        self.assertFalse(g2["calage"])
        self.assertEqual(g2["propagation"]["statut"], "calculated")
        self.assertAlmostEqual(g2["QPF"], 3.84, places=2)
        self.assertAlmostEqual(g2["propagation"]["IA"], 139.72, places=1)
        self.assertAlmostEqual(g2["double_comptage"]["propagation"]["IA"], 101.59, places=1)
        self.assertFalse(g2["double_comptage"]["retenu"])
        self.assertNotAlmostEqual(g2["propagation"]["IA"], 133.0, places=0)
        forme = [row for row in g2["coupe"]["lignes"] if row["dans_QPF"]]
        self.assertEqual(forme[0]["dans_modele_1d"], False)
        self.assertAlmostEqual(forme[0]["de_m"], 0.38)

        variante = thermique_variante()
        self.assertEqual(variante["zpf_m"], 0.20)
        self.assertAlmostEqual(variante["simplifiee"]["IA"], 41.56, places=2)
        self.assertAlmostEqual(variante["propagation"]["IA"], 53.41, places=1)
        self.assertFalse(variante["couvre_IR"])
        self.assertFalse(variante["sgn_conditionnel"]["retenu"])
        forme_v = [row for row in variante["coupe"]["lignes"] if row["dans_QPF"]]
        self.assertEqual(forme_v[0]["dans_modele_1d"], False)
        self.assertAlmostEqual(forme_v[0]["de_m"], 0.20)
        self.assertFalse(variante["controle_sous_la_forme"]["retenu"])

        seuil = qpf_minimal_pour_ir(
            [
                {"materiau": "BBME", "epaisseur_m": 0.05},
                {"materiau": "GNT", "epaisseur_m": 0.15},
                {"materiau": "SOL_A", "epaisseur_m": 40.0},
            ],
            zpf_m=0.20,
        )
        self.assertTrue(seuil["atteint"])
        self.assertAlmostEqual(seuil["QPF"], 5.212, places=2)
        self.assertGreaterEqual(seuil["IA"], 115.0)

    def test_cloture_ne_declare_pas_la_conformite(self):
        out = cloture_gel()
        self.assertFalse(out["conformite"])
        self.assertFalse(out["classement"]["texte_dans_le_depot"])
        sgp = out["sgp_qpf_4"]
        self.assertEqual(sgp["QPF"], 4.0)
        self.assertFalse(sgp["retenu"])
        self.assertTrue(sgp["sous_IR"])
        self.assertLess(sgp["IA_1d"], 115.0)
        self.assertLess(sgp["IA_simplifiee"], 115.0)
        by_an = {row["An"]: row for row in out["sgn"]}
        self.assertLess(by_an[11.0]["IA"], 115.0)
        self.assertGreater(by_an[12.0]["IA"], 115.0)
        self.assertLess(by_an[12.0]["IA"] - 115.0, 1.15)
        self.assertFalse(by_an[12.0]["retenu"])
        self.assertFalse(out["an_12"]["marge_defendable"])
        self.assertGreater(out["ecart_g2"]["ecart_relatif"], 0.02)
        self.assertFalse(out["ecart_g2"]["calage"])

    def test_bibliotheque_refuse_le_machefer(self):
        with self.assertRaises(ValueError):
            library_properties("MACHEFER")


class TestModuleMinimal(unittest.TestCase):
    def test_cam_02_trouve_un_seuil_sans_appeler_150_une_mesure(self):
        found = module_minimal_cam_02()
        self.assertTrue(found["atteint"])
        self.assertLess(found["eps_z_au_seuil"], found["eps_z_adm"] + 0.05)
        self.assertFalse(found["Eeq_150_mpa"]["mesure"])
        self.assertFalse(found["Eeq_150_mpa"]["retrocalcul"])
        self.assertLess(found["Eeq_150_mpa"]["eps_z_surface"], found["eps_z_adm"])

"""FD P 98-087:2026. Aucune valeur départementale n'est livrée avec le test."""

from __future__ import annotations

import unittest

from app.services.alize_gel import run_gel_payload
from app.services.alize_riom_gel_precision import IA_INDICE_B, IR
from app.services.frost_index_fd_p98_087 import (
    RIOM_IA_NOTE,
    RIOM_IR_CONTRACTUEL,
    bibliotheque_vide,
    comparaison_climatique,
    importer_valeurs_officielles,
    saisie_manuelle,
    scenario_climatique_riom,
)


class BibliothequeVide(unittest.TestCase):
    def test_le_puy_de_dome_nest_pas_fourni(self):
        vide = bibliotheque_vide()
        self.assertEqual(vide["valeurs"], [])
        scenario = scenario_climatique_riom(vide)
        self.assertEqual(scenario["ia_c_j"], 116.9)
        self.assertEqual(scenario["ia_c_j"], IA_INDICE_B)
        self.assertEqual(scenario["dimensionnement"]["indice_c_j"], 115.0)
        self.assertEqual(scenario["dimensionnement"]["indice_c_j"], IR)
        self.assertEqual(scenario["dimensionnement"]["indice_c_j"], RIOM_IR_CONTRACTUEL)
        self.assertAlmostEqual(scenario["dimensionnement"]["marge_c_j"], 1.9, places=2)
        self.assertFalse(scenario["dimensionnement"]["favorable"])
        self.assertEqual(scenario["structure_cm"], [5, 15, 52])
        self.assertFalse(scenario["cas_historique_modifie"])
        self.assertFalse(scenario["ia_modifie"])
        self.assertEqual(scenario["simulations"][0]["departement"], "63")
        self.assertIsNone(scenario["simulations"][0]["indice_c_j"])
        self.assertFalse(scenario["simulations"][0]["favorable"])
        self.assertEqual(scenario["simulations"][0]["avis"], "non_verifie")


class ImportOfficiel(unittest.TestCase):
    def test_refuse_extrapolation_source_vide_et_periode_inconnue(self):
        with self.assertRaises(ValueError):
            importer_valeurs_officielles([{
                "departement": "63",
                "periode": "1991-2021",
                "hiver": "HE",
                "indice_c_j": 90,
                "source": "FD P 98-087:2026, tableau d'essai",
                "extrapole": True,
            }])
        with self.assertRaises(ValueError):
            importer_valeurs_officielles([{
                "departement": "63",
                "periode": "1991-2021",
                "hiver": "HE",
                "indice_c_j": 90,
                "source": "",
            }])
        with self.assertRaises(ValueError):
            importer_valeurs_officielles([{
                "departement": "63",
                "periode": "2001-2021",
                "hiver": "HE",
                "indice_c_j": 90,
                "source": "FD P 98-087:2026",
            }])

    def test_une_valeur_importee_ne_change_pas_la_reference_riom(self):
        bibliotheque = importer_valeurs_officielles([{
            "departement": "63",
            "periode": "1991-2021",
            "hiver": "HRNE",
            "indice_c_j": 80,
            "source": "FD P 98-087:2026, relevé de test",
            "verifie": True,
        }])
        scenario = scenario_climatique_riom(bibliotheque)
        self.assertEqual(scenario["dimensionnement"]["indice_c_j"], RIOM_IR_CONTRACTUEL)
        self.assertEqual(scenario["ia_c_j"], RIOM_IA_NOTE)
        self.assertEqual(scenario["simulations"][0]["indice_c_j"], 80.0)
        self.assertAlmostEqual(scenario["simulations"][0]["marge_c_j"], 36.9, places=2)
        self.assertTrue(scenario["simulations"][0]["favorable"])
        self.assertFalse(scenario["dimensionnement"]["favorable"])

    def test_saisie_sans_source_refusee_et_non_verifiee_pas_favorable(self):
        with self.assertRaises(ValueError):
            saisie_manuelle(indice_c_j=100, source="")
        saisie = saisie_manuelle(indice_c_j=100, source="note interne, page 2", verifie=False)
        comparaison = comparaison_climatique(
            ir_contractuel=115,
            indices_ia={"ia_etude": 116.9},
            climat={"saisie_valeur": saisie["indice_c_j"], "saisie_source": saisie["source"], "saisie_verifiee": False},
        )
        self.assertEqual(comparaison["dimensionnement"]["indice_c_j"], 115.0)
        self.assertFalse(comparaison["ir_contractuel_modifie"])
        self.assertFalse(comparaison["ia_modifie"])
        self.assertFalse(comparaison["choix_applique_a_ir"])
        self.assertEqual(comparaison["simulation"]["avis"], "non_verifie")
        self.assertFalse(comparaison["simulation"]["favorable"])
        self.assertAlmostEqual(comparaison["simulation"]["marges"][0]["marge_c_j"], 16.9, places=2)


class GelInchange(unittest.TestCase):
    def test_la_comparaison_ne_modifie_pas_ia(self):
        layers = [
            {"id": 1, "ordre": 1, "materiau": "BBME3", "famille": "bitumineux", "epaisseur": 5},
            {"id": 2, "ordre": 2, "materiau": "GNT 0/31,5", "famille": "GNT/Sols", "epaisseur": 15},
            {"id": 3, "ordre": 3, "materiau": "Mâchefer", "famille": "GNT/Sols", "epaisseur": 52},
        ]
        gel = {"an": 12, "hn_m": 0.52, "qg": 0, "qm": 0, "ir": 115, "ia_etude": 116.9}
        avant = run_gel_payload(gel, layers)
        apres = run_gel_payload({
            **gel,
            "climat_fd": {"departement": "63", "periode": "1991-2021", "hiver": "HE"},
        }, layers)
        self.assertEqual(avant["results"]["IA_simplifiee"]["value"], apres["results"]["IA_simplifiee"]["value"])
        self.assertEqual(avant["results"]["IR"]["value"], apres["results"]["IR"]["value"])
        climat = apres["results"]["comparaison_climatique"]
        self.assertFalse(climat["ia_modifie"])
        self.assertEqual(climat["dimensionnement"]["indice_c_j"], 115.0)
        self.assertFalse(climat["simulation"]["favorable"])
        self.assertEqual(climat["simulation"]["avis"], "non_verifie")

"""Volume mixte à l'interface. Le solveur historique n'est pas appelé ici pour la production."""

from __future__ import annotations

import unittest

import numpy as np

from app.services.frost_front_diagnostic import observe_propagation
from app.services.frost_materials import volumetric_capacities_h1
from app.services.frost_normative_2019 import extend_sol_a
from app.services.frost_platform_volume import (
    diagnose_platform,
    mesh_nodes,
    propagate_split_volume,
    segment_state,
)
from app.services.frost_thermal_solver import _mesh


def _stack():
    return extend_sol_a(
        [
            {"materiau": "BBSG", "epaisseur_m": 0.06},
            {"materiau": "GB", "epaisseur_m": 0.12},
            {"materiau": "GNT", "epaisseur_m": 0.35},
        ],
        0.53,
    )


class GeometriePlateforme(unittest.TestCase):
    def test_le_volume_aligne_coupe_gnt_et_sol_en_deux_moities(self):
        layers = [layer for layer in _stack()]
        from app.services.frost_materials import resolve_layer
        resolved = [resolve_layer(layer) for layer in layers]
        z = _mesh(sum(layer["epaisseur_m"] for layer in resolved), 0.005)
        diag = diagnose_platform(z, resolved, 0.53, volumetric_capacities_h1)
        self.assertTrue(diag["volume_mixte"])
        self.assertAlmostEqual(diag["z_noeud_m"], 0.53, places=6)
        self.assertEqual([seg["materiau"] for seg in diag["segments"]], ["GNT", "SOL_A"])
        self.assertAlmostEqual(diag["segments"][0]["largeur_m"], 0.0025, places=6)
        self.assertAlmostEqual(diag["segments"][1]["largeur_m"], 0.0025, places=6)
        energy = diag["energie_latente_volume_j_m2"]
        self.assertAlmostEqual(
            energy,
            diag["segments"][0]["energie_latente_j_m2"] + diag["segments"][1]["energie_latente_j_m2"],
        )
        self.assertGreater(energy, 2.5 * diag["energie_latente_historique_j_m2"])
        self.assertAlmostEqual(diag["g_est_volume"], 1.1 / 0.005, places=6)
        self.assertGreater(diag["g_est_historique"], diag["g_est_volume"])
        self.assertAlmostEqual(diag["g_ouest_volume"], diag["g_ouest_historique"], places=6)

    def test_la_fronte_passe_la_plateforme_quand_la_moitie_froide_est_gelee(self):
        node = {
            "simple": False,
            "dz": 0.005,
            "segs": [
                {"z0": 0.5275, "z1": 0.53, "w": 0.0025, "L": 100.0, "lam_g": 2.0, "lam_ng": 1.0,
                 "c_g": 1.0, "c_ng": 1.0, "materiau": "GNT"},
                {"z0": 0.53, "z1": 0.5325, "w": 0.0025, "L": 400.0, "lam_g": 1.0, "lam_ng": 1.0,
                 "c_g": 1.0, "c_ng": 1.0, "materiau": "SOL_A"},
            ],
        }
        # Chaleur latente encore stockée = tout le sol + la moitié de la GNT.
        stored = 400.0 * 0.0025 + 0.5 * 100.0 * 0.0025
        state = segment_state(node, stored / 0.005)
        self.assertEqual(state["etats"], ["partiellement_gele", "non_gele"])
        self.assertLess(state["z_front_m"], 0.53)
        # Le sol est à moitié gelé : la GNT est gelée, la fronte est sous la plateforme.
        stored_soil = 0.5 * 400.0 * 0.0025
        state_soil = segment_state(node, stored_soil / 0.005)
        self.assertEqual(state_soil["etats"][0], "gele")
        self.assertEqual(state_soil["etats"][1], "partiellement_gele")
        self.assertGreater(state_soil["z_front_m"], 0.53)
        frozen = segment_state(node, -10.0)
        self.assertIsNone(frozen["z_front_m"])
        self.assertTrue(frozen["traverse"])


class NonRegression(unittest.TestCase):
    def test_homogene_identique_a_l_observateur(self):
        layers = [{"materiau": "SOL_A", "epaisseur_m": 8.0}]
        common = dict(
            zpf_m=0.5, t_end_days=0.2, dt_days=0.01, dz_fine_m=0.02,
            t_surface=lambda _t: -5.0, t_initial=lambda _z: 2.0, t_base=lambda _t: 2.0,
            capacity_model="h1", sample_times=(0.2,),
        )
        observed = observe_propagation(layers, **common)
        historical = propagate_split_volume(layers, assembly="historique", **common)
        volume = propagate_split_volume(layers, assembly="volume", **common)
        heat = observed["samples"][0]["e_net_j_m2"]
        self.assertLess(abs(historical["samples"][0]["e_net_j_m2"] - heat), 1e-6 * max(1.0, abs(heat)))
        self.assertLess(abs(volume["samples"][0]["e_net_j_m2"] - heat), 1e-6 * max(1.0, abs(heat)))
        self.assertLess(abs(volume["samples"][0]["q_noeud"] - observed["samples"][0]["q_zpf"]), 1e-8)
        self.assertLess(abs(volume["samples"][0]["bilan"]), 1e-9)
        self.assertEqual(volume["n_faces_speciales"], 0)

    def test_maille_sans_decalage_est_la_maille_historique(self):
        self.assertTrue(np.array_equal(mesh_nodes(8.0, 0.005, 0.0), _mesh(8.0, 0.005)))

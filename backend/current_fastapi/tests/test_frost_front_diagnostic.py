"""Fronte enthalpique expérimentale. Le solveur historique reste sur front_depth."""

from __future__ import annotations

import unittest

import numpy as np

from app.services.frost_front_diagnostic import (
    FROZEN,
    INDETERMINATE,
    TRANSITION,
    UNFROZEN,
    front_from_enthalpy,
    observe_propagation,
    phase_of_enthalpy,
)
from app.services.frost_thermal_solver import front_depth, propagate_frost


class PhaseEnthalpie(unittest.TestCase):
    def test_trois_etats_et_labsence_de_latent(self):
        self.assertEqual(phase_of_enthalpy(-10.0, 100.0), FROZEN)
        self.assertEqual(phase_of_enthalpy(0.0, 100.0), FROZEN)
        self.assertEqual(phase_of_enthalpy(40.0, 100.0), TRANSITION)
        self.assertEqual(phase_of_enthalpy(100.0, 100.0), UNFROZEN)
        self.assertEqual(phase_of_enthalpy(140.0, 100.0), UNFROZEN)
        self.assertEqual(phase_of_enthalpy(0.0, 0.0), INDETERMINATE)

    def test_zero_degre_non_gele_ne_donne_pas_la_base(self):
        latent = np.full(5, 100.0)
        enthalpy = latent.copy()
        depths = np.linspace(0.0, 0.4, 5)
        diagnosed = front_from_enthalpy(depths, enthalpy, latent)
        self.assertIsNone(diagnosed["depth_m"])
        self.assertEqual(diagnosed["status"], "non_gele")
        temperature = np.zeros_like(depths)
        self.assertEqual(front_depth(depths, temperature), 0.4)

    def test_fraction_volumique_dans_le_volume_de_controle(self):
        latent = np.full(5, 100.0)
        enthalpy = np.array([-20.0, 50.0, 100.0, 100.0, 100.0])
        depths = np.array([0.0, 0.1, 0.2, 0.3, 0.4])
        diagnosed = front_from_enthalpy(depths, enthalpy, latent)
        self.assertEqual(diagnosed["method"], "fraction_volumique")
        self.assertAlmostEqual(diagnosed["depth_m"], 0.10, places=12)

    def test_colonne_seche_indeterminee(self):
        diagnosed = front_from_enthalpy(np.linspace(0.0, 1.0, 6), np.zeros(6), np.zeros(6))
        self.assertIsNone(diagnosed["depth_m"])
        self.assertEqual(diagnosed["status"], "indetermine")


class Observateur(unittest.TestCase):
    def test_stefan_ne_place_plus_la_front_a_la_base(self):
        observed = observe_propagation(
            [{"materiau": "SOL_A", "epaisseur_m": 8.0}],
            zpf_m=0.5,
            t_end_days=2.0,
            dt_days=0.005,
            dz_fine_m=0.01,
            t_surface=lambda _t: -5.0,
            t_initial=lambda _z: 0.0,
            t_base=lambda _t: 0.0,
            capacity_model="h1",
            sample_times=(2.0,),
        )
        row = observed["samples"][0]
        self.assertAlmostEqual(row["zgel_temperature_m"], 8.0, places=6)
        self.assertIsNotNone(row["zgel_enthalpie_m"])
        self.assertGreater(row["zgel_enthalpie_m"], 0.05)
        self.assertLess(row["zgel_enthalpie_m"], 0.25)
        self.assertTrue(row["flux_identiques"])
        self.assertAlmostEqual(row["e_net_j_m2"], row["delta_h_j_m2"], delta=1e-3)

    def test_la_quantite_reproduit_le_solveur_historique(self):
        common = dict(
            zpf_m=0.5,
            qpf=None,
            t_end_days=1.0,
            dt_days=0.005,
            dz_fine_m=0.01,
            t_surface=lambda _t: -5.0,
            t_initial=lambda _z: 2.0,
            t_base=lambda _t: 2.0,
            capacity_model="h1",
        )
        historic = propagate_frost(
            [{"materiau": "SOL_A", "epaisseur_m": 8.0}],
            sample_times=(1.0,),
            sample_depths={},
            **common,
        )
        observed = observe_propagation(
            [{"materiau": "SOL_A", "epaisseur_m": 8.0}],
            sample_times=(1.0,),
            **{key: value for key, value in common.items() if key != "qpf"},
        )
        self.assertAlmostEqual(observed["samples"][0]["q_zpf"], historic["samples"][0]["q_zpf"], places=9)
        self.assertAlmostEqual(
            observed["samples"][0]["zgel_temperature_m"],
            historic["samples"][0]["zgel_m"],
            places=9,
        )


if __name__ == "__main__":
    unittest.main()

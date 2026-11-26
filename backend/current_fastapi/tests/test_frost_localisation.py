"""Compare les traitements déjà écrits sur Neumann et Stefan.

Sur Neumann, le front lu sur la température est plus proche de l'analytique
que le diagnostic enthalpique. Le traitement enthalpique de production
n'est donc pas remplacé. Le prototype à front mobile ne termine pas
le problème de Stefan monophasique.
"""

from __future__ import annotations

import unittest

from app.services.frost_analytical import neumann_front_depth, stefan_one_phase_front
from app.services.frost_front_diagnostic import observe_propagation
from app.services.frost_materials import (
    H1_C_ICE_J_PER_KG_K,
    H1_C_SKELETON_J_PER_KG_K,
    H1_C_WATER_J_PER_KG_K,
)
from app.services.frost_moving_front import propagate_front_fitted
from app.services.frost_normative_2019 import propagate_frost_2019
from app.services.frost_postprocess import qpf_control
from app.services.frost_thermal_solver import propagate_frost


PROPS = dict(
    rho=1300.0,
    water_fraction=0.32,
    c_skeleton=H1_C_SKELETON_J_PER_KG_K,
    c_water=H1_C_WATER_J_PER_KG_K,
    c_ice=H1_C_ICE_J_PER_KG_K,
    latent_mass=334_000.0,
    lambda_frozen=1.8,
)
COLUMN = [{"materiau": "SOL_A", "epaisseur_m": 8.0}]


def _neumann_bc():
    return dict(
        t_surface=lambda _t: -5.0,
        t_initial=lambda _z: 2.0,
        t_base=lambda _t: 2.0,
        capacity_model="h1",
    )


class FrontLocalisationTests(unittest.TestCase):
    def test_ecart_de_front_neumann_est_une_localisation(self):
        exact = neumann_front_depth(t_days=2.0, lambda_unfrozen=1.1, **PROPS)
        observed = observe_propagation(
            COLUMN, zpf_m=0.5, t_end_days=2.0, dt_days=0.02, dz_fine_m=0.02,
            sample_times=(2.0,), **_neumann_bc(),
        )
        sample = observed["samples"][-1]
        temperature = sample["zgel_temperature_m"]
        enthalpy = sample["zgel_enthalpie_m"]
        self.assertIsNotNone(temperature)
        self.assertAlmostEqual(temperature / 0.02, round(temperature / 0.02), places=5)
        self.assertIsNotNone(enthalpy)
        self.assertLess(abs(temperature - exact), 0.002)
        self.assertLess(abs(temperature - exact), abs(enthalpy - exact))
        gap = qpf_control(exact, temperature)
        self.assertEqual(gap["kind"], "relatif")
        energy = abs(sample["e_net_j_m2"] - sample["delta_h_j_m2"])
        self.assertLess(energy / max(abs(sample["delta_h_j_m2"]), 1.0), 1e-6)

    def test_stefan_et_front_explicite_restent_des_comparaisons(self):
        exact = stefan_one_phase_front(
            t_days=1.0,
            rho=PROPS["rho"],
            water_fraction=PROPS["water_fraction"],
            c_skeleton=PROPS["c_skeleton"],
            c_ice=PROPS["c_ice"],
            latent_mass=PROPS["latent_mass"],
            lambda_frozen=PROPS["lambda_frozen"],
        )
        observed = observe_propagation(
            COLUMN, zpf_m=0.5, t_end_days=1.0, dt_days=0.02, dz_fine_m=0.02,
            sample_times=(1.0,), capacity_model="h1",
            t_surface=lambda _t: -5.0, t_initial=lambda _z: 0.0, t_base=lambda _t: 0.0,
        )
        sample = observed["samples"][-1]
        self.assertGreater(abs(sample["zgel_temperature_m"] - exact), 1.0)
        self.assertIsNotNone(sample["zgel_enthalpie_m"])
        self.assertLess(abs(sample["zgel_enthalpie_m"] - exact), 0.05)
        with self.assertRaises(ZeroDivisionError):
            propagate_front_fitted(
                COLUMN, zpf_m=0.5, qpf=None, t_end_days=1.0, dt_days=0.02, dz_fine_m=0.02,
                t_surface=lambda _t: -5.0, t_initial=lambda _z: 0.0, t_base=lambda _t: 0.0,
            )

    def test_raffiner_sous_la_plateforme_conserve_l_energie(self):
        common = dict(
            zpf_m=0.5, qpf=None, t_end_days=1.0, dt_days=0.02, dz_fine_m=0.05,
            audit=True, sample_times=(1.0,), sample_depths={"z": 0.2}, **_neumann_bc(),
        )
        short = propagate_frost(COLUMN, fine_depth_m=4.0, **common)
        deep = propagate_frost([{"materiau": "SOL_A", "epaisseur_m": 16.0}], fine_depth_m=10.5, **common)
        self.assertGreater(deep["n_nodes"], short["n_nodes"])
        for result in (short, deep):
            last = result["audit"]["energy"][-1]
            self.assertFalse(last["alerte"])
        gap = qpf_control(short["samples"][0]["q_zpf"] if "q_zpf" in short["samples"][0] else short["q_zpf"], deep["q_zpf"])
        self.assertIn(gap["kind"], {"relatif", "qpf_quasi_nul", "reference_quasi_nulle"})

    def test_interface_mixte_est_une_option_pas_le_defaut(self):
        layers = [
            {"materiau": "BB", "epaisseur_m": 0.14},
            {"materiau": "SOL_A", "epaisseur_m": 8.0},
        ]
        common = dict(zpf_m=0.14, qpf=None, t_end_days=0.5, dt_days=0.05, dz_fine_m=0.1)
        legacy = propagate_frost_2019(layers, interface_volume_model="legacy", **common)
        mixed = propagate_frost_2019(layers, interface_volume_model="mixed_material", **common)
        self.assertEqual(legacy["interface_volume_model"], "legacy")
        self.assertEqual(mixed["interface_volume_model"], "mixed_material")
        self.assertEqual(legacy["solver_id"], "propagate_frost_2019")

    def test_profil_2019_le_passage_a_10m_ne_deplace_pas_q(self):
        from app.services.frost_initial import normative_initial_temperature
        from app.services.frost_surface import lcpc_setra_surface

        layers = [{"materiau": "BB", "epaisseur_m": 0.14}, {"materiau": "SOL_A", "epaisseur_m": 20.0}]
        common = dict(
            zpf_m=0.14, qpf=None, t_end_days=5.0, dt_days=0.05, dz_fine_m=0.05,
            sample_times=(5.0,), sample_depths={"zpf": 0.14}, audit=True,
            t_initial=lambda depth: normative_initial_temperature(depth, 0.14),
            t_surface=lcpc_setra_surface, t_base=lambda _t: 14.0, capacity_model="h1",
        )
        short = propagate_frost(layers, fine_depth_m=4.0, **common)
        deep = propagate_frost(layers, fine_depth_m=10.14, **common)
        self.assertEqual(short["samples"][0]["q_zpf"], deep["samples"][0]["q_zpf"])
        self.assertFalse(short["audit"]["energy"][-1]["alerte"])
        self.assertFalse(deep["audit"]["energy"][-1]["alerte"])
        control = qpf_control(short["samples"][0]["q_zpf"], deep["samples"][0]["q_zpf"])
        self.assertEqual(control["relative"], 0.0)

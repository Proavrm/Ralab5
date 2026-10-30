"""Benchmarks analytiques indépendants du maillage gel.

Le problème de Neumann homogène et la conduction pure ne qualifient pas
le chemin multicouche réglementaire.
"""

from __future__ import annotations

import math
import unittest

from app.services.frost_analytical import (
    conduction_extracted_heat,
    conduction_temperature,
    neumann_extracted_heat,
    neumann_front_depth,
    neumann_similarity,
    stefan_one_phase_front,
    stefan_one_phase_heat,
    stefan_one_phase_lambda,
)
from app.services.frost_materials import H1_C_ICE_J_PER_KG_K, H1_C_SKELETON_J_PER_KG_K, H1_C_WATER_J_PER_KG_K
from app.services.frost_thermal_solver import propagate_frost


PROPS = dict(
    rho=1300.0,
    water_fraction=0.32,
    c_skeleton=H1_C_SKELETON_J_PER_KG_K,
    c_water=H1_C_WATER_J_PER_KG_K,
    c_ice=H1_C_ICE_J_PER_KG_K,
    latent_mass=334_000.0,
    lambda_frozen=1.8,
    lambda_unfrozen=1.1,
)


class AnalyticalIdentities(unittest.TestCase):
    def test_stefan_satisfies_its_transcendental_equation(self):
        c_g = 1300.0 * 836.0 + 1300.0 * 0.32 * 2090.0
        latent = 1300.0 * 0.32 * 334_000.0
        lam = stefan_one_phase_lambda(volumetric_heat=c_g, volumetric_latent=latent, surface_drop_c=5.0)
        residual = lam * math.exp(lam * lam) * math.erf(lam) - (c_g * 5.0 / latent) / math.sqrt(math.pi)
        self.assertAlmostEqual(residual, 0.0, places=10)

    def test_one_phase_is_not_the_two_phase_front(self):
        two = neumann_front_depth(t_days=5.0, **PROPS)
        one = stefan_one_phase_front(
            t_days=5.0,
            rho=1300.0,
            water_fraction=0.32,
            c_skeleton=H1_C_SKELETON_J_PER_KG_K,
            c_ice=H1_C_ICE_J_PER_KG_K,
            latent_mass=334_000.0,
            lambda_frozen=1.8,
        )
        self.assertGreater(abs(one - two) / two, 0.02)

    def test_conduction_bounds(self):
        alpha = 1.8 / (1300.0 * H1_C_SKELETON_J_PER_KG_K)
        self.assertAlmostEqual(
            conduction_temperature(0.0, 1.0, diffusivity=alpha, surface_c=-5.0, initial_c=2.0),
            -5.0,
        )
        self.assertAlmostEqual(
            conduction_temperature(5.0, 0.01, diffusivity=alpha, surface_c=-5.0, initial_c=2.0),
            2.0,
            places=3,
        )
        self.assertGreater(
            conduction_extracted_heat(2.0, conductivity=1.8, diffusivity=alpha, surface_c=-5.0, initial_c=2.0),
            conduction_extracted_heat(1.0, conductivity=1.8, diffusivity=alpha, surface_c=-5.0, initial_c=2.0),
        )

    def test_neumann_heat_is_positive(self):
        self.assertGreater(neumann_similarity(**PROPS), 0.0)
        self.assertGreater(neumann_extracted_heat(t_days=1.0, **PROPS), 0.0)
        self.assertGreater(stefan_one_phase_heat(
            t_days=1.0, rho=1300.0, water_fraction=0.32,
            c_skeleton=H1_C_SKELETON_J_PER_KG_K, c_ice=H1_C_ICE_J_PER_KG_K,
            latent_mass=334_000.0, lambda_frozen=1.8,
        ), 0.0)


class NeumannRefinement(unittest.TestCase):
    def _front(self, dz, dt):
        numeric = propagate_frost(
            [{"materiau": "SOL_A", "epaisseur_m": 8.0}],
            zpf_m=0.5,
            qpf=None,
            t_end_days=5.0,
            dt_days=dt,
            dz_fine_m=dz,
            t_surface=lambda _t: -5.0,
            t_initial=lambda _z: 2.0,
            t_base=lambda _t: 2.0,
            capacity_model="h1",
        )
        return numeric["zgel_m"]

    def test_dyadic_meshes_report_the_same_phase_change_node(self):
        exact = neumann_front_depth(t_days=5.0, **PROPS)
        coarse = self._front(0.01, 0.005)
        fine = self._front(0.0025, 0.005)
        self.assertAlmostEqual(coarse, fine, places=6)
        self.assertAlmostEqual(coarse, 0.22, places=6)
        self.assertGreater(abs(coarse - exact), 0.001)

    def test_time_step_moves_the_reported_front(self):
        exact = neumann_front_depth(t_days=5.0, **PROPS)
        slow = self._front(0.0025, 0.02)
        fast = self._front(0.0025, 0.001)
        self.assertGreater(abs(slow - exact), abs(fast - exact))

    def test_conduction_temperature_stays_close(self):
        alpha = 1.8 / (1300.0 * H1_C_SKELETON_J_PER_KG_K)
        numeric = propagate_frost(
            [{
                "materiau": "SOL_A", "epaisseur_m": 8.0, "w_pct": 0.0,
                "rho": 1300.0, "lambda_g": 1.8, "lambda_ng": 1.8,
            }],
            zpf_m=0.5,
            qpf=None,
            t_end_days=1.0,
            dt_days=0.005,
            dz_fine_m=0.02,
            t_surface=lambda _t: -5.0,
            t_initial=lambda _z: 2.0,
            t_base=lambda _t: 2.0,
            capacity_model="h1",
            sample_times=(1.0,),
            sample_depths={"z020": 0.20},
        )
        exact = conduction_temperature(0.20, 1.0, diffusivity=alpha, surface_c=-5.0, initial_c=2.0)
        self.assertAlmostEqual(numeric["samples"][0]["z020"], exact, delta=0.02)


if __name__ == "__main__":
    unittest.main()

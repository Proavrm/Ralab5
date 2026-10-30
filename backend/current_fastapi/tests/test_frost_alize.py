"""Qualification du moteur gel 1D. Les cibles Alizé ne sont pas des constantes du solveur."""

from __future__ import annotations

import math
import unittest

from app.services.alize_gel import run_gel_payload
from app.services.frost_materials import resolve_layer
from app.services.frost_platform import compute_qpf, compute_qg, qm_from_thaw_search
from app.services.frost_surface import (
    cumulative_surface_index,
    lcpc_setra_surface,
    surface_table,
    surface_temperature,
    temporary_surface,
)
from app.services.frost_initial import initial_temperature, temporary_initial_profile
from app.services.frost_thermal_solver import propagate_frost, t0_lcpc, tsurf_lcpc
from app.services.frost_validation import REFERENCES, replay_case


def _neumann_depth(t_days: float) -> float:
    rho, w = 1300.0, 0.32
    cs, cw, ci, latent_mass = 0.2 * 4184.0, 4184.0, 0.5 * 4184.0, 334000.0
    c_ng = rho * cs + rho * w * cw
    c_g = rho * cs + rho * w * ci
    latent = rho * w * latent_mass
    lam_g, lam_u = 1.8, 1.1
    alpha_f, alpha_u = lam_g / c_g, lam_u / c_ng
    ts, ti = -5.0, 2.0

    def residual(eta: float) -> float:
        neu = eta * math.sqrt(alpha_f / alpha_u)
        cold = lam_g * (-ts) * math.exp(-eta * eta) / (math.sqrt(math.pi * alpha_f) * math.erf(eta))
        warm = lam_u * ti * math.exp(-neu * neu) / (math.sqrt(math.pi * alpha_u) * math.erfc(neu))
        return cold - warm - latent * eta * math.sqrt(alpha_f)

    lo, hi = 1e-4, 2.0
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        if residual(mid) > 0:
            lo = mid
        else:
            hi = mid
    eta = 0.5 * (lo + hi)
    return 2.0 * eta * math.sqrt(alpha_f * t_days * 86400.0)


class FrostPhysicsTests(unittest.TestCase):
    def test_neumann_front(self):
        analytical = _neumann_depth(5.0)
        result = propagate_frost(
            [{"materiau": "SOL_A", "epaisseur_m": 8.0}],
            zpf_m=0.5,
            qpf=None,
            t_end_days=5.0,
            dt_days=0.005,
            dz_fine_m=0.01,
            t_surface=lambda _t: -5.0,
            t_initial=lambda _z: 2.0,
            t_base=lambda _t: 2.0,
        )
        self.assertAlmostEqual(result["zgel_m"], analytical, delta=0.015)

    def test_missing_thermal_property_blocks(self):
        with self.assertRaises(ValueError):
            resolve_layer({"epaisseur_m": 0.1, "rho": 2000})
        with self.assertRaises(ValueError):
            compute_qg(epaisseur_peu_gelive_m=0.2, pente_gonflement=0.5, configuration="SGp")

    def test_qpf_responds_to_hn_qg_qm(self):
        base = compute_qpf(an=12, hn_m=0.50, qg=0, qm=0)
        deeper = compute_qpf(an=12, hn_m=0.80, qg=0, qm=0)
        with_qg = compute_qpf(an=12, hn_m=0.50, qg=2.5, qm=0)
        with_qm = compute_qpf(an=12, hn_m=0.50, qg=0, qm=0.45)
        self.assertAlmostEqual(base["Qpf"], 5.0, places=6)
        self.assertGreater(deeper["Qpf"], base["Qpf"])
        self.assertAlmostEqual(with_qg["Qpf"], base["Qpf"] + 2.5, places=6)
        self.assertAlmostEqual(with_qm["Qpf"], base["Qpf"] + 0.45, places=6)
        found = qm_from_thaw_search(lambda e: 1.0 + e / 100.0, step_cm=0.5, e_max_cm=20)
        self.assertAlmostEqual(found["value"], 0.5, places=6)

    def test_athenza_thicker_gb_increases_ia(self):
        thin = replay_case("ATHENZA_9_GB4")
        thick = replay_case("ATHENZA_10_GB4")
        self.assertEqual(thin["solver_status"], "calculated")
        self.assertGreater(thick["ia"], thin["ia"])
        self.assertNotEqual(thin["ia"], REFERENCES["ATHENZA_9_GB4"]["ia"])

    def test_lambda_and_water_change_ia(self):
        base = replay_case("ATHENZA_9_GB4")
        gb = dict(REFERENCES["ATHENZA_9_GB4"]["layers"][1])
        sol = REFERENCES["ATHENZA_9_GB4"]["layers"][2]
        bb = REFERENCES["ATHENZA_9_GB4"]["layers"][0]
        colder = propagate_frost(
            [bb, {**gb, "lambda_ng": 1.2, "lambda_g": 1.2}, sol],
            zpf_m=0.15, qpf=5.0, t_end_days=30,
        )
        wet = propagate_frost(
            [bb, {**gb, "w_pct": 8.0}, sol],
            zpf_m=0.15, qpf=5.0, t_end_days=30,
        )
        self.assertNotAlmostEqual(colder["ia_c_j"], base["ia"], delta=0.2)
        self.assertNotAlmostEqual(wet["ia_c_j"], base["ia"], delta=0.2)

    def test_dt_refinement_is_stable(self):
        layers = REFERENCES["ATHENZA_9_GB4"]["layers"]
        coarse = propagate_frost(layers, zpf_m=0.15, qpf=5.0, t_end_days=20, dt_days=0.005)
        fine = propagate_frost(layers, zpf_m=0.15, qpf=5.0, t_end_days=20, dt_days=0.0025)
        self.assertAlmostEqual(fine["ia_c_j"], coarse["ia_c_j"], delta=0.15)

    def test_payload_runs_1d_when_support_is_assumed(self):
        layers = [
            {"materiau": "BBSG3", "epaisseur": 6, "famille": "bitumineux"},
            {"materiau": "GB4", "epaisseur": 10, "famille": "bitumineux"},
        ]
        gel = {"an": 12, "hn_m": 0.5, "qg": 0, "qm": 0, "sol_a_assumed": True, "ir": 80}
        out = run_gel_payload(gel, layers)
        alize = out["results"]["alize_1d"]
        self.assertEqual(alize["status"], "calculated")
        self.assertEqual(alize["role"], "methode_principale")
        self.assertAlmostEqual(alize["IA"]["value"], 94.6, delta=1.5)
        self.assertNotAlmostEqual(alize["IA"]["value"], 92.8, delta=0.05)
        self.assertGreater(abs(alize["IA"]["value"] - out["results"]["IA_simplifiee"]["value"]), 5)
        blocked = run_gel_payload({"an": 12, "hn_m": 0.5, "qg": 0, "qm": 0}, layers)
        self.assertEqual(blocked["results"]["alize_1d"]["status"], "donnees_insuffisantes")
        self.assertIsNone(blocked["results"]["IA_alize"])

    def test_incomplete_cases_are_not_replayed(self):
        row = replay_case("VENISSIEUX")
        self.assertEqual(row["status"], "REFERENCE_PARTIELLE_NON_REJOUABLE")
        self.assertIsNone(row["ia"])

    def test_bhns_and_combronde_are_replayed_from_stated_structures(self):
        ne0 = replay_case("BHNS_NE0")
        ne6 = replay_case("BHNS_NE6")
        combronde = replay_case("COMBRONDE_CHAUSSEE_PL")
        for row in (ne0, ne6, combronde):
            self.assertEqual(row["solver_status"], "calculated", row["cas"])
            self.assertIsNotNone(row["ia"])
            self.assertIn(row["status"], {"QUALIFIE", "A_ANALYSER", "NON_QUALIFIE"})
        self.assertEqual(len(REFERENCES["BHNS_NE6"]["layers"]), 4)
        self.assertAlmostEqual(combronde["qpf_trace"]["Qpf"], 6.34, places=2)
        self.assertEqual(REFERENCES["COMBRONDE_CHAUSSEE_PL"]["layers"][2]["materiau"], "PF")

    def test_replayable_battery_statuses(self):
        allowed = {"QUALIFIE", "A_ANALYSER", "NON_QUALIFIE"}
        for name, case in REFERENCES.items():
            if not case.get("replay"):
                continue
            row = replay_case(name)
            self.assertIn(row["status"], allowed, name)
            self.assertIsNotNone(row["ia"])
            self.assertEqual(row["source_type"], "calculated")


class SurfaceLawTests(unittest.TestCase):
    def test_default_law_and_exact_index(self):
        self.assertEqual(surface_temperature(0.0), 1.0)
        self.assertEqual(tsurf_lcpc(0.0), 1.0)
        self.assertAlmostEqual(lcpc_setra_surface(0.06), 0.0, places=12)
        self.assertEqual(cumulative_surface_index(0.06), 0.0)
        self.assertGreater(cumulative_surface_index(10.0), cumulative_surface_index(5.0))

    def test_experimental_table_does_not_stick(self):
        table = surface_table(((0.0, 3.0), (10.0, -4.0)))
        with temporary_surface(table):
            self.assertAlmostEqual(surface_temperature(0.0), 3.0)
            self.assertAlmostEqual(tsurf_lcpc(5.0), -0.5)
            with self.assertRaises(ValueError):
                cumulative_surface_index(5.0)
        self.assertEqual(surface_temperature(0.0), 1.0)
        self.assertAlmostEqual(tsurf_lcpc(0.1), lcpc_setra_surface(0.1))


class InitialProfileTests(unittest.TestCase):
    def test_nominal_profile_is_continuous(self):
        self.assertEqual(initial_temperature(0.0, 0.15), 1.0)
        self.assertEqual(t0_lcpc(0.15, 0.15), 1.0)
        self.assertAlmostEqual(t0_lcpc(5.15, 0.15), 1.0 + 13.0 * 5.0 / 10.0)
        self.assertEqual(t0_lcpc(10.15, 0.15), 14.0)

    def test_experimental_profile_does_not_stick(self):
        with temporary_initial_profile(plateau_c=0.5, reach_m=8.0, deep_c=13.0):
            self.assertEqual(t0_lcpc(0.0, 0.14), 0.5)
            self.assertEqual(t0_lcpc(0.14 + 8.0, 0.14), 13.0)
        self.assertEqual(t0_lcpc(0.0, 0.14), 1.0)
        self.assertEqual(t0_lcpc(10.14, 0.14), 14.0)


if __name__ == "__main__":
    unittest.main()

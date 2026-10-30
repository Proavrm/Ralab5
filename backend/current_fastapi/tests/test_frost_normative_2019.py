"""Chemin gel 2019, à côté du moteur historique. Aucune fiche n'est recalculée."""

from __future__ import annotations

import unittest

from app.services.alize_gel import compute_qng
from app.services.frost_analytical import neumann_front_depth, surface_frost_index_equation_18
from app.services.frost_initial import initial_temperature, normative_initial_temperature
from app.services.frost_materials import (
    H1_C_ICE_J_PER_KG_K,
    H1_C_SKELETON_J_PER_KG_K,
    H1_C_WATER_J_PER_KG_K,
    NORMATIVE_D16,
    library_properties,
    normative_properties,
    volumetric_capacities,
    volumetric_capacities_h1,
)
from app.services.frost_normative_2019 import propagate_frost_2019
from app.services.frost_platform import compute_qg, qg_configuration_b, qg_configuration_c
from app.services.frost_thermal_solver import propagate_frost
from app.services.frost_validation import replay_case


THIN = [
    {"materiau": "BBSG", "epaisseur_m": 0.06},
    {"materiau": "GB", "epaisseur_m": 0.10},
]
THICK = [
    {"materiau": "BBSG", "epaisseur_m": 0.06},
    {"materiau": "GB", "epaisseur_m": 0.12},
    {"materiau": "GNT", "epaisseur_m": 0.35},
]


def _historical(layers, zpf, qpf, **kwargs):
    column = [dict(layer) for layer in layers]
    column.append({"materiau": "SOL_A", "epaisseur_m": 40.0})
    return propagate_frost(column, zpf_m=zpf, qpf=qpf, t_end_days=80.0, **kwargs)


class ProfilNormatif(unittest.TestCase):
    def test_temperatures_du_paragraphe_622(self):
        zpf = 0.53
        self.assertEqual(normative_initial_temperature(0.0, zpf), 1.0)
        self.assertEqual(normative_initial_temperature(-0.01, zpf), 1.0)
        self.assertAlmostEqual(
            normative_initial_temperature(zpf, zpf),
            1.0 + 13.0 * zpf / (zpf + 10.0),
            places=12,
        )
        self.assertEqual(normative_initial_temperature(zpf + 10.0, zpf), 14.0)
        self.assertEqual(normative_initial_temperature(zpf + 12.0, zpf), 14.0)
        self.assertEqual(initial_temperature(zpf, zpf), 1.0)

    def test_continuite_aux_interfaces(self):
        zpf = 0.53
        for depth in (0.06, 0.18, zpf, zpf + 10.0):
            left = normative_initial_temperature(depth - 1e-6, zpf)
            right = normative_initial_temperature(depth + 1e-6, zpf)
            self.assertAlmostEqual(left, right, places=5)


class ParametresEtQg(unittest.TestCase):
    def test_d16_historique_et_normatif(self):
        for code in ("BB", "GB", "GNT", "GC", "SOL_A"):
            historical = library_properties(code)
            normative = normative_properties(code)
            for key in ("rho", "w_pct", "lambda_ng", "lambda_g"):
                self.assertEqual(historical[key], normative[key])
        self.assertEqual(normative_properties("EME")["rho"], 2390.0)
        self.assertEqual(NORMATIVE_D16["EME"]["lambda_ng"], 2.35)
        with self.assertRaises(ValueError):
            library_properties("EME")
        with self.assertRaises(ValueError):
            normative_properties("GRAVE 0/80")

    def test_capacites_h1_separees_de_lhistorique(self):
        layer = {"rho": 1300.0, "w_pct": 32.0}
        historical = volumetric_capacities(layer)
        normative = volumetric_capacities_h1(layer)
        self.assertNotEqual(historical["c_ng"], normative["c_ng"])
        self.assertEqual(H1_C_SKELETON_J_PER_KG_K, 836.0)
        self.assertEqual(H1_C_WATER_J_PER_KG_K, 4180.0)
        self.assertEqual(H1_C_ICE_J_PER_KG_K, 2090.0)
        self.assertEqual(normative["capacity_source"], "NF P 98-086:2019 tableau H.1")

    def test_equation_13_et_14_et_entrees_insuffisantes(self):
        self.assertEqual(qg_configuration_b(0.10)["value"], 4.0)
        self.assertEqual(qg_configuration_b(0.25)["value"], 4.0)
        self.assertAlmostEqual(qg_configuration_b(0.5)["value"], 2.0)
        self.assertAlmostEqual(qg_configuration_b(1.0)["value"], 1.0)
        self.assertEqual(qg_configuration_b(1.2)["value"], 0.0)
        with self.assertRaises(ValueError):
            qg_configuration_b(0.05)
        self.assertAlmostEqual(qg_configuration_c(ap=12, hp_m=0.5, pp=0.4, pg=1.5)["value"], 2.5)
        self.assertAlmostEqual(qg_configuration_c(ap=12, hp_m=0.2, pp=0.4, pg=1.5)["value"], 1.6)
        self.assertAlmostEqual(qg_configuration_c(ap=12, hp_m=0.2, pp=0.4, pg=0.8)["value"], 2.05)
        with self.assertRaises(ValueError):
            qg_configuration_c(ap=12, hp_m=-0.1, pp=0.4, pg=0.8)
        with self.assertRaises(ValueError):
            qg_configuration_c(ap=12, hp_m=0.2, pp=0.0, pg=0.8)
        with self.assertRaises(ValueError):
            compute_qg(configuration="b", pente_gonflement=0.4, epaisseur_peu_gelive_m=0.2)

    def test_qng_porte_le_numero_de_lequation_15(self):
        qng = compute_qng(an=12.0, hn_m=0.5)
        self.assertAlmostEqual(qng["value"], 5.0, places=9)
        self.assertIn("équation 15", qng["source_reference"])
        self.assertNotIn("Éq. 7", qng["source_reference"])

    def test_grave_080_nest_pas_inventee(self):
        with self.assertRaises(ValueError):
            propagate_frost_2019(
                [{"materiau": "GRAVE 0/80", "epaisseur_m": 0.30}],
                zpf_m=0.30,
                qpf=5.0,
                t_end_days=1.0,
            )


class Propagation2019(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hist_thin = _historical(THIN, 0.16, 5.0, dt_days=0.005, dz_fine_m=0.005)
        cls.new_thin = propagate_frost_2019(THIN, zpf_m=0.16, qpf=5.0, dt_days=0.005, dz_fine_m=0.005)
        cls.hist_thick = _historical(THICK, 0.53, 5.0, dt_days=0.005, dz_fine_m=0.005)
        cls.new_thick = propagate_frost_2019(
            THICK, zpf_m=0.53, qpf=5.0, dt_days=0.005, dz_fine_m=0.005, audit=True,
            sample_times=(20.0,), sample_depths={},
        )
        cls.mesh = {}
        for dz in (0.01, 0.005, 0.0025):
            cls.mesh[dz] = propagate_frost_2019(
                THICK, zpf_m=0.53, qpf=5.0, dt_days=0.005, dz_fine_m=dz,
                sample_times=(20.0,), sample_depths={},
            )
        cls.steps = {}
        for dt in (0.02, 0.005, 0.001):
            cls.steps[dt] = propagate_frost_2019(
                THICK, zpf_m=0.53, qpf=5.0, dt_days=dt, dz_fine_m=0.005,
                sample_times=(20.0,), sample_depths={},
            )

    def test_le_chemin_2019_est_explicite_et_le_defaut_reste_historique(self):
        self.assertEqual(self.new_thick["path"], "nf_p98_086_2019")
        self.assertAlmostEqual(self.new_thick["sol_a_below_platform_m"], 40.0, places=6)
        self.assertNotIn("path", self.hist_thick)
        default = propagate_frost(
            [{"materiau": "SOL_A", "epaisseur_m": 8.0}],
            zpf_m=0.5, qpf=None, t_end_days=2.0, dt_days=0.02, dz_fine_m=0.02,
        )
        named = propagate_frost(
            [{"materiau": "SOL_A", "epaisseur_m": 8.0}],
            zpf_m=0.5, qpf=None, t_end_days=2.0, dt_days=0.02, dz_fine_m=0.02,
            capacity_model="historical",
        )
        self.assertEqual(default["is_c_j"], named["is_c_j"])
        self.assertEqual(default["zgel_m"], named["zgel_m"])

    def test_le_profil_normatif_deplace_is(self):
        for historical, normative in (
            (self.hist_thin, self.new_thin),
            (self.hist_thick, self.new_thick),
        ):
            self.assertEqual(historical["status"], "calculated")
            self.assertEqual(normative["status"], "calculated")
            self.assertGreater(abs(normative["is_c_j"] - historical["is_c_j"]), 0.05)

    def test_convergence_et_energie(self):
        coarse = self.mesh[0.01]["samples"][0]["q_zpf"]
        mid = self.mesh[0.005]["samples"][0]["q_zpf"]
        fine = self.mesh[0.0025]["samples"][0]["q_zpf"]
        self.assertNotEqual(coarse, fine)
        self.assertLess(abs(mid - fine) / fine, abs(coarse - fine) / fine)
        for point in self.new_thick["audit"]["energy"]:
            self.assertIsNotNone(point["rel"])
            self.assertLess(abs(point["rel"]), 1e-8)

    def test_releve(self):
        def line(name, result):
            sample = result.get("samples") or [{}]
            q20 = sample[0].get("q_zpf")
            return (
                f"{name} t={result['temps_j']:.4f} z={result['zgel_m']:.4f} "
                f"IS={result['is_c_j']:.4f} IA={result['ia_c_j']:.4f} q20={q20}"
            )
        print(line("hist mince", self.hist_thin))
        print(line("2019 mince", self.new_thin))
        print(line("hist epaisse", self.hist_thick))
        print(line("2019 epaisse", self.new_thick))
        for dz, result in self.mesh.items():
            print(line(f"maille {dz}", result))
        for dt, result in self.steps.items():
            print(line(f"pas {dt}", result))
        replay = replay_case("ATHENZA_10_GB4")
        print(f"athenza solver IA={replay['ia']} ref={replay['ia_ref']}")

    def test_integrale_de_surface_independante(self):
        analytical = surface_frost_index_equation_18(self.new_thick["temps_j"])
        self.assertLess(abs(self.new_thick["is_c_j"] - analytical) / analytical, 0.005)

    def test_neumann_independant_du_solveur(self):
        analytical = neumann_front_depth(
            t_days=5.0,
            rho=1300.0,
            water_fraction=0.32,
            c_skeleton=H1_C_SKELETON_J_PER_KG_K,
            c_water=H1_C_WATER_J_PER_KG_K,
            c_ice=H1_C_ICE_J_PER_KG_K,
            latent_mass=334_000.0,
            lambda_frozen=1.8,
            lambda_unfrozen=1.1,
        )
        numeric = propagate_frost(
            [{"materiau": "SOL_A", "epaisseur_m": 8.0}],
            zpf_m=0.5,
            qpf=None,
            t_end_days=5.0,
            dt_days=0.005,
            dz_fine_m=0.01,
            t_surface=lambda _t: -5.0,
            t_initial=lambda _z: 2.0,
            t_base=lambda _t: 2.0,
            capacity_model="h1",
        )
        self.assertAlmostEqual(numeric["zgel_m"], analytical, delta=0.02)

    def test_athenza_reste_une_comparaison_externe(self):
        replay = replay_case("ATHENZA_10_GB4")
        normative = self.new_thin
        self.assertIsNotNone(replay["ia"])
        self.assertGreater(abs(replay["ia"] - 92.8) / 92.8, 0.005)
        self.assertNotAlmostEqual(normative["ia_c_j"], replay["ia"], places=1)


def _sample_q(result):
    return result["samples"][0]["q_zpf"]


if __name__ == "__main__":
    unittest.main(verbosity=2)

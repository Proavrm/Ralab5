"""Charge spéciale multiroues : rotation, équivalence routière, Kalmar."""

from __future__ import annotations

import math
import unittest

import numpy as np

from app.services.alize_mecanique import compute_mecanical_strains, resolve_charge
from app.services.alize_special_load import (
    compute_special_load_strains,
    contact_radius_m,
    engineering_shear,
    principal_horizontal,
    rotate_horizontal_tensor,
    run_special_matrix_payload,
)
from app.services.alize_special_load_presets import kalmar_cases

# Hypothèses d'essai pour exercer le moteur. Ce ne sont pas des données dossier.
ESSAI_E_GNT_MPA = 100.0
ESSAI_NU = 0.35
ESSAI_INTERFACE = "collé"


def _cournon_layers():
    return [
        {
            "ordre": 1,
            "fonction": "Roulement",
            "materiau": "BBSG3",
            "famille": "bitumineux",
            "epaisseur": 5,
            "module": 7000,
            "poisson": 0.35,
            "interface_inf": "collé",
        },
        {
            "ordre": 2,
            "fonction": "Assise",
            "materiau": "GB4",
            "famille": "bitumineux",
            "epaisseur": 12,
            "module": 14600,
            "poisson": 0.35,
            "interface_inf": "collé",
        },
    ]


def _cournon_platform():
    return {
        "arase": {"E": 80, "module": 80, "module_source": "explicit"},
        "plateforme": {"classe_plateforme": "PF2qs", "module_plateforme_calcul": 80},
        "module_source": "explicit",
        "poisson": 0.35,
    }


def _loire_layers(gb_cm=12.0, gnt_cm=8.0, e_gnt=ESSAI_E_GNT_MPA):
    common = {
        "famille": "bitumineux",
        "module": 15808,
        "poisson": ESSAI_NU,
        "interface_inf": ESSAI_INTERFACE,
        "epaisseur": gb_cm,
    }
    return [
        {"ordre": 1, "materiau": "GB-Perf", "fonction": "Assise", **common},
        {"ordre": 2, "materiau": "GB-Perf", "fonction": "Assise", **common},
        {
            "ordre": 3,
            "materiau": "GNT 0/20",
            "fonction": "Réglage",
            "famille": "GNT",
            "epaisseur": gnt_cm,
            "module": e_gnt,
            "poisson": ESSAI_NU,
            "interface_inf": ESSAI_INTERFACE,
            "meta": {"module_statut": "hypothese"},
        },
    ]


def _loire_platform():
    return {
        "support_designation": "PF traitée grave ciment — E calcul",
        "arase": {"E": 200, "module": 200, "module_source": "explicit"},
        "plateforme": {
            "type_support": "grave_ciment",
            "module_plateforme_calcul": 200,
        },
        "module_source": "explicit",
        "poisson": ESSAI_NU,
    }


class TensorRotationTests(unittest.TestCase):
    def test_angles(self):
        eps_r = np.array([2.0])
        eps_t = np.array([-4.0])
        ex, ey, exy = rotate_horizontal_tensor(eps_r, eps_t, np.array([0.0]))
        self.assertAlmostEqual(float(ex[0]), 2.0)
        self.assertAlmostEqual(float(ey[0]), -4.0)
        self.assertAlmostEqual(float(exy[0]), 0.0)
        self.assertAlmostEqual(float(engineering_shear(exy)[0]), 0.0)

        ex, ey, exy = rotate_horizontal_tensor(eps_r, eps_t, np.array([math.pi / 2]))
        self.assertAlmostEqual(float(ex[0]), -4.0)
        self.assertAlmostEqual(float(ey[0]), 2.0)
        self.assertAlmostEqual(float(exy[0]), 0.0, places=12)

        ex, ey, exy = rotate_horizontal_tensor(eps_r, eps_t, np.array([math.pi / 4]))
        self.assertAlmostEqual(float(ex[0]), -1.0)
        self.assertAlmostEqual(float(ey[0]), -1.0)
        self.assertAlmostEqual(float(exy[0]), 3.0)
        self.assertAlmostEqual(float(engineering_shear(exy)[0]), 6.0)
        p1, p2 = principal_horizontal(ex, ey, exy)
        self.assertAlmostEqual(float(max(p1[0], p2[0])), 2.0)
        self.assertAlmostEqual(float(min(p1[0], p2[0])), -4.0)


class RoadEquivalenceTests(unittest.TestCase):
    def test_single_wheel_matches_legacy(self):
        params = {
            "charge_type": "roue_isolee",
            "charge_pression": 0.662,
            "charge_poids_roue": 32.5,
        }
        legacy = compute_mecanical_strains(
            layers=_cournon_layers(), platform=_cournon_platform(), params=params,
        )
        charge = resolve_charge(params)
        radius = charge["rayon_m"]
        wheels = [{
            "id": "R1",
            "x_m": 0.0,
            "y_m": 0.0,
            "force_kn": 32.5,
            "pressure_mpa": 0.662,
            "radius_m": radius,
        }]
        points = [(0.0, 0.0), (0.5 * radius, 0.0)]
        fresh = compute_special_load_strains(
            layers=_cournon_layers(),
            platform=_cournon_platform(),
            wheels=wheels,
            points=points,
        )
        self.assertEqual(fresh["eps_t"]["udef"], legacy["epsT_calc"])
        self.assertEqual(fresh["eps_z"]["udef"], legacy["epsZ_calc"])

    def test_dual_wheel_matches_legacy(self):
        params = {
            "charge_type": "autre_jumelage",
            "charge_pression": 0.662,
            "charge_poids_roue": 32.5,
            "charge_entraxe": 0.375,
        }
        legacy = compute_mecanical_strains(
            layers=_cournon_layers(), platform=_cournon_platform(), params=params,
        )
        charge = resolve_charge(params)
        half = charge["entraxe_m"] / 2.0
        radius = charge["rayon_m"]
        wheels = [
            {"id": "G", "x_m": -half, "y_m": 0.0, "force_kn": 32.5, "pressure_mpa": 0.662, "radius_m": radius},
            {"id": "D", "x_m": half, "y_m": 0.0, "force_kn": 32.5, "pressure_mpa": 0.662, "radius_m": radius},
        ]
        points = [(0.0, 0.0), (half, 0.0), (half + 0.5 * radius, 0.0)]
        fresh = compute_special_load_strains(
            layers=_cournon_layers(),
            platform=_cournon_platform(),
            wheels=wheels,
            points=points,
        )
        self.assertEqual(fresh["eps_t"]["udef"], legacy["epsT_calc"])
        self.assertEqual(fresh["eps_z"]["udef"], legacy["epsZ_calc"])

    def test_special_charge_does_not_fall_back_to_french_axle(self):
        with self.assertRaises(ValueError):
            resolve_charge({"charge_type": "charge_speciale"})


class SpecialGeometryTests(unittest.TestCase):
    def test_two_gb_layers_stay_separate(self):
        out = compute_special_load_strains(
            layers=_loire_layers(12, 8),
            platform=_loire_platform(),
            wheels=kalmar_cases()["av_charge"][:1],
            points=[(0.0, 0.0)],
        )
        self.assertEqual(out["stack"]["H_mm"][:3], [120.0, 120.0, 80.0])
        self.assertEqual(out["stack"]["n_couches_finies"], 3)
        self.assertEqual(out["stack"]["materiaux"][0], "GB-Perf")
        self.assertEqual(out["stack"]["materiaux"][1], "GB-Perf")
        self.assertEqual(out["stack"]["materiaux"][2], "GNT 0/20")
        self.assertEqual(out["stack"]["materiaux"][3], "PF traitée grave ciment — E calcul")
        self.assertNotEqual(out["stack"]["E_mpa"][2], out["stack"]["E_mpa"][3])
        self.assertAlmostEqual(out["depths"]["z_eps_t_mm"], 239.99, places=2)
        self.assertAlmostEqual(out["depths"]["z_eps_z_mm"], 320.01, places=2)

    def test_missing_gnt_modulus_blocks(self):
        layers = _loire_layers()
        layers[2]["module"] = None
        with self.assertRaises(ValueError):
            compute_special_load_strains(
                layers=layers,
                platform=_loire_platform(),
                wheels=kalmar_cases()["av_charge"][:1],
                points=[(0.0, 0.0)],
            )

    def test_undefined_interface_blocks(self):
        layers = _loire_layers()
        layers[1]["interface_inf"] = "a_definir"
        with self.assertRaises(ValueError):
            compute_special_load_strains(
                layers=layers,
                platform=_loire_platform(),
                wheels=kalmar_cases()["av_charge"][:1],
                points=[(0.0, 0.0)],
            )

    def test_translation_shifts_the_maximum(self):
        wheels = kalmar_cases()["av_charge"]
        grid = {"x_min": -2.0, "x_max": 2.0, "y_min": -0.3, "y_max": 0.3, "step_x": 0.2, "step_y": 0.2}
        base = compute_special_load_strains(
            layers=_loire_layers(), platform=_loire_platform(), wheels=wheels, grid=grid,
        )
        shift = 1.0
        moved = [{**wheel, "x_m": wheel["x_m"] + shift} for wheel in wheels]
        grid_moved = {**grid, "x_min": grid["x_min"] + shift, "x_max": grid["x_max"] + shift}
        shifted = compute_special_load_strains(
            layers=_loire_layers(), platform=_loire_platform(), wheels=moved, grid=grid_moved,
        )
        self.assertAlmostEqual(shifted["eps_t"]["udef"], base["eps_t"]["udef"], places=2)
        self.assertAlmostEqual(shifted["eps_z"]["udef"], base["eps_z"]["udef"], places=2)
        moved_peak = compute_special_load_strains(
            layers=_loire_layers(),
            platform=_loire_platform(),
            wheels=moved,
            points=[(base["eps_t"]["x_m"] + shift, base["eps_t"]["y_m"])],
        )
        self.assertAlmostEqual(moved_peak["eps_t"]["udef"], base["eps_t"]["udef"], places=2)
        self.assertAlmostEqual(moved_peak["eps_t"]["x_m"], base["eps_t"]["x_m"] + shift, places=6)
        self.assertAlmostEqual(moved_peak["eps_t"]["y_m"], base["eps_t"]["y_m"], places=6)

    def test_quarter_turn_swaps_horizontal_components(self):
        radius = contact_radius_m(32.5, 0.662)
        wheel = {"id": "R1", "x_m": 0.4, "y_m": 0.0, "force_kn": 32.5, "pressure_mpa": 0.662, "radius_m": radius}
        original = compute_special_load_strains(
            layers=_cournon_layers(),
            platform=_cournon_platform(),
            wheels=[wheel],
            points=[(0.7, 0.0)],
        )
        turned = compute_special_load_strains(
            layers=_cournon_layers(),
            platform=_cournon_platform(),
            wheels=[{**wheel, "x_m": 0.0, "y_m": 0.4}],
            points=[(0.0, 0.7)],
        )
        self.assertAlmostEqual(turned["eps_t"]["eps_x_udef"], original["eps_t"]["eps_y_udef"], places=2)
        self.assertAlmostEqual(turned["eps_t"]["eps_y_udef"], original["eps_t"]["eps_x_udef"], places=2)
        self.assertAlmostEqual(turned["eps_t"]["udef"], original["eps_t"]["udef"], places=2)

    def test_front_axle_is_symmetric(self):
        grid = {"x_min": -2.0, "x_max": 2.0, "y_min": -0.3, "y_max": 0.3, "step_x": 0.2, "step_y": 0.2}
        wheels = kalmar_cases()["av_charge"]
        direct = compute_special_load_strains(
            layers=_loire_layers(), platform=_loire_platform(), wheels=wheels, grid=grid,
        )
        mirrored = compute_special_load_strains(
            layers=_loire_layers(),
            platform=_loire_platform(),
            wheels=[{**wheel, "x_m": -wheel["x_m"]} for wheel in wheels],
            grid=grid,
        )
        self.assertAlmostEqual(direct["eps_t"]["udef"], mirrored["eps_t"]["udef"], places=2)
        self.assertAlmostEqual(abs(direct["eps_t"]["x_m"]), abs(mirrored["eps_t"]["x_m"]), places=6)
        self.assertAlmostEqual(direct["eps_z"]["udef"], mirrored["eps_z"]["udef"], places=2)
        x_peak = direct["eps_t"]["x_m"]
        y_peak = direct["eps_t"]["y_m"]
        pair = compute_special_load_strains(
            layers=_loire_layers(),
            platform=_loire_platform(),
            wheels=wheels,
            points=[(x_peak, y_peak), (-x_peak, y_peak)],
        )
        left, right = pair["evaluated_points"]
        self.assertAlmostEqual(left["udef"], right["udef"], places=2)
        self.assertAlmostEqual(left["eps_x_udef"], right["eps_x_udef"], places=2)
        self.assertAlmostEqual(left["eps_y_udef"], right["eps_y_udef"], places=2)
        self.assertFalse(direct["reglementaire"])

    def test_matrix_keeps_two_distinct_gb_layers(self):
        params = {
            "charge_type": "charge_speciale",
            "special_load": {"wheels": kalmar_cases()["av_charge"][:1]},
            "special_grid": {
                "x_min": 0.0, "x_max": 0.0, "y_min": 0.0, "y_max": 0.0,
                "step_x": 0.1, "step_y": 0.1,
            },
        }
        out = run_special_matrix_payload(
            layers=_loire_layers(),
            platform=_loire_platform(),
            params=params,
            gb_cm=[12, 10],
            gnt_cm=[8],
        )
        self.assertEqual(len(out["rows"]), 2)
        self.assertEqual(out["rows"][0]["H_mm"][:3], [120.0, 120.0, 80.0])
        self.assertEqual(out["rows"][1]["H_mm"][:3], [100.0, 100.0, 80.0])
        self.assertFalse(out["reglementaire"])
        self.assertEqual(out["message"], "Résultat mécanique uniquement")


class KalmarMechanicalTests(unittest.TestCase):
    def test_loaded_front_and_full_vehicle(self):
        grid_front = {
            "x_min": -2.1, "x_max": 2.1, "y_min": -0.4, "y_max": 0.4,
            "step_x": 0.10, "step_y": 0.10, "refine": True,
            "refine_span_m": 0.15, "refine_step_m": 0.025,
        }
        front = compute_special_load_strains(
            layers=_loire_layers(12, 8),
            platform=_loire_platform(),
            wheels=kalmar_cases()["av_charge"],
            grid=grid_front,
            refine=True,
            refine_span_m=0.15,
            refine_step_m=0.025,
        )
        grid_full = {
            "x_min": -2.2, "x_max": 2.2, "y_min": -0.4, "y_max": 7.9,
            "step_x": 0.20, "step_y": 0.20, "refine": True,
            "refine_span_m": 0.20, "refine_step_m": 0.05,
        }
        full = compute_special_load_strains(
            layers=_loire_layers(12, 8),
            platform=_loire_platform(),
            wheels=kalmar_cases()["complet_charge"],
            grid=grid_full,
            refine=True,
            refine_span_m=0.20,
            refine_step_m=0.05,
        )
        print("KALMAR_AV", front["eps_t"], front["eps_z"], front["elapsed_s"], front["n_points"], front["stack"]["E_mpa"])
        print("KALMAR_COMPLET", full["eps_t"], full["eps_z"], full["elapsed_s"], full["n_points"])
        self.assertEqual(front["eps_t"]["udef"], 185.68)
        self.assertAlmostEqual(abs(front["eps_t"]["x_m"]), 1.35, delta=0.03)
        self.assertAlmostEqual(front["eps_t"]["y_m"], 0.0, delta=0.03)
        self.assertEqual(front["eps_z"]["udef"], 505.18)
        self.assertEqual(full["eps_t"]["udef"], 185.58)
        self.assertAlmostEqual(abs(full["eps_t"]["x_m"]), 1.35, delta=0.03)
        self.assertAlmostEqual(full["eps_t"]["y_m"], 0.0, delta=0.03)
        self.assertEqual(full["eps_z"]["udef"], 505.03)
        self.assertEqual(front["n_wheels"], 4)
        self.assertEqual(full["n_wheels"], 6)
        self.assertEqual(front["stack"]["H_mm"][:2], [120.0, 120.0])
        self.assertFalse(front["reglementaire"])
        self.assertFalse(full["reglementaire"])

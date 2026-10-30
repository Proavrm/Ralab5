"""StaMastic V0.1. Cercles, superposition, profondeurs, extrema. Pas de rectangle."""

from __future__ import annotations

import math
import unittest

import numpy as np

from app.services.alize_mecanique import (
    build_elastic_stack,
    compute_mecanical_strains,
    critical_depths_mm,
    resolve_charge,
)
from app.services.alize_special_load import compute_special_load_strains
from app.services.stamastic import (
    NOT_IMPLEMENTED,
    StaticLoadCase,
    StamasticNotImplemented,
    _local_extrema,
    evaluate,
    resolve_depths,
)

NU = 0.35
# Tolérance du cas Loire-sur-Rhône déjà calculé en disques équivalents.
# Les entrées du test sont F = 56,41 kN et r = 95,8 mm, arrondis de ce cas.
LSR_EPS_T_UDEF = 409.99
LSR_EPS_Z_UDEF = 1353.53
LSR_ABS_TOL_UDEF = 1.0


def _cournon_layers():
    return [
        {
            "ordre": 1, "materiau": "BBSG3", "famille": "bitumineux",
            "epaisseur": 5, "module": 7000, "poisson": NU, "interface_inf": "collé",
        },
        {
            "ordre": 2, "materiau": "GB4", "famille": "bitumineux",
            "epaisseur": 12, "module": 14600, "poisson": NU, "interface_inf": "collé",
        },
    ]


def _cournon_platform():
    return {
        "arase": {"E": 80, "module": 80, "module_source": "explicit"},
        "plateforme": {"classe_plateforme": "PF2qs", "module_plateforme_calcul": 80},
        "module_source": "explicit",
        "poisson": NU,
    }


def _lsr_layers():
    return [
        {
            "ordre": 1, "materiau": "GB-Perf", "famille": "Grave-bitume",
            "fonction": "Couche unique", "epaisseur": 6, "unite": "cm",
            "module": 15808, "poisson": NU, "interface_inf": "collé",
        },
        {
            "ordre": 2, "materiau": "GNT 0/20", "famille": "GNT",
            "fonction": "Réglage", "epaisseur": 6, "unite": "cm",
            "module": 200, "poisson": NU, "interface_inf": "collé",
            "meta": {"module_statut": "hypothese"},
        },
    ]


def _lsr_platform():
    return {
        "support_designation": "PF",
        "arase": {"E": 200, "module": 200, "module_source": "explicit"},
        "plateforme": {"module_plateforme_calcul": 200},
        "module_source": "explicit",
        "poisson": NU,
    }


def _circle(x, y, force_n, radius_m, support_id="S"):
    return {
        "id": support_id,
        "x": x,
        "y": y,
        "force_N": force_n,
        "radius_m": radius_m,
        "footprint_type": "circle",
    }


def _case(supports, **extra):
    return {
        "id": extra.pop("id", "cas"),
        "label": extra.pop("label", ""),
        "loading_mode": extra.pop("loading_mode", "static"),
        "supports": supports,
        "temperature_C": extra.pop("temperature_C", None),
        "load_duration_s": extra.pop("load_duration_s", None),
    }


def _lsr_depths():
    return [
        {"id": "base_gb", "kind": "layer_base", "layer_index": 0},
        {"id": "sommet_pf", "kind": "platform_top"},
    ]


def _kernel_stack(layers, platform):
    h_mm, _modulus, _nu, meta, _warnings = build_elastic_stack(layers, platform)
    return h_mm, meta


class SeedCriterionTests(unittest.TestCase):
    def test_positive_max_and_negative_min_use_eighty_percent(self):
        score = np.array([
            [0.10, 0.50, 0.10],
            [0.20, 1.00, 0.20],
            [-0.90, -0.20, 0.05],
        ], dtype=float)
        found = set(_local_extrema(score, 0.8))
        self.assertIn((1, 1), found)
        self.assertNotIn((0, 1), found)
        self.assertIn((2, 0), found)


class RectangleTests(unittest.TestCase):
    def test_unknown_footprint_stays_unimplemented(self):
        case = _case([{
            "x": 0, "y": 0, "force_N": 10000, "radius_m": 0.1, "footprint_type": "polygon",
        }])
        with self.assertRaises(StamasticNotImplemented) as caught:
            evaluate(case, _lsr_layers(), _lsr_platform(), depths=[{"id": "z", "z_mm": 10}])
        self.assertIn(NOT_IMPLEMENTED, str(caught.exception))

    def test_one_by_one_matches_equivalent_disk(self):
        length, width = 0.178, 0.162
        force = 56410.0
        radius = math.sqrt(length * width / math.pi)
        points = [(0.0, 0.0), (0.03, 0.0), (0.0, 0.04)]
        depths = [{"id": "base", "z_mm": 59.99}, {"id": "pf", "z_mm": 120.01}]
        disk = evaluate(
            _case([_circle(0.0, 0.0, force, radius)]),
            _lsr_layers(), _lsr_platform(), depths=depths, points=points, include_fields=True,
        )
        rect = evaluate(
            _case([{
                "id": "R", "x": 0.0, "y": 0.0, "force_N": force,
                "footprint_type": "rectangle",
                "length_m": length, "width_m": width, "orientation_deg": 0.0,
                "nx": 1, "ny": 1,
            }]),
            _lsr_layers(), _lsr_platform(), depths=depths, points=points, include_fields=True,
        )
        self.assertEqual(rect["performance"]["n_disques"], 1)
        self.assertAlmostEqual(rect["supports"][0]["radius_m"], radius, places=12)
        self.assertAlmostEqual(rect["discretisation"][0]["ecart_relatif_force"], 0.0)
        self.assertFalse(rect["discretisation"][0]["union_disques_egale_rectangle"])
        for key in ("epsilon_z", "sigma_z", "epsilon_x", "sigma_x"):
            self.assertTrue(np.allclose(
                np.array(rect["fields"][key]),
                np.array(disk["fields"][key]),
                rtol=1e-9,
                atol=1e-12,
            ), key)

    def test_cells_keep_force_pressure_and_barycentre(self):
        from app.services.stamastic import _rectangle_wheels
        wheels = _rectangle_wheels({
            "id": "R", "x": 1.0, "y": -2.0, "force_N": 56410.0,
            "length_m": 0.178, "width_m": 0.162, "orientation_deg": 30.0,
            "nx": 4, "ny": 3,
        }, 0)
        self.assertEqual(len(wheels), 12)
        force = sum(item["force_kn"] for item in wheels) * 1000.0
        self.assertAlmostEqual(force, 56410.0, places=9)
        pressures = {round(item["pressure_mpa"], 12) for item in wheels}
        self.assertEqual(len(pressures), 1)
        self.assertAlmostEqual(pressures.pop(), 56410.0 / (0.178 * 0.162 * 1e6), places=9)
        bary_x = sum(item["x_m"] for item in wheels) / len(wheels)
        bary_y = sum(item["y_m"] for item in wheels) / len(wheels)
        self.assertAlmostEqual(bary_x, 1.0, places=12)
        self.assertAlmostEqual(bary_y, -2.0, places=12)

    def test_square_quarter_turn_keeps_center_invariants(self):
        points = [(0.0, 0.0)]
        depths = [{"id": "base", "z_mm": 59.99}]
        common = {
            "id": "R", "x": 0.0, "y": 0.0, "force_N": 40000.0,
            "footprint_type": "rectangle", "length_m": 0.20, "width_m": 0.20,
            "nx": 2, "ny": 2,
        }
        upright = evaluate(
            _case([{**common, "orientation_deg": 0.0}]),
            _lsr_layers(), _lsr_platform(), depths=depths, points=points, include_fields=True,
        )
        turned = evaluate(
            _case([{**common, "orientation_deg": 90.0}]),
            _lsr_layers(), _lsr_platform(), depths=depths, points=points, include_fields=True,
        )
        for key in ("epsilon_z", "sigma_z", "epsilon_x"):
            self.assertAlmostEqual(
                float(np.array(upright["fields"][key])[0, 0]),
                float(np.array(turned["fields"][key])[0, 0]),
                places=8,
            )


class CircleLegacyTests(unittest.TestCase):
    def test_single_circle_matches_existing_service(self):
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
        points = [(0.0, 0.0), (0.5 * radius, 0.0)]
        special = compute_special_load_strains(
            layers=_cournon_layers(),
            platform=_cournon_platform(),
            wheels=[{
                "id": "R1", "x_m": 0.0, "y_m": 0.0,
                "force_kn": 32.5, "pressure_mpa": 0.662, "radius_m": radius,
            }],
            points=points,
        )
        h_mm, meta = _kernel_stack(_cournon_layers(), _cournon_platform())
        expected = critical_depths_mm(meta, h_mm)
        depths = resolve_depths(meta, h_mm, [
            {"id": "base", "kind": "layer_base", "layer_index": 1},
            {"id": "pf", "kind": "platform_top"},
        ])
        self.assertAlmostEqual(depths[0]["z_mm"], expected["z_eps_t_mm"])
        self.assertAlmostEqual(depths[1]["z_mm"], expected["z_eps_z_mm"])
        out = evaluate(
            _case([_circle(0.0, 0.0, 32500.0, radius)], temperature_C=15, load_duration_s=1.0),
            _cournon_layers(),
            _cournon_platform(),
            depths=[
                {"id": "base", "kind": "layer_base", "layer_index": 1},
                {"id": "pf", "kind": "platform_top"},
            ],
            points=points,
            include_fields=True,
        )
        tension = out["depths"][0]["derived"]["horizontal_tension_udef"]["max"]["value"]
        vertical = out["depths"][1]["derived"]["epsilon_z_compression_udef"]["max"]["value"]
        self.assertEqual(round(tension, 2), special["eps_t"]["udef"])
        self.assertEqual(round(vertical, 2), special["eps_z"]["udef"])
        self.assertEqual(special["eps_t"]["udef"], legacy["epsT_calc"])
        self.assertEqual(special["eps_z"]["udef"], legacy["epsZ_calc"])
        self.assertFalse(out["temperature_applied"])
        self.assertFalse(out["load_duration_applied"])
        self.assertEqual(out["temperature_C"], 15)


class SuperpositionTests(unittest.TestCase):
    def test_sum_of_fields_is_exact(self):
        layers = _lsr_layers()
        platform = _lsr_platform()
        radius = 0.1
        points = [(0.0, 0.0), (0.2, 0.0), (3.0, 0.0), (3.2, 0.1), (1.5, 0.4)]
        depths = [{"id": "z", "z_mm": 59.99}, {"id": "pf", "z_mm": 120.01}]
        alone_a = evaluate(
            _case([_circle(0.0, 0.0, 20000.0, radius, "A")]),
            layers, platform, depths=depths, points=points, include_fields=True,
        )
        alone_b = evaluate(
            _case([_circle(3.0, 0.0, 35000.0, radius, "B")]),
            layers, platform, depths=depths, points=points, include_fields=True,
        )
        both = evaluate(
            _case([
                _circle(0.0, 0.0, 20000.0, radius, "A"),
                _circle(3.0, 0.0, 35000.0, radius, "B"),
            ]),
            layers, platform, depths=depths, points=points, include_fields=True,
        )
        for key in ("sigma_x", "sigma_y", "sigma_z", "tau_xy", "epsilon_x", "epsilon_y", "epsilon_z", "epsilon_xy"):
            total = np.array(both["fields"][key])
            added = np.array(alone_a["fields"][key]) + np.array(alone_b["fields"][key])
            self.assertTrue(np.allclose(total, added, rtol=1e-9, atol=1e-12), key)


class LinearityTests(unittest.TestCase):
    def test_doubled_force_doubles_response_at_fixed_radius(self):
        layers = _lsr_layers()
        platform = _lsr_platform()
        radius = 0.0958
        points = [(0.0, 0.0), (0.05, 0.02)]
        depths = [{"id": "base", "z_mm": 59.99}]
        base = evaluate(
            _case([_circle(0.0, 0.0, 30000.0, radius)]),
            layers, platform, depths=depths, points=points, include_fields=True,
        )
        doubled = evaluate(
            _case([_circle(0.0, 0.0, 60000.0, radius)]),
            layers, platform, depths=depths, points=points, include_fields=True,
        )
        self.assertAlmostEqual(base["supports"][0]["radius_m"], radius)
        self.assertAlmostEqual(doubled["supports"][0]["radius_m"], radius)
        self.assertAlmostEqual(
            doubled["supports"][0]["pressure_mpa"],
            2.0 * base["supports"][0]["pressure_mpa"],
        )
        for key in ("sigma_x", "sigma_z", "epsilon_x", "epsilon_z", "tau_xy"):
            self.assertTrue(
                np.allclose(
                    np.array(doubled["fields"][key]),
                    2.0 * np.array(base["fields"][key]),
                    rtol=1e-8,
                    atol=1e-12,
                ),
                key,
            )


class DepthTests(unittest.TestCase):
    def test_several_depths_match_separate_calls(self):
        layers = _lsr_layers()
        platform = _lsr_platform()
        points = [(0.0, 0.0), (0.08, 0.0)]
        queries = [
            {"id": "base_gb", "kind": "layer_base", "layer_index": 0},
            {"id": "sommet_gnt", "kind": "layer_top", "layer_index": 1},
            {"id": "sommet_pf", "kind": "platform_top"},
            {"id": "libre", "z_mm": 40.0},
        ]
        h_mm, meta = _kernel_stack(layers, platform)
        resolved = resolve_depths(meta, h_mm, queries)
        self.assertAlmostEqual(resolved[0]["z_mm"], 59.99)
        self.assertAlmostEqual(resolved[1]["z_mm"], 60.01)
        self.assertAlmostEqual(resolved[2]["z_mm"], 120.01)
        combined = evaluate(
            _case([_circle(0.0, 0.0, 25000.0, 0.1)]),
            layers, platform, depths=queries, points=points, include_fields=True,
        )
        for index, query in enumerate(queries):
            alone = evaluate(
                _case([_circle(0.0, 0.0, 25000.0, 0.1)]),
                layers, platform,
                depths=[query],
                points=points,
                include_fields=True,
            )
            for key in ("epsilon_z", "sigma_z", "epsilon_x"):
                combined_row = np.array(combined["fields"][key])[index]
                alone_row = np.array(alone["fields"][key])[0]
                self.assertTrue(np.allclose(combined_row, alone_row, rtol=1e-10, atol=1e-12))


class SymmetryTests(unittest.TestCase):
    def test_four_equal_supports_share_invariants(self):
        layers = _lsr_layers()
        platform = _lsr_platform()
        radius = 0.08
        force = 20000.0
        centers = [(-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0), (1.0, 1.0)]
        supports = [_circle(x, y, force, radius, f"C{i}") for i, (x, y) in enumerate(centers, start=1)]
        grid = {
            "x_min": -1.5, "x_max": 1.5, "y_min": -1.5, "y_max": 1.5,
            "step_x": 0.5, "step_y": 0.5,
        }
        out = evaluate(
            _case(supports),
            layers, platform,
            depths=_lsr_depths(),
            grid=grid,
            refine=True,
            refine_span_m=0.20,
            refine_step_m=0.10,
            include_fields=True,
        )
        self.assertGreaterEqual(out["n_zones"], 4)
        xs = np.array(out["fields"]["x_m"])
        ys = np.array(out["fields"]["y_m"])
        tension = None
        for depth in out["depths"]:
            if depth["id"] != "base_gb":
                continue
            tension = depth
        self.assertIsNotNone(tension)
        values = []
        for x0, y0 in centers:
            distance = np.hypot(xs - x0, ys - y0)
            self.assertLessEqual(float(np.min(distance)), 1e-9)
            index = int(np.argmin(distance))
            eps_z = out["fields"]["epsilon_z"][0][index]
            sigma_z = out["fields"]["sigma_z"][0][index]
            values.append((eps_z, sigma_z))
        for other in values[1:]:
            self.assertAlmostEqual(other[0], values[0][0], places=8)
            self.assertAlmostEqual(other[1], values[0][1], places=8)


class ExtremaTests(unittest.TestCase):
    def test_max_and_min_match_the_field(self):
        layers = _lsr_layers()
        platform = _lsr_platform()
        points = [(0.0, 0.0), (0.15, 0.0), (0.4, 0.2), (-0.2, 0.1)]
        out = evaluate(
            _case([_circle(0.0, 0.0, 40000.0, 0.1)]),
            layers, platform,
            depths=[{"id": "base", "z_mm": 59.99}],
            points=points,
            include_fields=True,
        )
        depth = out["depths"][0]
        fields = out["fields"]
        pairs = {
            "sigma_z": "sigma_z",
            "epsilon_z": "epsilon_z",
            "epsilon_x": "epsilon_x",
            "tau_xy": "tau_xy",
        }
        for report_key, field_key in pairs.items():
            values = np.array(fields[field_key][0])
            self._assert_end(depth["kernel"][report_key]["max"], values, fields, np.argmax(values))
            self._assert_end(depth["kernel"][report_key]["min"], values, fields, np.argmin(values))
        derived = depth["derived"]["horizontal_tension_udef"]
        eps_x = np.array(fields["epsilon_x"][0])
        eps_y = np.array(fields["epsilon_y"][0])
        eps_xy = np.array(fields["epsilon_xy"][0])
        from app.services.alize_special_load import principal_horizontal
        _principal_max, principal_min = principal_horizontal(eps_x, eps_y, eps_xy)
        tension = -principal_min * 1e6
        self._assert_end(derived["max"], tension, fields, np.argmax(tension))
        self._assert_end(derived["min"], tension, fields, np.argmin(tension))
        compression = depth["derived"]["horizontal_compression_udef"]
        compressive = np.maximum(
            principal_horizontal(eps_x, eps_y, eps_xy)[0],
            principal_min,
        ) * 1e6
        self._assert_end(compression["max"], compressive, fields, np.argmax(compressive))
        self.assertEqual(derived["sign"], "tension_positive")
        self.assertEqual(depth["kernel"]["sigma_z"]["sign"], "compression_positive")

    def _assert_end(self, sample, values, fields, index):
        index = int(index)
        self.assertAlmostEqual(sample["value"], float(values[index]))
        self.assertAlmostEqual(sample["x_m"], fields["x_m"][index])
        self.assertAlmostEqual(sample["y_m"], fields["y_m"][index])


class LoireSurRhoneTests(unittest.TestCase):
    def test_equivalent_disks_recover_stored_peaks(self):
        layers = _lsr_layers()
        platform = _lsr_platform()
        h_mm, meta = _kernel_stack(layers, platform)
        reference = critical_depths_mm(meta, h_mm)
        resolved = resolve_depths(meta, h_mm, _lsr_depths())
        self.assertAlmostEqual(resolved[0]["z_mm"], reference["z_eps_t_mm"])
        self.assertAlmostEqual(resolved[1]["z_mm"], reference["z_eps_z_mm"])
        self.assertAlmostEqual(resolved[0]["z_mm"], 59.99)
        self.assertAlmostEqual(resolved[1]["z_mm"], 120.01)
        corner = (-2.9265, -1.1295)
        supports = [
            _circle(x, y, 56410.0, 0.0958, f"C{i}")
            for i, (x, y) in enumerate([
                (-2.9265, -1.1295),
                (2.9265, -1.1295),
                (-2.9265, 1.1295),
                (2.9265, 1.1295),
            ], start=1)
        ]
        case = StaticLoadCase(
            id="lsr-disques",
            label="quatre appuis circulaires",
            loading_mode="static",
            supports=supports,
        )
        grid = {
            "x_min": corner[0] - 0.40,
            "x_max": corner[0] + 0.40,
            "y_min": corner[1] - 0.40,
            "y_max": corner[1] + 0.40,
            "step_x": 0.05,
            "step_y": 0.05,
        }
        out = evaluate(
            case, layers, platform,
            depths=_lsr_depths(),
            grid=grid,
            refine=True,
            refine_span_m=0.25,
            refine_step_m=0.025,
        )
        base = out["depths"][0]
        pf = out["depths"][1]
        tension = base["derived"]["horizontal_tension_udef"]["max"]
        vertical = pf["derived"]["epsilon_z_compression_udef"]["max"]
        self.assertAlmostEqual(tension["value"], LSR_EPS_T_UDEF, delta=LSR_ABS_TOL_UDEF)
        self.assertAlmostEqual(vertical["value"], LSR_EPS_Z_UDEF, delta=LSR_ABS_TOL_UDEF)
        self.assertAlmostEqual(tension["x_m"], corner[0], delta=0.03)
        self.assertAlmostEqual(tension["y_m"], corner[1], delta=0.03)
        self.assertAlmostEqual(vertical["x_m"], corner[0], delta=0.03)
        self.assertAlmostEqual(vertical["y_m"], corner[1], delta=0.03)
        self.assertEqual(out["engine"], "stamastic_v0.2")
        self.assertGreater(out["performance"]["n_kernel_calls"], 0)
        print("STAMASTIC_LSR", {
            "eps_t": tension["value"],
            "eps_z": vertical["value"],
            "x": tension["x_m"],
            "y": tension["y_m"],
            **out["performance"],
        })


class PerformanceTests(unittest.TestCase):
    def test_single_circle_versus_four_supports_on_the_same_grid(self):
        layers = _lsr_layers()
        platform = _lsr_platform()
        grid = {
            "x_min": -0.2, "x_max": 0.2, "y_min": -0.2, "y_max": 0.2,
            "step_x": 0.1, "step_y": 0.1,
        }
        depths = [{"id": "base", "z_mm": 59.99}]
        one = evaluate(
            _case([_circle(0.0, 0.0, 56410.0, 0.0958)]),
            layers, platform, depths=depths, grid=grid, refine=False,
        )
        four = evaluate(
            _case([
                _circle(x, y, 56410.0, 0.0958, f"C{i}")
                for i, (x, y) in enumerate([
                    (-2.9265, -1.1295), (2.9265, -1.1295),
                    (-2.9265, 1.1295), (2.9265, 1.1295),
                ], start=1)
            ]),
            layers, platform, depths=depths, grid=grid, refine=False,
        )
        self.assertEqual(one["performance"]["n_loads"], 1)
        self.assertEqual(four["performance"]["n_loads"], 4)
        self.assertEqual(
            four["performance"]["n_kernel_calls"],
            4 * one["performance"]["n_kernel_calls"],
        )
        print("STAMASTIC_PERF", {
            "un_appui_s": one["performance"]["coarse_s"],
            "un_appui_appels": one["performance"]["n_kernel_calls"],
            "quatre_appuis_s": four["performance"]["coarse_s"],
            "quatre_appuis_appels": four["performance"]["n_kernel_calls"],
            "points": one["performance"]["n_points_coarse"],
        })


if __name__ == "__main__":
    unittest.main()

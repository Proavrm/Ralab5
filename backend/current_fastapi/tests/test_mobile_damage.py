"""Endommagement mobile. Les cas A à I ne lancent pas PyMastic."""

from __future__ import annotations

import math
import unittest

import numpy as np

from app.services.alize_mobile_damage import (
    convolve_wander,
    cumulate_profiles,
    eps_z_admissible_rgra916,
    equivalent_axle_kn,
    gaussian_kernel,
    kc_gb3_gb4,
    mirror_symmetric_profile,
    rising_damage,
    transverse_profile,
)


def _hump(x_m: np.ndarray, center: float, width: float, peak: float) -> np.ndarray:
    return peak * np.exp(-0.5 * ((x_m - center) / width) ** 2)


class RisingBranchTests(unittest.TestCase):
    def test_single_peak_from_zero(self):
        signal = np.array([0.0, 4.0, 10.0, 3.0, 0.0])
        damage = rising_damage(signal, admissible=10.0, alpha=2.0)
        self.assertAlmostEqual(damage, 1.0, places=12)

    def test_two_peaks_return_to_zero(self):
        signal = np.array([0.0, 10.0, 0.0, 6.0, 0.0])
        damage = rising_damage(signal, admissible=10.0, alpha=2.0)
        self.assertAlmostEqual(damage, 1.0 + 0.36, places=12)

    def test_two_peaks_with_positive_valley(self):
        signal = np.array([0.0, 10.0, 4.0, 8.0, 0.0])
        damage = rising_damage(signal, admissible=1.0, alpha=2.0)
        self.assertAlmostEqual(damage, 100.0 + 64.0 - 16.0, places=9)

    def test_monotonic_samples_match_continuous_integral(self):
        admissible = 5.0
        alpha = 3.0
        end = 4.0
        expected = end ** alpha / admissible ** alpha
        coarse = np.array([0.0, end])
        fine = np.linspace(0.0, end, 21)
        self.assertAlmostEqual(rising_damage(coarse, admissible, alpha), expected, places=9)
        self.assertAlmostEqual(rising_damage(fine, admissible, alpha), expected, places=9)

    def test_captured_peak_does_not_depend_on_dx(self):
        admissible = 8.0
        alpha = 4.0
        peak = 8.0
        for count in (5, 9, 41):
            x_m = np.linspace(0.0, 2.0, count)
            signal = peak * np.sin(np.pi * x_m / 2.0)
            damage = rising_damage(signal, admissible, alpha)
            self.assertAlmostEqual(damage, (peak / admissible) ** alpha, places=9)


class ConvergenceTests(unittest.TestCase):
    def test_halving_dx_approaches_the_true_peak(self):
        admissible = 50.0
        alpha = 5.0
        peak = 80.0
        target = (peak / admissible) ** alpha
        center = 5.0

        def sampled(step: float) -> float:
            x_m = np.arange(0.0, 10.0 + step * 0.5, step)
            signal = _hump(x_m, center, 0.35, peak)
            return rising_damage(signal, admissible, alpha)

        coarse = sampled(0.40)
        fine = sampled(0.20)
        self.assertLess(abs(fine - target), abs(coarse - target))
        self.assertLess(abs(fine - target) / target, 0.02)


class WanderTests(unittest.TestCase):
    def test_zero_sigma_keeps_the_profile(self):
        y_m = np.linspace(-2.0, 2.0, 9)
        damage = np.array([0.0, 0.2, 0.5, 0.8, 1.0, 0.8, 0.5, 0.2, 0.0])
        out = convolve_wander(y_m, damage, 0.0)
        self.assertEqual(out["weight_sum"], 1.0)
        self.assertTrue(np.allclose(out["damage"], damage))

    def test_kernel_weights_sum_to_one(self):
        _weights, total = gaussian_kernel(0.05, 0.75)
        self.assertAlmostEqual(total, 1.0, places=5)

    def test_constant_profile_is_conserved_inside_the_domain(self):
        y_m = np.arange(-8.0, 8.0 + 1e-9, 0.05)
        damage = np.full(y_m.shape, 2.5)
        out = convolve_wander(y_m, damage, 0.75)
        self.assertAlmostEqual(out["weight_sum"], 1.0, places=4)
        center = int(np.argmin(np.abs(y_m)))
        self.assertAlmostEqual(float(out["damage"][center]), 2.5, places=3)


class CumulationTests(unittest.TestCase):
    def test_states_add_pointwise_not_by_their_maxima(self):
        y_m = np.array([0.0, 1.0, 2.0])
        loaded = np.array([0.2, 0.9, 0.1])
        empty = np.array([0.7, 0.1, 0.4])
        _ordinates, total = cumulate_profiles([(y_m, loaded), (y_m, empty)])
        self.assertTrue(np.allclose(total, loaded + empty))
        self.assertNotAlmostEqual(float(np.max(total)), float(np.max(loaded) + np.max(empty)))


class EquivalentLoadTests(unittest.TestCase):
    def test_rgra_example_is_about_455_kn(self):
        axles = [
            {"n": 1, "load_kn": 628.0, "cm": 0.9},
            {"n": 1, "load_kn": 382.0, "cm": 1.0},
            {"n": 1, "load_kn": 366.0, "cm": 0.9},
            {"n": 1, "load_kn": 384.0, "cm": 1.0},
        ]
        value = equivalent_axle_kn(axles, alpha=5.0)
        self.assertAlmostEqual(value, 455.04, delta=0.05)
        self.assertEqual(kc_gb3_gb4(value), 1.70)

    def test_kc_plateau_and_linear_interpolation(self):
        self.assertEqual(kc_gb3_gb4(130.0), 1.30)
        self.assertEqual(kc_gb3_gb4(200.0), 1.70)
        self.assertAlmostEqual(kc_gb3_gb4(165.0), 1.50, places=12)


class PlatformAdmissibleTests(unittest.TestCase):
    def test_rgra916_keeps_a_equal_to_16000(self):
        value = eps_z_admissible_rgra916(219_000)
        self.assertAlmostEqual(value, 1043.6, delta=0.5)
        large = eps_z_admissible_rgra916(1_000_000)
        switched = 12000.0 * (1_000_000 ** -0.222)
        self.assertGreater(abs(large - switched), 1.0)


class ProfileShapeTests(unittest.TestCase):
    def test_each_line_is_integrated_separately(self):
        signal = np.array([
            [0.0, 10.0, 0.0],
            [0.0, 5.0, 0.0],
        ])
        profile = transverse_profile(signal, admissible=10.0, alpha=2.0)
        self.assertAlmostEqual(float(profile[0]), 1.0, places=12)
        self.assertAlmostEqual(float(profile[1]), 0.25, places=12)

    def test_mirror_keeps_the_center_once(self):
        y_m, damage = mirror_symmetric_profile(
            np.array([0.0, 1.0, 2.0]),
            np.array([3.0, 2.0, 1.0]),
        )
        self.assertTrue(np.allclose(y_m, [-2.0, -1.0, 0.0, 1.0, 2.0]))
        self.assertTrue(np.allclose(damage, [1.0, 2.0, 3.0, 2.0, 1.0]))


class RgraBenchmarkTests(unittest.TestCase):
    def test_published_structure(self):
        from app.services.alize_mobile_damage import alpha_from_slope as slope_alpha
        from app.services.alize_mobile_damage import grid_signals

        layers = [
            {
                "ordre": 1, "materiau": "EB-BBME3", "famille": "bitumineux",
                "epaisseur": 6, "unite": "cm", "module": 8441, "poisson": 0.35,
                "interface_inf": "collé",
            },
            {
                "ordre": 2, "materiau": "EB-GB3", "famille": "bitumineux",
                "epaisseur": 15, "unite": "cm", "module": 6907, "poisson": 0.35,
                "interface_inf": "collé",
            },
            {
                "ordre": 3, "materiau": "EB-GB3", "famille": "bitumineux",
                "epaisseur": 15, "unite": "cm", "module": 6907, "poisson": 0.35,
                "interface_inf": "collé",
            },
        ]
        platform = {
            "support_designation": "PF2qs",
            "arase": {"E": 80, "module": 80, "module_source": "explicit"},
            "plateforme": {"module_plateforme_calcul": 80},
            "module_source": "explicit",
            "poisson": 0.35,
        }
        half_track = 3.03 / 2.0
        half_dual = 0.60 / 2.0
        front_y = (
            -(half_track + half_dual),
            -(half_track - half_dual),
            half_track - half_dual,
            half_track + half_dual,
        )
        rear_y = (-2.70 / 2.0, 2.70 / 2.0)

        def wheels(front_kn: float, rear_kn: float, tag: str) -> list[dict]:
            rows = []
            for index, y_m in enumerate(front_y, start=1):
                rows.append({
                    "id": f"{tag}-AV{index}", "x_m": 0.0, "y_m": y_m,
                    "force_kn": front_kn, "pressure_mpa": 1.0,
                })
            for index, y_m in enumerate(rear_y, start=1):
                rows.append({
                    "id": f"{tag}-AR{index}", "x_m": 7.0, "y_m": y_m,
                    "force_kn": rear_kn, "pressure_mpa": 1.0,
                })
            return rows

        x_m = np.arange(-3.0, 10.0 + 1e-9, 0.10)
        y_m = np.arange(0.0, 4.0 + 1e-9, 0.10)
        states = {
            "charge": wheels(157.0, 191.0, "C"),
            "vide": wheels(91.5, 192.0, "V"),
        }
        alpha_t = slope_alpha(-0.20)
        alpha_z = slope_alpha(-0.222)
        admissible_t = 202.7
        admissible_z = eps_z_admissible_rgra916(219_000)
        for step in (0.10, 0.05):
            line_x = np.arange(-3.0, 10.0 + 1e-9, step)
            line = grid_signals(
                layers=layers, platform=platform, wheels=states["charge"],
                x_m=line_x, y_m=np.array([1.815]),
            )
            print("DX", step,
                  "D_GB3", round(rising_damage(line["epsilon_t_udef"][0], admissible_t, alpha_t), 5),
                  "D_PF", round(rising_damage(line["epsilon_z_udef"][0], admissible_z, alpha_z), 5),
                  "s", line["elapsed_s"], flush=True)
        profiles = []
        elapsed = 0.0
        calls = 0
        for name, wheel_set in states.items():
            field = grid_signals(
                layers=layers, platform=platform, wheels=wheel_set, x_m=x_m, y_m=y_m,
            )
            elapsed += float(field["elapsed_s"])
            calls += int(field["n_kernel_calls"])
            self.assertAlmostEqual(field["z_eps_t_mm"], 359.99, places=2)
            self.assertAlmostEqual(field["z_eps_z_mm"], 360.01, places=2)
            self.assertEqual(field["stack"]["E_mpa"][0], 8441.0)
            self.assertEqual(field["stack"]["E_mpa"][1], 6907.0)
            self.assertEqual(field["stack"]["E_mpa"][2], 6907.0)
            self.assertEqual(field["stack"]["E_mpa"][3], 80.0)
            d_t = transverse_profile(field["epsilon_t_udef"], admissible_t, alpha_t)
            d_z = transverse_profile(field["epsilon_z_udef"], admissible_z, alpha_z)
            end_t = float(max(field["epsilon_t_udef"][:, 0].max(), field["epsilon_t_udef"][:, -1].max()))
            end_z = float(max(field["epsilon_z_udef"][:, 0].max(), field["epsilon_z_udef"][:, -1].max()))
            peak_t = float(field["epsilon_t_udef"].max())
            peak_z = float(field["epsilon_z_udef"].max())
            profiles.append({
                "etat": name,
                "d0_t": d_t,
                "d0_z": d_z,
                "end_ratio_t": end_t / peak_t if peak_t else 0.0,
                "end_ratio_z": end_z / peak_z if peak_z else 0.0,
                "peak_t": peak_t,
                "peak_z": peak_z,
            })
            print("ETAT", name, "pic_t", round(peak_t, 2), "pic_z", round(peak_z, 2),
                  "bouts_t", round(profiles[-1]["end_ratio_t"], 4),
                  "bouts_z", round(profiles[-1]["end_ratio_z"], 4),
                  "s", field["elapsed_s"], "appels", field["n_kernel_calls"], flush=True)

        full = []
        for item in profiles:
            y_full, d_t = mirror_symmetric_profile(y_m, item["d0_t"])
            _y_full, d_z = mirror_symmetric_profile(y_m, item["d0_z"])
            wander_t = convolve_wander(y_full, d_t, 0.75)
            wander_z = convolve_wander(y_full, d_z, 0.75)
            self.assertAlmostEqual(wander_t["weight_sum"], 1.0, places=3)
            full.append((wander_t, wander_z, d_t, d_z, y_full))

        y_sum, d_t = cumulate_profiles([(item[4], item[0]["damage"]) for item in full])
        _y_sum, d_z = cumulate_profiles([(item[4], item[1]["damage"]) for item in full])
        _y0, d0_t = cumulate_profiles([(item[4], item[2]) for item in full])
        _y0, d0_z = cumulate_profiles([(item[4], item[3]) for item in full])
        i_t = int(np.argmax(d_t))
        i_z = int(np.argmax(d_z))
        print("BENCHMARK", {
            "D_GB3": float(d_t[i_t]),
            "Y_GB3": float(y_sum[i_t]),
            "D_GB3_sans_balayage": float(np.max(d0_t)),
            "D_PF": float(d_z[i_z]),
            "Y_PF": float(y_sum[i_z]),
            "D_PF_sans_balayage": float(np.max(d0_z)),
            "eps_z_adm": admissible_z,
            "temps_s": round(elapsed, 3),
            "appels": calls,
            "poids_gauss": full[0][0]["weight_sum"],
        }, flush=True)
        self.assertGreater(float(d_t[i_t]), 0.0)
        self.assertGreater(float(d_z[i_z]), 0.0)
        self.assertTrue(math.isfinite(float(d_t[i_t])))


if __name__ == "__main__":
    unittest.main()

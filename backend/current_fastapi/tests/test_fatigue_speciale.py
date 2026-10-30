"""Fatigue, Miner spatial, coefficient de trace. Valeurs kc/risque/Sh = TEST SOFTWARE."""

from __future__ import annotations

import math
import unittest

import numpy as np

from app.services.alize_athenza import inverse_ne_admissible
from app.services.alize_reglementaire import compute_eps_t_adm
from app.services.alize_special_fatigue import (
    EPS_Z_CRITERION,
    build_fatigue_law,
    cumulative_damage_grid,
    damage_from_fields,
    fmax_from_unit_damage,
    resolve_cycle,
    run_special_damage_payload,
)
from app.services.alize_special_load_presets import special_load_presets

# Paramètres de démonstration logicielle. Pas une hypothèse de projet.
TEST_FATIGUE = {
    "eps6": 125.0,
    "b": -0.0903996,
    "sn": 0.1483,
    "e10": 18000.0,
    "e_theta": 15808.0,
    "kc": 1.0,
    "kc_source": "autre",
    "kc_source_detail": "TEST SOFTWARE",
    "risque": 25.0,
    "sh_mode": "SH_SAISI",
    "sh": 0.01,
    "sh_source": "TEST SOFTWARE",
    "statuts": {
        "eps6": "donnee_dossier",
        "b": "donnee_dossier",
        "sn": "donnee_dossier",
        "e10": "donnee_dossier",
        "e_theta": "donnee_dossier",
        "kc": "TEST SOFTWARE",
        "risque": "TEST SOFTWARE",
        "sh": "TEST SOFTWARE",
    },
}

LAYERS = [{
    "materiau": "GB-Perf",
    "famille": "bitumineux",
    "fonction": "Assise",
    "epaisseur": 12,
    "module": 15808,
    "poisson": 0.35,
    "interface_inf": "collé",
}]
PLATFORM = {
    "support_designation": "PF traitée grave ciment — E calcul",
    "arase": {"E": 200, "module": 200, "module_source": "explicit"},
    "plateforme": {"type_support": "grave_ciment", "module_plateforme_calcul": 200},
    "poisson": 0.35,
}


def _law():
    return build_fatigue_law(TEST_FATIGUE, layers=LAYERS, platform=PLATFORM)


class InverseFatigueTests(unittest.TestCase):
    def test_inverse_recovers_ne(self):
        layer = {
            **LAYERS[0],
            "eps6": 125.0,
            "b": -0.0903996,
            "kc": 1.0,
            "sn": 0.1483,
            "e10": 18000.0,
            "e_theta": 15808.0,
        }
        target = 2_000_000.0
        adm = compute_eps_t_adm(
            ne=target,
            materiau="GB-Perf",
            layer=layer,
            risque_pct=25,
            platform_module=200,
            apply_ks=True,
        )
        details = adm["details"]
        back = inverse_ne_admissible(
            eps_calc=adm["valeur_admissible"],
            eps6=details["eps6"],
            b=details["b"],
            kc=details["kc"],
            kr=details["kr"],
            ks=details["ks"],
            ktheta=details["ktheta"],
        )
        self.assertAlmostEqual(back["value"] / target, 1.0, places=6)
        self.assertAlmostEqual(details["ks"], 1.0, places=6)

    def test_ks_status_is_visible(self):
        law = _law()
        self.assertAlmostEqual(law["ks"], 1.0, places=6)
        self.assertIn("verified_against_NF_P98_086_2019_C2", str(law["ks_status"]))
        self.assertEqual(law["u_source"].split("—")[0].strip(), "risk_u")


class MinerTraceTests(unittest.TestCase):
    def test_half_traffic_is_half_damage(self):
        law = _law()
        eps = 100.0
        capacity = inverse_ne_admissible(
            eps_calc=eps, eps6=law["eps6"], b=law["b"], kc=law["kc"],
            kr=law["kr"], ks=law["ks"], ktheta=law["ktheta"],
        )["value"]
        damage = cumulative_damage_grid(
            {"av_charge": np.array([eps])},
            {"av_charge": 1.0},
            annual_rotations=0.5 * capacity,
            years=1.0,
            trace_f=1.0,
            law=law,
        )
        self.assertAlmostEqual(float(damage[0]), 0.5, places=6)

    def test_two_states_same_point_add(self):
        law = _law()
        eps = 80.0
        capacity = inverse_ne_admissible(
            eps_calc=eps, eps6=law["eps6"], b=law["b"], kc=law["kc"],
            kr=law["kr"], ks=law["ks"], ktheta=law["ktheta"],
        )["value"]
        damage = cumulative_damage_grid(
            {
                "av_charge": np.array([eps]),
                "ar_charge": np.array([eps]),
            },
            {"av_charge": 0.3, "ar_charge": 0.4},
            annual_rotations=capacity,
            years=1.0,
            trace_f=1.0,
            law=law,
        )
        self.assertAlmostEqual(float(damage[0]), 0.7, places=6)

    def test_trace_factor_scales_damage(self):
        law = _law()
        strains = {"av_charge": np.array([90.0, 40.0])}
        passages = {"av_charge": 1.0}
        full = cumulative_damage_grid(
            strains, passages, annual_rotations=1_000_000, years=1, trace_f=1, law=law,
        )
        half = cumulative_damage_grid(
            strains, passages, annual_rotations=1_000_000, years=1, trace_f=0.5, law=law,
        )
        self.assertTrue(np.allclose(half, 0.5 * full))

    def test_fmax_when_unit_damage_is_two(self):
        self.assertAlmostEqual(fmax_from_unit_damage(2.0), 0.5, places=9)
        self.assertAlmostEqual(fmax_from_unit_damage(0.25), 1.0, places=9)

    def test_spatial_damage_is_not_the_sum_of_peaks(self):
        law = _law()
        left = 200.0
        right = 150.0
        capacity_left = inverse_ne_admissible(
            eps_calc=left, eps6=law["eps6"], b=law["b"], kc=law["kc"],
            kr=law["kr"], ks=law["ks"], ktheta=law["ktheta"],
        )["value"]
        strains = {
            "av_charge": np.array([left, 0.0]),
            "ar_charge": np.array([0.0, right]),
        }
        annual = 2.0 * capacity_left
        damage = cumulative_damage_grid(
            strains,
            {"av_charge": 1.0, "ar_charge": 1.0},
            annual_rotations=annual,
            years=1.0,
            trace_f=1.0,
            law=law,
        )
        false_sum = float(damage[0] + damage[1])
        self.assertAlmostEqual(float(damage[0]), 2.0, places=5)
        self.assertGreater(float(damage[1]), 0.0)
        self.assertLess(float(np.max(damage)), false_sum)
        self.assertEqual(int(np.argmax(damage)), 0)
        self.assertAlmostEqual(fmax_from_unit_damage(float(np.max(damage))), 0.5, places=5)
        print(
            "SPATIAL_TEST",
            [round(float(value), 6) for value in damage],
            "false_sum", round(false_sum, 6),
            "fmax", round(fmax_from_unit_damage(float(np.max(damage))), 6),
        )

    def test_twenty_years_is_twice_ten_without_growth(self):
        law = _law()
        fields = {
            "av_charge": {
                "x_m": [0.0, 1.0],
                "y_m": [0.0, 0.0],
                "n_x": 2,
                "n_y": 1,
                "eps_t_udef": [120.0, 30.0],
                "eps_z_udef": [400.0, 100.0],
            },
        }
        out = damage_from_fields(
            fields,
            {"av_charge": 1.0},
            law,
            {"annual_rotations": 192000.0, "duration_years": [10.0, 20.0], "f": None, "note": ""},
        )
        d10 = out["durees"][0]["dmax_f1"]
        d20 = out["durees"][1]["dmax_f1"]
        self.assertAlmostEqual(d20, 2.0 * d10, places=6)
        self.assertEqual(out["durees"][0]["x_m"], out["durees"][1]["x_m"])
        self.assertEqual(out["critere_eps_z_admissible"], EPS_Z_CRITERION)
        self.assertNotIn("conforme", out["durees"][0]["lecture_f1"].lower())


class CycleGuardTests(unittest.TestCase):
    def test_undefined_cycle_blocks(self):
        with self.assertRaises(ValueError):
            resolve_cycle({"definition": "undefined", "passages": {}})

    def test_double_count_blocks(self):
        with self.assertRaises(ValueError):
            resolve_cycle({
                "definition": "explicite",
                "passages": {"complet_charge": 1, "av_charge": 1},
            })

    def test_missing_kc_blocks(self):
        incomplete = dict(TEST_FATIGUE)
        incomplete["kc"] = ""
        with self.assertRaises(ValueError):
            build_fatigue_law(incomplete, layers=LAYERS, platform=PLATFORM)

    def test_preset_has_no_test_fatigue_values(self):
        blob = str(special_load_presets())
        self.assertNotIn("TEST SOFTWARE", blob)
        self.assertNotIn("kc", blob)


class SoftwareDemoTests(unittest.TestCase):
    def test_one_point_kalmar_wheel_marked_test_software(self):
        from app.services.alize_special_load_presets import kalmar_cases
        wheel = kalmar_cases()["av_charge"][1]
        params = {
            "fatigue_special": TEST_FATIGUE,
            "cycle_special": {"definition": "explicite", "passages": {"av_charge": 1}},
            "traffic_special": {
                "annual_rotations": 192000,
                "duration_years": [10, 20],
                "f": 0.25,
                "rotation_note": "definition de rotation a confirmer",
            },
            "special_states": {"av_charge": {"wheels": [wheel]}},
            "special_grid": {
                "x_min": wheel["x_m"],
                "x_max": wheel["x_m"],
                "y_min": wheel["y_m"],
                "y_max": wheel["y_m"],
                "step_x": 0.1,
                "step_y": 0.1,
            },
        }
        layers = [
            {**LAYERS[0], "ordre": 1},
            {**LAYERS[0], "ordre": 2},
            {
                "ordre": 3,
                "materiau": "GNT 0/20",
                "fonction": "Réglage",
                "famille": "GNT",
                "epaisseur": 8,
                "module": 100,
                "poisson": 0.35,
                "interface_inf": "collé",
                "meta": {"module_statut": "hypothese"},
            },
        ]
        out = run_special_damage_payload(layers=layers, platform=PLATFORM, params=params)
        self.assertFalse(out["reglementaire"])
        self.assertEqual(out["critere_eps_z_admissible"], EPS_Z_CRITERION)
        self.assertEqual(out["loi"]["kc_source_detail"], "TEST SOFTWARE")
        self.assertAlmostEqual(out["loi"]["ks"], 1.0, places=6)
        d10 = out["durees"][0]
        d20 = out["durees"][1]
        self.assertAlmostEqual(d20["dmax_f1"], 2.0 * d10["dmax_f1"], places=6)
        self.assertLessEqual(d10["fmax"], 1.0)
        self.assertNotIn("conforme", d10["lecture_f1"].lower())
        print(
            "DEMO_TEST_SOFTWARE",
            "eps_t", out["etats"]["av_charge"]["eps_t_udef"],
            "x", out["etats"]["av_charge"]["x_eps_t_m"],
            "y", out["etats"]["av_charge"]["y_eps_t_m"],
            "eps_z", out["etats"]["av_charge"]["eps_z_udef"],
            "D10_f1", d10["dmax_f1"],
            "fmax10", d10["fmax"],
            "D20_f1", d20["dmax_f1"],
            "fmax20", d20["fmax"],
            "D10_f025", d10["f_utilisateur"]["dmax"],
            "ks", out["loi"]["ks"],
            "kr", out["loi"]["kr"],
            "u", out["loi"]["u"],
            "lecture", d10["lecture_f1"],
        )
        self.assertTrue(math.isfinite(d10["dmax_f1"]))

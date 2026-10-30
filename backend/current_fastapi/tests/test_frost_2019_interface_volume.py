"""Option mixed_material du chemin 2019. Le défaut reste legacy. Aucune fiche n'est écrite."""

from __future__ import annotations

import unittest

from app.services.frost_normative_2019 import propagate_frost_2019
from app.services.frost_thermal_solver import propagate_frost


THICK = [
    {"materiau": "BBSG", "epaisseur_m": 0.06},
    {"materiau": "GB", "epaisseur_m": 0.12},
    {"materiau": "GNT", "epaisseur_m": 0.35},
]


class OptionVolumeInterface(unittest.TestCase):
    def test_le_defaut_est_legacy_et_le_solveur_historique_ignore_loption(self):
        legacy = propagate_frost_2019(
            THICK, zpf_m=0.53, qpf=None, t_end_days=0.5, dt_days=0.05, dz_fine_m=0.05,
            sample_times=(0.5,), sample_depths={},
        )
        named = propagate_frost_2019(
            THICK, zpf_m=0.53, qpf=None, t_end_days=0.5, dt_days=0.05, dz_fine_m=0.05,
            sample_times=(0.5,), sample_depths={}, interface_volume_model="legacy",
        )
        self.assertEqual(legacy["interface_volume_model"], "legacy")
        self.assertEqual(legacy["is_c_j"], named["is_c_j"])
        self.assertEqual(legacy["samples"][0]["q_zpf"], named["samples"][0]["q_zpf"])
        self.assertEqual(legacy["zgel_m"], named["zgel_m"])
        with self.assertRaises(TypeError):
            propagate_frost(
                [{"materiau": "SOL_A", "epaisseur_m": 8.0}],
                zpf_m=0.5, qpf=None, t_end_days=0.1, dt_days=0.05, dz_fine_m=0.05,
                interface_volume_model="mixed_material",
            )
        with self.assertRaises(ValueError):
            propagate_frost_2019(
                THICK, zpf_m=0.53, qpf=None, t_end_days=0.1,
                interface_volume_model="moyenne",
            )

    def test_colonne_homogene_sans_saut_de_materiau(self):
        common = dict(
            zpf_m=0.5, qpf=None, t_end_days=1.0, dt_days=0.02, dz_fine_m=0.02,
            sample_times=(1.0,), sample_depths={},
        )
        legacy = propagate_frost_2019([{"materiau": "SOL_A", "epaisseur_m": 6.0}], **common)
        mixed = propagate_frost_2019(
            [{"materiau": "SOL_A", "epaisseur_m": 6.0}],
            interface_volume_model="mixed_material",
            **common,
        )
        self.assertEqual(mixed["interface_volume_model"], "mixed_material")
        self.assertLess(abs(mixed["is_c_j"] - legacy["is_c_j"]), 1e-9)
        self.assertLess(
            abs(mixed["samples"][0]["q_zpf"] - legacy["samples"][0]["q_zpf"]),
            1e-8,
        )
        self.assertLess(abs(mixed["bilan_energie"]), 1e-9)

    def test_le_volume_mixte_conserve_lenergie_sur_la_colonne_epaisse(self):
        mixed = propagate_frost_2019(
            THICK, zpf_m=0.53, qpf=None, t_end_days=1.0, dt_days=0.02, dz_fine_m=0.01,
            sample_times=(1.0,), interface_volume_model="mixed_material",
        )
        self.assertLess(abs(mixed["bilan_energie"]), 1e-9)
        self.assertIn("zgel_enthalpie_m", mixed["samples"][0])
        self.assertEqual(mixed["quantity_used"], "interface")

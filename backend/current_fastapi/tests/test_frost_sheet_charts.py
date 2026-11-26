"""Les courbes PDF restent ouvertes et l'abscisse H.3 est QPF(t)."""

from __future__ import annotations

import unittest

import fitz
import numpy as np

from app.services.frost_initial import normative_initial_temperature
from app.services.frost_sheet_charts import reference_sqrt, stroke_open, thermal_interfaces, transmission_points, _layer_rows
from app.services.frost_surface import lcpc_setra_surface
from app.services.frost_thermal_solver import front_depth


class OpenPolylineTests(unittest.TestCase):
    def test_le_pdf_ne_referme_pas_la_courbe(self):
        document = fitz.open()
        page = document.new_page()
        stroke_open(page, [(20, 20), (120, 40), (40, 140), (160, 100)], (0, 0.2, 0.4))
        segments = []
        for drawing in page.get_drawings():
            for item in drawing["items"]:
                if item[0] == "l":
                    segments.append((tuple(item[1]), tuple(item[2])))
        self.assertGreaterEqual(len(segments), 3)
        closing = ((160, 100), (20, 20))
        reverse = ((20, 20), (160, 100))
        self.assertNotIn(closing, segments)
        self.assertNotIn(reverse, segments)
        document.close()

    def test_abscisse_h3_est_qpf_et_pas_le_temps(self):
        series = [
            {"t_j": 1.0, "q_platform": 0.2, "is": 1.0},
            {"t_j": 16.0, "q_platform": 6.171, "is": 74.711},
        ]
        points = transmission_points(series)
        self.assertEqual(points[0][0], 0.2)
        self.assertAlmostEqual(points[1][0], 6.171)
        self.assertAlmostEqual(points[1][1], 74.711 ** 0.5, places=3)
        self.assertNotEqual(points[1][0], 16.0)

    def test_la_coupe_lit_les_epaisseurs_affichees(self):
        rows = _layer_rows([
            {"name": "BBSG3 0/10", "thickness": "6,0 cm", "role": "Roulement"},
            {"name": "Couche de forme granulaire", "thickness": "60,0 cm", "role": "hn, entrée de Qng"},
        ])
        self.assertEqual(rows[0][1], 0.06)
        self.assertEqual(rows[0][2], "chaussee")
        self.assertEqual(rows[1][2], "forme")

    def test_le_front_marque_la_plateforme_et_pas_la_forme(self):
        marks = thermal_interfaces([
            {"materiau": "BBSG3", "epaisseur_m": 0.06},
            {"materiau": "GB4", "epaisseur_m": 0.08},
            {"materiau": "Couche de forme", "epaisseur_m": 0.60},
            {"materiau": "Sol A", "halfspace": True},
        ])
        self.assertEqual(marks, [(0.06, "Interface 6 cm"), (0.14, "Plateforme")])

    def test_l_etat_initial_n_a_pas_de_front(self):
        """Le §6.2.2 part de 1 °C. Le front n'existe qu'après le passage de la surface sous 0 °C."""
        depths = np.linspace(0.0, 12.0, 241)
        temperature = np.array([normative_initial_temperature(float(depth), 0.14) for depth in depths])
        self.assertGreater(float(temperature.min()), 0.0)
        self.assertIsNone(front_depth(depths, temperature))
        self.assertEqual(lcpc_setra_surface(0.0), 1.0)
        self.assertAlmostEqual(lcpc_setra_surface(0.06), 0.0, places=9)
        self.assertLess(lcpc_setra_surface(0.255), 0.0)

    def test_seuil_ir_randan(self):
        self.assertAlmostEqual(reference_sqrt(115), (0.7 * (115 - 10)) ** 0.5, places=3)
        self.assertAlmostEqual(reference_sqrt(115), 8.573, places=3)

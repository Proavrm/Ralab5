"""Équation H.9 et conservation de l'expression historique."""

from __future__ import annotations

import unittest

from app.services.alize_gel import (
    COEFF_AB_G10,
    G10_METHOD_VERSION,
    H9_METHOD_VERSION,
    coeff_ab_for,
    compute_ia_simplifiee,
    compute_qng,
    reproduce_ia_from_gel_snapshot,
)

QPF_RANDAN = 12.0 * 0.60 ** 2 / 0.70
PL_VAR = [
    {"materiau": "BBSG3", "epaisseur_m": 0.06},
    {"materiau": "GB4", "epaisseur_m": 0.08},
]


class EquationH9Tests(unittest.TestCase):
    def test_monocouche(self):
        out = compute_ia_simplifiee(
            qpf=QPF_RANDAN,
            thermal_layers=[{"materiau": "GB", "epaisseur_m": 0.14, "a": 0.8, "b": 6.0}],
        )
        bracket = (1.0 + 0.8 * 0.14) * QPF_RANDAN + 6.0 * 0.14
        self.assertAlmostEqual(out["IS"]["value"], bracket ** 2, places=9)
        self.assertEqual(out["methode_version"], H9_METHOD_VERSION)

    def test_multicouche_et_ponderation(self):
        layers = [
            {"materiau": "BB", "epaisseur_m": 0.10, "a": 0.8, "b": 6.0},
            {"materiau": "GNT", "epaisseur_m": 0.10, "a": 0.8, "b": 10.0},
        ]
        out = compute_ia_simplifiee(qpf=4.0, thermal_layers=layers)
        self.assertAlmostEqual(out["h_m"]["value"], 0.20, places=9)
        self.assertAlmostEqual(out["a"]["value"], 0.8, places=9)
        self.assertAlmostEqual(out["b"]["value"], 8.0, places=9)
        bracket = (1.0 + 0.8 * 0.20) * 4.0 + 8.0 * 0.20
        self.assertAlmostEqual(out["IS"]["value"], bracket ** 2, places=9)

    def test_qpf_nest_pas_substitue_par_it(self):
        out = compute_ia_simplifiee(qpf=QPF_RANDAN, thermal_layers=PL_VAR)
        it = QPF_RANDAN ** 2
        ancienne = (1.0 + 0.8 * 0.14) * it + 6.0 * 0.14
        self.assertAlmostEqual(out["It"]["value"], it, places=9)
        self.assertNotAlmostEqual(out["IS"]["value"], ancienne, delta=1.0)
        self.assertGreater(out["IS"]["value"], out["It"]["value"])

    def test_epaisseur_en_metres_et_mise_au_carre(self):
        out = compute_ia_simplifiee(qpf=QPF_RANDAN, thermal_layers=PL_VAR)
        en_centimetres = compute_ia_simplifiee(
            qpf=QPF_RANDAN,
            thermal_layers=[
                {"materiau": "BBSG3", "epaisseur_m": 6.0},
                {"materiau": "GB4", "epaisseur_m": 8.0},
            ],
        )
        bracket = (1.0 + 0.8 * 0.14) * QPF_RANDAN + 6.0 * 0.14
        self.assertAlmostEqual(out["h_m"]["value"], 0.14, places=9)
        self.assertAlmostEqual(out["IS"]["value"], bracket ** 2, places=9)
        self.assertNotAlmostEqual(out["IS"]["value"], bracket, delta=1.0)
        self.assertGreater(en_centimetres["IS"]["value"], out["IS"]["value"] * 10.0)

    def test_conversion_is_ia(self):
        out = compute_ia_simplifiee(qpf=QPF_RANDAN, thermal_layers=PL_VAR)
        self.assertAlmostEqual(out["IA"]["value"], out["IS"]["value"] / 0.7 + 10.0, places=9)

    def test_cas_randan_pl_var(self):
        out = compute_ia_simplifiee(qpf=QPF_RANDAN, thermal_layers=PL_VAR)
        self.assertAlmostEqual(QPF_RANDAN, 6.17142857, places=8)
        self.assertAlmostEqual(out["IS"]["value"], 59.33, delta=0.01)
        self.assertAlmostEqual(out["IA"]["value"], 94.76, delta=0.01)
        self.assertNotAlmostEqual(out["IA"]["value"], 71.703, delta=1.0)

    def test_couche_de_forme_absente_de_h(self):
        qng = compute_qng(an=12.0, hn_m=0.60)
        out = compute_ia_simplifiee(qpf=float(qng["value"]), thermal_layers=PL_VAR)
        self.assertAlmostEqual(out["h_m"]["value"], 0.14, places=9)
        self.assertAlmostEqual(out["IA"]["value"], 94.76, delta=0.01)

    def test_tableau_h2_et_ancien_gcv(self):
        a_h2, b_h2, _origin = coeff_ab_for("GCV")
        a_g10, b_g10, _old = coeff_ab_for("GCV", table=COEFF_AB_G10, source_label="G.10")
        self.assertEqual((a_h2, b_h2), (0.8, 10.0))
        self.assertEqual((a_g10, b_g10), (1.2, 13.0))
        fin = coeff_ab_for("SOL_FIN_TRAITE")
        sable = coeff_ab_for("SOL_SABLEUX_GRAVELEUX_TRAITE")
        self.assertEqual(fin[:2], (1.2, 14.0))
        self.assertEqual(sable[:2], (0.8, 10.0))

    def test_methode_historique_reste_rejouable(self):
        historique = compute_ia_simplifiee(qpf=QPF_RANDAN, thermal_layers=PL_VAR, methode=G10_METHOD_VERSION)
        self.assertEqual(historique["methode_version"], G10_METHOD_VERSION)
        self.assertAlmostEqual(historique["IA"]["value"], 71.703, delta=0.001)
        ancien_snapshot = {
            "an": 12,
            "hn_m": 0.52,
            "qg": 0,
            "qm": 0,
            "thermal_layers": [
                {"materiau": "BBME3", "thickness_m": 0.05, "a": 0.8, "b": 6.0},
                {"materiau": "GNT", "thickness_m": 0.15, "a": 0.8, "b": 10.0},
            ],
        }
        replay = reproduce_ia_from_gel_snapshot(ancien_snapshot)
        self.assertEqual(replay["methode_version"], G10_METHOD_VERSION)
        self.assertAlmostEqual(replay["IA"], 57.96, delta=0.01)

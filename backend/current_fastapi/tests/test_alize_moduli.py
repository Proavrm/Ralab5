"""E mécanique / E15 / Eθ / E10 : pas de confusion, dérivations explicites.

Ne recale pas Cournon. Ne modifie pas PyMastic ni la formule kθ.
"""

from __future__ import annotations

import unittest

from app.services.alize_coherence import (
    calculation_input_signature,
    fatigue_input_signature,
    reconcile_result_status,
)
from app.services.alize_input_policy import (
    apply_e10_from_ratio_rule,
    apply_e_theta_from_e15_rule,
    apply_material_to_layer,
    apply_property_reference,
    build_input_snapshot,
    is_qualified_normative,
    reference_display_label,
)
from app.services.alize_mecanique import run_complet_payload

FTP_F117 = {
    "id": "ftp::4",
    "code": "GB4 F117.30",
    "label": "F117.30",
    "source": "ftp",
    "module": 14600,
    "eps6": 119,
    "formule": "F117.30",
    "source_reference": "F117.30",
}

CATALOG_GB4 = {
    "id": "catalog::GB4",
    "code": "GB4",
    "source": "catalog",
    "e": 11000,
    "e15": 11000,
    "ratio_E10_E15": 1.30,
    "eps6": 100,
    "b": -0.2,
    "kc": 1.3,
    "sn": 0.30,
    "status": "to_confirm",
}

TRAFFIC = {"mja_pl": 200, "croissance_pct": 0, "duree_ans": 20, "cam": 1.0, "risque": 5}
PLATFORM = {
    "arase": {"E": 80, "module": 80, "module_source": "explicit"},
    "plateforme": {"classe_plateforme": "PF2qs", "module_plateforme_calcul": 80},
    "module_source": "explicit",
    "poisson": 0.35,
}


def _layer(**kw):
    base = {
        "ordre": 1,
        "fonction": "Assise",
        "materiau": "GB4",
        "famille": "bitumineux",
        "epaisseur": 12,
        "module": 14600,
        "poisson": 0.35,
        "interface_inf": "collé",
        "assise": True,
    }
    base.update(kw)
    return base


class TestAFtpModuleIsNotE15(unittest.TestCase):
    def test_ftp_unqualified_e_is_not_e15(self):
        layer, _params = apply_material_to_layer({}, FTP_F117)
        self.assertEqual(layer["module"], 14600)
        self.assertEqual(layer["meta"]["module"]["source_type"], "ftp")
        self.assertEqual(layer["meta"]["module"]["source_reference"], "F117.30")
        self.assertIsNone(layer.get("e15"))
        self.assertNotEqual(layer.get("e15"), 14600)


class TestBEthetaFromE15WhenThetaEq15(unittest.TestCase):
    def test_explicit_rule_copies_e15_when_theta_eq_15(self):
        layer = _layer(e15=14000, theta_eq=15, e_theta=None)
        layer["meta"] = {
            "e15": {"value": 14000, "source_type": "catalog", "source_reference": "GB4", "status": "to_confirm"},
        }
        layer, _params = apply_e_theta_from_e15_rule(layer, {})
        self.assertEqual(layer["e_theta"], 14000)
        self.assertEqual(layer["meta"]["e_theta"]["entry_mode"], "applied_rule")
        self.assertEqual(layer["meta"]["e_theta"]["rule"], "Eθ = E15 lorsque θeq = 15 °C")

    def test_theta_not_15_leaves_e_theta_empty(self):
        layer = _layer(e15=14000, theta_eq=12, e_theta=None)
        layer["meta"] = {"e15": {"value": 14000, "source_type": "catalog"}}
        layer, _params = apply_e_theta_from_e15_rule(layer, {})
        self.assertIsNone(layer.get("e_theta"))


class TestCE10FromRatio(unittest.TestCase):
    def test_e10_derived_from_e15_and_ratio(self):
        layer = _layer(e15=14000, ratio_E10_E15=1.30, e10=None, module=14600)
        layer["meta"] = {
            "e15": {"value": 14000, "source_type": "catalog", "source_reference": "GB4"},
            "ratio_E10_E15": {"value": 1.30, "source_type": "catalog", "source_reference": "GB4"},
        }
        layer, _params = apply_e10_from_ratio_rule(layer, {})
        self.assertAlmostEqual(layer["e10"], 18200)
        self.assertEqual(layer["meta"]["e10"]["entry_mode"], "applied_rule")
        self.assertEqual(layer["meta"]["e10"]["derived_from"], "E15")
        self.assertEqual(layer["meta"]["e10"]["formula"], "E10 = E15 × ratio_E10_E15")
        self.assertEqual(layer["meta"]["e10"]["ratio_used"], 1.30)
        self.assertEqual(layer["meta"]["e10"]["e15_value"], 14000)


def _stale_pair(base_kw, new_kw):
    layers = [_layer(**base_kw)]
    out = run_complet_payload(traffic=TRAFFIC, platform=PLATFORM, params={}, layers=layers)
    new_layers = [_layer(**new_kw)]
    mech = calculation_input_signature(
        traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=new_layers
    )
    fat = fatigue_input_signature(
        traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=new_layers
    )
    return reconcile_result_status(out["results"], current_signature=mech, fatigue_signature=fat)


class TestDEiteenStalesFatigue(unittest.TestCase):
    def test_change_e15_marks_fatigue_stale_not_mechanical(self):
        rec = _stale_pair(
            dict(e15=14000, ratio_E10_E15=1.30, e10=18200, e_theta=14000, eps6=119, b=-0.2, kc=1.3, sn=0.3),
            dict(e15=11000, ratio_E10_E15=1.30, e10=18200, e_theta=14000, eps6=119, b=-0.2, kc=1.3, sn=0.3),
        )
        self.assertEqual(rec["mechanical_status"], "current")
        self.assertEqual(rec["fatigue_status"], "stale")


class TestERatioStalesFatigue(unittest.TestCase):
    def test_change_ratio_marks_fatigue_stale_not_mechanical(self):
        rec = _stale_pair(
            dict(e15=14000, ratio_E10_E15=1.30, e10=18200, e_theta=14000, eps6=119, b=-0.2, kc=1.3, sn=0.3),
            dict(e15=14000, ratio_E10_E15=1.20, e10=18200, e_theta=14000, eps6=119, b=-0.2, kc=1.3, sn=0.3),
        )
        self.assertEqual(rec["mechanical_status"], "current")
        self.assertEqual(rec["fatigue_status"], "stale")


class TestFThetaEqStalesFatigue(unittest.TestCase):
    def test_change_theta_eq_marks_fatigue_stale(self):
        rec = _stale_pair(
            dict(e15=14000, theta_eq=15, e10=18200, e_theta=14000, eps6=119, b=-0.2, kc=1.3, sn=0.3),
            dict(e15=14000, theta_eq=12, e10=18200, e_theta=14000, eps6=119, b=-0.2, kc=1.3, sn=0.3),
        )
        self.assertEqual(rec["mechanical_status"], "current")
        self.assertEqual(rec["fatigue_status"], "stale")


class TestGF117NoE10From14600(unittest.TestCase):
    def test_f117_does_not_derive_e10_from_mechanical_e(self):
        layer, params = apply_material_to_layer({}, FTP_F117, catalog=CATALOG_GB4)
        self.assertEqual(layer["module"], 14600)
        self.assertIsNone(layer.get("e15"))
        self.assertIsNone(layer.get("e10"))
        self.assertIsNone(layer.get("e_theta"))
        snap = build_input_snapshot(layers=[layer], params=params)
        self.assertEqual(snap["layers"][0]["E_mechanical"]["value"], 14600)
        self.assertIsNone(snap["layers"][0]["E15"]["value"])
        self.assertIsNone(snap["layers"][0]["E10"]["value"])


class TestHHistorical14000Times130(unittest.TestCase):
    def test_historical_e15_14000_ratio_130_is_18200(self):
        layer = _layer(e15=14000, ratio_E10_E15=1.30, module=14600)
        layer["meta"] = {
            "e15": {"value": 14000, "source_type": "catalog", "source_reference": "GB4", "status": "to_confirm"},
            "ratio_E10_E15": {"value": 1.30, "source_type": "catalog", "source_reference": "GB4", "status": "to_confirm"},
        }
        layer, params = apply_e10_from_ratio_rule(layer, {})
        self.assertAlmostEqual(layer["e10"], 18200)
        snap = build_input_snapshot(layers=[layer], params=params)
        rec = snap["layers"][0]["E10"]
        self.assertAlmostEqual(rec["value"], 18200)
        self.assertEqual(rec["entry_mode"], "applied_rule")
        self.assertEqual(rec["derived_from"], "E15")
        self.assertEqual(rec["ratio_used"], 1.30)
        self.assertEqual(rec["formula"], "E10 = E15 × ratio_E10_E15")
        self.assertEqual(rec["e15_value"], 14000)


class TestCatalogToConfirmIsNotNormative(unittest.TestCase):
    def test_a_e15_to_confirm_not_auto_applied(self):
        layer, _params = apply_material_to_layer({}, FTP_F117, catalog=CATALOG_GB4)
        self.assertIsNone(layer.get("e15"))
        rec = layer["meta"]["e15"]["references"]["catalog"]
        self.assertEqual(rec["value"], 11000)
        self.assertEqual(rec["status"], "to_confirm")
        self.assertEqual(rec["source_type"], "catalog")
        self.assertFalse(is_qualified_normative(rec))

    def test_b_ratio_to_confirm_does_not_auto_derive_e10(self):
        layer, _params = apply_material_to_layer({}, FTP_F117, catalog=CATALOG_GB4)
        self.assertIsNone(layer.get("ratio_E10_E15"))
        self.assertIsNone(layer.get("e10"))
        self.assertEqual(layer["meta"]["ratio_E10_E15"]["references"]["catalog"]["value"], 1.30)
        self.assertEqual(layer["meta"]["ratio_E10_E15"]["references"]["catalog"]["status"], "to_confirm")

    def test_c_qualified_normative_is_auto_applied(self):
        catalog = {
            "code": "GB4",
            "source": "catalog",
            "status": "to_confirm",
            "properties": {
                "e": {"value": 11000, "source_type": "catalog", "source_reference": "GB4", "status": "to_confirm"},
                "b": {
                    "value": -0.2,
                    "source_type": "normative",
                    "source_reference": "NF P98-140",
                    "status": "normative",
                },
            },
        }
        layer, _params = apply_material_to_layer({}, FTP_F117, catalog=catalog)
        self.assertEqual(layer["b"], -0.2)
        self.assertEqual(layer["meta"]["b"]["source_type"], "normative")
        self.assertEqual(layer["meta"]["b"]["status"], "normative")
        self.assertEqual(layer["meta"]["b"]["entry_mode"], "applied_from_normative")
        self.assertIsNone(layer.get("e15"))

    def test_d_labels_distinguish_normative_and_catalog(self):
        catalog_rec = {"source_type": "catalog", "source_reference": "GB4", "status": "to_confirm"}
        normative_rec = {"source_type": "normative", "source_reference": "GB4", "status": "normative"}
        self.assertEqual(
            reference_display_label("catalog", catalog_rec, "GB4"),
            "Catalogue GB4 — à confirmer",
        )
        self.assertEqual(
            reference_display_label("normative", normative_rec, "GB4"),
            "Normatif GB4",
        )
        self.assertNotIn("Normatif", reference_display_label("catalog", catalog_rec, "GB4"))

    def test_e_f117_without_qualified_e15_leaves_moduli_empty(self):
        layer, _params = apply_material_to_layer({}, FTP_F117, catalog=CATALOG_GB4)
        self.assertEqual(layer["module"], 14600)
        self.assertEqual(layer["eps6"], 119)
        self.assertIsNone(layer.get("e15"))
        self.assertIsNone(layer.get("e_theta"))
        self.assertIsNone(layer.get("e10"))

    def test_f_explicit_catalog_to_confirm_applies_with_trace(self):
        layer, params = apply_material_to_layer({}, FTP_F117, catalog=CATALOG_GB4)
        layer, params = apply_property_reference(layer, "e15", "catalog", params=params)
        self.assertEqual(layer["e15"], 11000)
        rec = layer["meta"]["e15"]
        self.assertEqual(rec["source_type"], "catalog")
        self.assertEqual(rec["status"], "to_confirm")
        self.assertEqual(rec["entry_mode"], "applied_from_catalog")
        self.assertIsNone(layer.get("e10"))
        layer, params = apply_property_reference(layer, "ratio_E10_E15", "catalog", params=params)
        self.assertEqual(layer["ratio_E10_E15"], 1.30)
        self.assertAlmostEqual(layer["e10"], 14300)
        self.assertEqual(layer["meta"]["e10"]["entry_mode"], "applied_rule")
        self.assertEqual(layer["meta"]["e10"]["status"], "to_confirm")


if __name__ == "__main__":
    unittest.main()

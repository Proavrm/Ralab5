"""Chaîne matériau / fatigue : provenance, missing_inputs, statuts séparés, snapshot.

Ne recale pas PyMastic / Cournon. E=14600 n'est pas E10 ni Eθ.
"""

from __future__ import annotations

import unittest

from app.services.alize_coherence import (
    calculation_input_signature,
    fatigue_input_signature,
    reconcile_result_status,
)
from app.services.alize_input_policy import (
    apply_manual_property,
    apply_material_to_layer,
    apply_property_reference,
    build_input_snapshot,
    replay_layers_from_snapshot,
    reset_properties_from_kind,
    sanitize_materiaux,
    validate_fatigue_inputs,
    validate_mechanical_inputs,
)
from app.services.alize_mecanique import build_elastic_stack, run_complet_payload
from app.services.alize_reglementaire import material_params, run_reglementaire_payload
from app.services.alize_validation import validate_alize_inputs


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
    "label": "GB4",
    "source": "catalog",
    "e": 11000,
    "e15": 11000,
    "e10": 11000,
    "ratio_E10_E15": 1.30,
    "eps6": 100,
    "b": -0.2,
    "kc": 1.3,
    "sn": 0.30,
    "status": "to_confirm",
    "source_reference": "catalogue typique RaLab",
}

TRAFFIC = {"mja_pl": 200, "croissance_pct": 0, "duree_ans": 20, "cam": 1.0, "risque": 5}
PLATFORM = {
    "arase": {"E": 80, "module": 80, "module_source": "explicit"},
    "plateforme": {"classe_plateforme": "PF2qs", "module_plateforme_calcul": 80},
    "module_source": "explicit",
    "poisson": 0.35,
}


def _layers(*, e=14600, nu=0.35, e_theta=None, e10=None, eps6=None, b=None, kc=None, sn=None, temp=15):
    return [
        {
            "ordre": 1,
            "fonction": "Roulement",
            "fonction_structurale": "roulement",
            "materiau": "BBSG3",
            "famille": "bitumineux",
            "epaisseur": 5,
            "module": 7000,
            "poisson": nu,
            "interface_inf": "collé",
            "temperature_calcul": temp,
            "frequence": 10,
        },
        {
            "ordre": 2,
            "fonction": "Assise",
            "fonction_structurale": "assise",
            "materiau": "GB4 F117.30",
            "famille": "bitumineux",
            "epaisseur": 12,
            "module": e,
            "poisson": nu,
            "interface_inf": "collé",
            "assise": True,
            "e_theta": e_theta,
            "e10": e10,
            "eps6": eps6,
            "b": b,
            "kc": kc,
            "sn": sn,
            "temperature_calcul": temp,
            "frequence": 10,
        },
    ]


class TestAFtpAppliesOnlyPresentFields(unittest.TestCase):
    def test_ftp_f117_applies_e_and_eps6_only(self):
        layer, params = apply_material_to_layer(
            {"materiau": "GB4", "poisson": 0.35, "epaisseur": 12},
            FTP_F117,
        )
        self.assertEqual(layer["module"], 14600)
        self.assertEqual(layer["eps6"], 119)
        self.assertEqual(layer["poisson"], 0.35)
        self.assertIsNone(layer.get("e_theta"))
        self.assertIsNone(layer.get("e10"))
        self.assertIsNone(layer.get("b"))
        self.assertIsNone(layer.get("kc"))
        self.assertIsNone(layer.get("sn"))
        self.assertEqual(layer["meta"]["eps6"]["source_type"], "ftp")
        self.assertEqual(layer["meta"]["eps6"]["source_reference"], "F117.30")
        self.assertEqual(layer["meta"]["eps6"]["entry_mode"], "applied_from_ftp")
        self.assertNotEqual(layer["meta"]["eps6"]["entry_mode"], "user_input")
        snap = params["materiaux"]["GB4 F117.30"]
        self.assertEqual(snap["eps6"], 119)
        self.assertNotIn("e10", snap)
        self.assertNotIn("b", snap)

    def test_ftp_then_catalog_per_property(self):
        layer, params = apply_material_to_layer(
            {"poisson": 0.35, "epaisseur": 12},
            FTP_F117,
            catalog=CATALOG_GB4,
        )
        self.assertEqual(layer["module"], 14600)
        self.assertEqual(layer["meta"]["module"]["entry_mode"], "applied_from_ftp")
        self.assertEqual(layer["eps6"], 119)
        self.assertIsNone(layer.get("e15"))
        self.assertIsNone(layer.get("ratio_E10_E15"))
        self.assertIsNone(layer.get("e10"))
        self.assertIsNone(layer.get("b"))
        self.assertIsNone(layer.get("kc"))
        self.assertIsNone(layer.get("sn"))
        self.assertIsNone(layer.get("e_theta"))
        self.assertEqual(layer["poisson"], 0.35)
        self.assertEqual(layer["meta"]["e15"]["references"]["catalog"]["value"], 11000)
        self.assertEqual(layer["meta"]["e15"]["references"]["catalog"]["status"], "to_confirm")
        self.assertEqual(layer["meta"]["module"]["references"]["ftp"]["value"], 14600)
        self.assertIsNone((layer["meta"]["module"].get("references") or {}).get("catalog"))
        self.assertEqual(layer["material_source_status"], "ftp_available")
        self.assertEqual(layer["principal_source"], "FTP F117.30")
        self.assertNotEqual(layer["principal_source"], "Normatif")


class TestManualKeepsReferences(unittest.TestCase):
    def test_manual_override_does_not_erase_ftp_or_catalog(self):
        layer, params = apply_material_to_layer({}, FTP_F117, catalog=CATALOG_GB4)
        layer, params = apply_manual_property(layer, "module", 15000, params=params)
        self.assertEqual(layer["module"], 15000)
        self.assertEqual(layer["meta"]["module"]["source_type"], "user_input")
        self.assertEqual(layer["meta"]["module"]["entry_mode"], "manual_user_entry")
        self.assertEqual(layer["meta"]["module"]["references"]["ftp"]["value"], 14600)
        self.assertEqual(layer["meta"]["e15"]["references"]["catalog"]["value"], 11000)
        self.assertEqual(layer["meta"]["module"]["selected_value"], 15000)
        self.assertEqual(layer["meta"]["module"]["reference_value"], 14600)
        self.assertEqual(layer["meta"]["module"]["reference_source_type"], "ftp")
        self.assertEqual(layer["meta"]["module"]["reference_source_reference"], "F117.30")
        layer, params = apply_property_reference(layer, "module", "ftp", params=params)
        self.assertEqual(layer["module"], 14600)
        self.assertEqual(layer["meta"]["module"]["entry_mode"], "applied_from_ftp")

    def test_reset_normative_does_not_change_ftp_e(self):
        layer, params = apply_material_to_layer({}, FTP_F117, catalog=CATALOG_GB4)
        layer, params = apply_manual_property(layer, "b", -0.25, params=params)
        layer, params = apply_manual_property(layer, "module", 15000, params=params)
        layer, params = reset_properties_from_kind(layer, "catalog", params=params)
        self.assertEqual(layer["module"], 15000)
        self.assertEqual(layer["meta"]["module"]["entry_mode"], "manual_user_entry")
        self.assertEqual(layer["b"], -0.2)
        self.assertEqual(layer["meta"]["b"]["entry_mode"], "applied_from_catalog")

    def test_reset_ftp_does_not_change_catalog_b(self):
        layer, params = apply_material_to_layer({}, FTP_F117, catalog=CATALOG_GB4)
        layer, params = apply_property_reference(layer, "b", "catalog", params=params)
        layer, params = apply_manual_property(layer, "module", 15000, params=params)
        layer, params = reset_properties_from_kind(layer, "ftp", params=params)
        self.assertEqual(layer["module"], 14600)
        self.assertEqual(layer["meta"]["module"]["entry_mode"], "applied_from_ftp")
        self.assertEqual(layer["b"], -0.2)
        self.assertEqual(layer["meta"]["b"]["entry_mode"], "applied_from_catalog")

    def test_catalog_nested_properties(self):
        catalog = {
            "code": "GB4",
            "source": "catalog",
            "status": "to_confirm",
            "properties": {
                "e": {"value": 11000, "source_type": "catalog", "source_reference": "GB4", "status": "to_confirm"},
                "b": {"value": -0.2, "source_type": "catalog", "source_reference": "GB4", "status": "to_confirm"},
                "e10": {"value": 11000, "source_type": "catalog", "source_reference": "GB4", "status": "to_confirm"},
            },
        }
        layer, _params = apply_material_to_layer({}, FTP_F117, catalog=catalog)
        self.assertEqual(layer["module"], 14600)
        self.assertIsNone(layer.get("b"))
        self.assertIsNone(layer.get("e15"))
        self.assertIsNone(layer.get("e10"))
        self.assertEqual(layer["meta"]["b"]["references"]["catalog"]["value"], -0.2)
        self.assertEqual(layer["meta"]["e15"]["references"]["catalog"]["value"], 11000)
        self.assertIsNone(layer.get("e_theta"))


class TestBMissingE(unittest.TestCase):
    def test_e_absent_mechanical_non_calculable(self):
        layers = _layers()
        layers[1]["module"] = None
        errors = validate_alize_inputs(layers=layers, traffic=TRAFFIC, platform=PLATFORM)
        self.assertTrue(any("Module E manquant" in e for e in errors))
        mech = validate_mechanical_inputs(layers=layers, platform=PLATFORM)
        self.assertFalse(mech["mechanical_calculable"])
        self.assertIn("E", mech["missing_inputs"])


class TestCMissingNu(unittest.TestCase):
    def test_nu_absent_no_silent_035(self):
        layers = _layers(nu=None)
        errors = validate_alize_inputs(layers=layers, traffic=TRAFFIC, platform=PLATFORM)
        self.assertTrue(any("ν manquant" in e for e in errors))
        with self.assertRaises(ValueError) as ctx:
            build_elastic_stack(layers, PLATFORM)
        self.assertIn("NON CALCULABLE", str(ctx.exception))
        self.assertIn("0,35", str(ctx.exception))
        out = run_complet_payload(traffic=TRAFFIC, platform=PLATFORM, params={}, layers=layers)
        self.assertFalse(out["ok"])
        self.assertTrue(any("ν manquant" in w for w in out.get("warnings") or []))


class TestDEMissingModuli(unittest.TestCase):
    def test_e_theta_absent_fatigue_non_calculable(self):
        info = validate_fatigue_inputs(
            layers=_layers(eps6=119, e10=18200, b=-0.2, kc=1.3, sn=0.3),
            params={},
            traffic=TRAFFIC,
            platform=PLATFORM,
        )
        self.assertFalse(info["fatigue_calculable"])
        self.assertIn("E_theta", info["missing_inputs"])

    def test_e10_absent_fatigue_non_calculable(self):
        info = validate_fatigue_inputs(
            layers=_layers(eps6=119, e_theta=14600, b=-0.2, kc=1.3, sn=0.3),
            params={},
            traffic=TRAFFIC,
            platform=PLATFORM,
        )
        self.assertFalse(info["fatigue_calculable"])
        self.assertIn("E10", info["missing_inputs"])


class TestFMissingBKcSn(unittest.TestCase):
    def test_missing_b_kc_sn_listed(self):
        info = validate_fatigue_inputs(
            layers=_layers(eps6=119),
            params={},
            traffic=TRAFFIC,
            platform=PLATFORM,
        )
        self.assertFalse(info["fatigue_calculable"])
        for name in ("E_theta", "E10", "b", "kc", "SN"):
            self.assertIn(name, info["missing_inputs"], info["missing_inputs"])


class TestGCatalogApply(unittest.TestCase):
    def test_catalog_apply_sets_entry_mode(self):
        layer, params = apply_material_to_layer({"materiau": "x", "poisson": 0.35}, CATALOG_GB4)
        self.assertIsNone(layer.get("b"))
        self.assertIsNone(layer.get("kc"))
        self.assertIsNone(layer.get("sn"))
        self.assertEqual(layer["meta"]["b"]["references"]["catalog"]["value"], -0.2)
        self.assertEqual(layer["meta"]["b"]["references"]["catalog"]["status"], "to_confirm")
        self.assertEqual(layer["poisson"], 0.35)
        self.assertFalse(layer["ftp_available"])
        self.assertNotEqual(layer["principal_source"], "Normatif")
        self.assertEqual(layer["principal_source"], "Catalogue — à confirmer")


class TestHFtpNotUserInput(unittest.TestCase):
    def test_ftp_entry_mode_is_applied_from_ftp(self):
        layer, params = apply_material_to_layer({}, FTP_F117)
        rec = layer["meta"]["module"]
        self.assertEqual(rec["source_type"], "ftp")
        self.assertEqual(rec["entry_mode"], "applied_from_ftp")
        self.assertNotEqual(rec["source_type"], "user_input")
        self.assertEqual(params["materiaux"]["GB4 F117.30"]["_sources"]["eps6"]["entry_mode"], "applied_from_ftp")


class TestIJKStaleDomains(unittest.TestCase):
    def _run(self, **layer_kw):
        return run_complet_payload(
            traffic=TRAFFIC,
            platform=PLATFORM,
            params={},
            layers=_layers(e_theta=14000, e10=18200, eps6=119, b=-0.2, kc=1.3, sn=0.3, **layer_kw),
        )

    def test_change_e_marks_mechanical_stale(self):
        out = self._run()
        self.assertTrue(out["ok"], out.get("warnings"))
        self.assertEqual(out["results"]["mechanical_status"], "current")
        new_layers = _layers(e=15000, e_theta=14000, e10=18200, eps6=119, b=-0.2, kc=1.3, sn=0.3)
        mech = calculation_input_signature(
            traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=new_layers
        )
        fat = fatigue_input_signature(
            traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=new_layers
        )
        rec = reconcile_result_status(
            out["results"], current_signature=mech, fatigue_signature=fat
        )
        self.assertEqual(rec["mechanical_status"], "stale")
        self.assertEqual(rec["fatigue_status"], "current")

    def test_change_e_theta_marks_fatigue_stale_only(self):
        out = self._run()
        self.assertEqual(out["results"]["mechanical_status"], "current")
        self.assertEqual(out["results"]["fatigue_status"], "current")
        new_layers = _layers(e_theta=15000, e10=18200, eps6=119, b=-0.2, kc=1.3, sn=0.3)
        mech = calculation_input_signature(
            traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=new_layers
        )
        fat = fatigue_input_signature(
            traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=new_layers
        )
        rec = reconcile_result_status(
            out["results"], current_signature=mech, fatigue_signature=fat
        )
        self.assertEqual(rec["mechanical_status"], "current")
        self.assertEqual(rec["fatigue_status"], "stale")

    def test_change_eps6_b_kc_sn_marks_fatigue_stale(self):
        out = self._run()
        new_layers = _layers(e_theta=14000, e10=18200, eps6=111, b=-0.21, kc=1.2, sn=0.25)
        mech = calculation_input_signature(
            traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=new_layers
        )
        fat = fatigue_input_signature(
            traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=new_layers
        )
        rec = reconcile_result_status(
            out["results"], current_signature=mech, fatigue_signature=fat
        )
        self.assertEqual(rec["mechanical_status"], "current")
        self.assertEqual(rec["fatigue_status"], "stale")


class TestLInformativeTemperature(unittest.TestCase):
    def test_temperature_does_not_stale(self):
        layers = _layers(e_theta=14000, e10=18200, eps6=119, b=-0.2, kc=1.3, sn=0.3, temp=15)
        out = run_complet_payload(traffic=TRAFFIC, platform=PLATFORM, params={}, layers=layers)
        self.assertTrue(out["ok"], out.get("warnings"))
        warmer = _layers(e_theta=14000, e10=18200, eps6=119, b=-0.2, kc=1.3, sn=0.3, temp=25)
        mech = calculation_input_signature(
            traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=warmer
        )
        fat = fatigue_input_signature(
            traffic=out["traffic"], platform=PLATFORM, params=out["params"], layers=warmer
        )
        rec = reconcile_result_status(
            out["results"], current_signature=mech, fatigue_signature=fat
        )
        self.assertEqual(rec["mechanical_status"], "current")
        self.assertEqual(rec["fatigue_status"], "current")
        self.assertEqual(out["results"]["mechanical_input_signature"], mech)
        self.assertEqual(out["results"]["fatigue_input_signature"], fat)


class TestMOrphanGb4(unittest.TestCase):
    def test_legacy_gb4_18200_never_feeds_f117(self):
        params = {
            "materiaux": {
                "GB4": {
                    "eps6": 111,
                    "e10": 18200,
                    "e_theta": 14600,
                    "kc": 1.3,
                    "sn": 0.3,
                    "b": -0.2,
                },
                "GB4 F117.30": {"eps6": 119, "_sources": {"eps6": {"source_type": "ftp", "source_reference": "F117.30"}}},
            }
        }
        layers = _layers(eps6=119)
        params = sanitize_materiaux(params, layers)
        self.assertTrue(params["materiaux"]["GB4"]["_orphaned"])
        self.assertEqual(params["materiaux"]["GB4"]["status"], "unverified")
        mp = material_params("GB4 F117.30", layers[1], params)
        self.assertEqual(mp["eps6"], 119)
        self.assertIsNone(mp["e10"])
        self.assertIsNone(mp["e_theta"])
        self.assertNotEqual(mp["e10"], 18200)


class TestNSnapshotReplay(unittest.TestCase):
    def test_snapshot_replays_without_ftp_lookup(self):
        layer, params = apply_material_to_layer({"epaisseur": 12, "poisson": 0.35}, FTP_F117)
        snap = build_input_snapshot(layers=[layer], params=params, traffic=TRAFFIC, platform=PLATFORM)
        row = snap["layers"][0]
        self.assertEqual(row["e"], 14600)
        self.assertEqual(row["eps6"], 119)
        self.assertIsNone(row["e10"])
        self.assertEqual(row["sources"]["eps6"]["entry_mode"], "applied_from_ftp")
        self.assertEqual(row["material_source_status"], "ftp_available")
        self.assertEqual(row["principal_source"], "FTP F117.30")
        self.assertEqual(snap["materials"][0]["material_source_status"], "ftp_available")
        replayed_layers, replayed_params = replay_layers_from_snapshot(snap)
        mp = material_params("GB4 F117.30", replayed_layers[0], replayed_params)
        self.assertEqual(mp["eps6"], 119)
        self.assertEqual(mp["_sources"]["eps6"]["source_type"], "ftp")
        self.assertIsNone(mp["e10"])


class TestFatigueStatusNotPromoted(unittest.TestCase):
    def test_mechanical_current_does_not_promote_fatigue(self):
        out = run_reglementaire_payload(
            traffic=TRAFFIC,
            platform=PLATFORM,
            params={},
            layers=_layers(eps6=119),
        )
        self.assertIsNone((out.get("results") or {}).get("epsT_adm"))
        self.assertFalse((out.get("results") or {}).get("fatigue_calculable"))
        missing = (out.get("results") or {}).get("fatigue_missing_inputs") or []
        for name in ("E_theta", "E10", "b", "kc", "SN"):
            self.assertIn(name, missing)


if __name__ == "__main__":
    unittest.main()

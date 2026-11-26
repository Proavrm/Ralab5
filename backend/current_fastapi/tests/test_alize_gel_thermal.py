"""Gouvernance des couches thermiques : snapshot, signature, stale."""

from __future__ import annotations

import unittest

from app.services import alize_gel
from app.services.alize_gel import (
    THERMAL_MODE_STRUCTURE,
    THERMAL_MODE_USER,
    gel_input_signature,
    infer_thermal_layers,
    is_thermal_excluded_layer,
    mark_gel_results_stale,
    migrate_structure_thermal_if_matches,
    persistable_gel_inputs,
    reproduce_ia_from_gel_snapshot,
    run_gel_payload,
    structure_matches_note_thermal,
)


NOTE_LAYERS = [
    {"id": 101, "ordre": 1, "materiau": "BBME3", "famille": "bitumineux", "epaisseur": 5},
    {"id": 102, "ordre": 2, "materiau": "GNT 0/31,5", "famille": "GNT/Sols", "epaisseur": 15},
    {"id": 103, "ordre": 3, "materiau": "Mâchefer", "famille": "GNT/Sols", "epaisseur": 27},
    {"id": 104, "ordre": 4, "materiau": "PF arase", "famille": "arase", "module": 63},
]

GEL_NOTE = {
    "an": 12,
    "hn_m": 0.52,
    "qg": 0,
    "qm": 0,
    "ir": 115,
    "ia_etude": 116.9,
}


class ThermalSnapshotTests(unittest.TestCase):
    def test_a_structure_snapshot_has_layer_id_and_ab(self):
        out = run_gel_payload(GEL_NOTE, NOTE_LAYERS)
        self.assertTrue(out["ok"])
        self.assertEqual(out["gel"]["thermal_layers_mode"], THERMAL_MODE_STRUCTURE)
        self.assertNotIn("thermal_layers", out["gel"])
        rows = out["input_snapshot"]["thermal_layers"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["layer_id"], 101)
        self.assertEqual(rows[0]["material"], "BBME3")
        self.assertAlmostEqual(rows[0]["thickness_m"], 0.05)
        self.assertEqual(rows[0]["a"], 0.8)
        self.assertEqual(rows[0]["b"], 6.0)
        self.assertEqual(rows[0]["source_type"], THERMAL_MODE_STRUCTURE)
        self.assertTrue(rows[0]["inferred_from_structure"])
        self.assertEqual(rows[1]["layer_id"], 102)
        self.assertEqual(rows[1]["a"], 0.8)
        self.assertEqual(rows[1]["b"], 10.0)
        self.assertAlmostEqual(out["results"]["IA_simplifiee"]["value"], 57.96, delta=0.01)


class ThermalStaleTests(unittest.TestCase):
    def _run(self, layers):
        return run_gel_payload(GEL_NOTE, layers)

    def test_b_bbme_5_to_6_stale(self):
        out = self._run(NOTE_LAYERS)
        changed = [dict(NOTE_LAYERS[0], epaisseur=6), *NOTE_LAYERS[1:]]
        stale = mark_gel_results_stale({"gel": out["results"]}, GEL_NOTE, layers=changed)
        self.assertEqual(stale["gel"]["result_status"], "stale")

    def test_c_gnt_15_to_20_stale(self):
        out = self._run(NOTE_LAYERS)
        changed = [NOTE_LAYERS[0], dict(NOTE_LAYERS[1], epaisseur=20), *NOTE_LAYERS[2:]]
        stale = mark_gel_results_stale({"gel": out["results"]}, GEL_NOTE, layers=changed)
        self.assertEqual(stale["gel"]["result_status"], "stale")

    def test_d_material_change_stale(self):
        out = self._run(NOTE_LAYERS)
        changed = [dict(NOTE_LAYERS[0], materiau="BBSG3"), *NOTE_LAYERS[1:]]
        stale = mark_gel_results_stale({"gel": out["results"]}, GEL_NOTE, layers=changed)
        self.assertEqual(stale["gel"]["result_status"], "stale")

    def test_e1_current_reopen_unchanged_stays_current(self):
        out = self._run(NOTE_LAYERS)
        same = mark_gel_results_stale({"gel": out["results"]}, GEL_NOTE, layers=NOTE_LAYERS)
        self.assertEqual(same["gel"]["result_status"], "current")

    def test_e2_stale_reopen_unchanged_stays_stale(self):
        out = self._run(NOTE_LAYERS)
        already_stale = {"gel": {**out["results"], "result_status": "stale"}}
        reopened = mark_gel_results_stale(already_stale, GEL_NOTE, layers=NOTE_LAYERS)
        self.assertEqual(reopened["gel"]["result_status"], "stale")

    def test_e3_stale_then_calculer_becomes_current(self):
        out = self._run(NOTE_LAYERS)
        stale_sig = out["results"]["input_signature"]
        already_stale = {"gel": {**out["results"], "result_status": "stale"}}
        self.assertEqual(
            mark_gel_results_stale(already_stale, GEL_NOTE, layers=NOTE_LAYERS)["gel"]["result_status"],
            "stale",
        )
        recomputed = run_gel_payload(GEL_NOTE, NOTE_LAYERS)
        self.assertEqual(recomputed["results"]["result_status"], "current")
        self.assertEqual(recomputed["results"]["input_signature"], gel_input_signature(GEL_NOTE, NOTE_LAYERS))
        self.assertEqual(recomputed["results"]["input_signature"], stale_sig)


class ThermalUserModeTests(unittest.TestCase):
    def test_f_unused_structure_change_does_not_stale(self):
        gel = {
            **GEL_NOTE,
            "thermal_layers_mode": THERMAL_MODE_USER,
            "thermal_layers": [
                {"materiau": "BBME3", "epaisseur_m": 0.05, "coeff_ab": "BB", "a": 0.8, "b": 6.0},
                {"materiau": "GNT 0/31,5", "epaisseur_m": 0.15, "coeff_ab": "GNT", "a": 0.8, "b": 10.0},
            ],
        }
        out = run_gel_payload(gel, NOTE_LAYERS)
        changed = [dict(NOTE_LAYERS[0], epaisseur=8), *NOTE_LAYERS[1:]]
        same = mark_gel_results_stale({"gel": out["results"]}, gel, layers=changed)
        self.assertEqual(same["gel"]["result_status"], "current")

    def test_g_manual_thermal_change_stale(self):
        gel = {
            **GEL_NOTE,
            "thermal_layers_mode": THERMAL_MODE_USER,
            "thermal_layers": [
                {"materiau": "BBME3", "epaisseur_m": 0.05, "a": 0.8, "b": 6.0},
            ],
        }
        out = run_gel_payload(gel, NOTE_LAYERS)
        changed = {
            **gel,
            "thermal_layers": [{"materiau": "BBME3", "epaisseur_m": 0.06, "a": 0.8, "b": 6.0}],
        }
        stale = mark_gel_results_stale({"gel": out["results"]}, changed, layers=NOTE_LAYERS)
        self.assertEqual(stale["gel"]["result_status"], "stale")


class ThermalReproduceTests(unittest.TestCase):
    def test_h_snapshot_reproduces_qpf_it_is_ia(self):
        out = run_gel_payload(GEL_NOTE, NOTE_LAYERS)
        replay = reproduce_ia_from_gel_snapshot(out["input_snapshot"])
        self.assertAlmostEqual(replay["QPF"], out["results"]["QPF"]["value"], places=6)
        self.assertAlmostEqual(replay["It"], out["results"]["simplifie"]["It"]["value"], places=6)
        self.assertAlmostEqual(replay["IS"], out["results"]["simplifie"]["IS"]["value"], places=6)
        self.assertAlmostEqual(replay["IA"], out["results"]["IA_simplifiee"]["value"], places=6)

    def test_i_frozen_ab_survive_catalog_change(self):
        out = run_gel_payload(GEL_NOTE, NOTE_LAYERS)
        snap = out["input_snapshot"]
        self.assertEqual(snap["thermal_layers"][0]["a"], 0.8)
        original = dict(alize_gel.COEFF_AB)
        try:
            alize_gel.COEFF_AB["BBME"] = (9.0, 90.0)
            alize_gel.COEFF_AB["BB"] = (9.0, 90.0)
            alize_gel.COEFF_AB["GNT"] = (9.0, 90.0)
            replay = reproduce_ia_from_gel_snapshot(snap)
            self.assertAlmostEqual(replay["IA"], out["results"]["IA_simplifiee"]["value"], places=6)
        finally:
            alize_gel.COEFF_AB.clear()
            alize_gel.COEFF_AB.update(original)


class ThermalMigrationTests(unittest.TestCase):
    def test_j_matching_structure_drops_user_duplication(self):
        self.assertTrue(structure_matches_note_thermal(NOTE_LAYERS))
        gel = {
            **GEL_NOTE,
            "thermal_layers": [
                {"materiau": "BBME3", "epaisseur_m": 0.05},
                {"materiau": "GNT 0/31,5", "epaisseur_m": 0.15},
            ],
        }
        migrated = migrate_structure_thermal_if_matches(gel, NOTE_LAYERS)
        self.assertEqual(migrated["thermal_layers_mode"], THERMAL_MODE_STRUCTURE)
        self.assertNotIn("thermal_layers", migrated)
        persisted = persistable_gel_inputs(migrated)
        self.assertNotIn("thermal_layers", persisted)


class ThermalStructuredExclusionTests(unittest.TestCase):
    def test_structured_family_excludes_without_text(self):
        layer = {"materiau": "Forme 0/40", "material_family": "MACHEFER", "epaisseur": 27}
        self.assertTrue(is_thermal_excluded_layer(layer))
        inferred = infer_thermal_layers([
            {"id": 1, "materiau": "BBME3", "famille": "bitumineux", "epaisseur": 5},
            layer,
        ])
        self.assertEqual([row["material"] for row in inferred], ["BBME3"])

    def test_structured_role_and_niveau(self):
        self.assertTrue(is_thermal_excluded_layer({"materiau": "Sol", "fonction": "plateforme", "epaisseur": 10}))
        self.assertTrue(is_thermal_excluded_layer({"materiau": "GNT", "niveau": "qpf", "epaisseur": 15}))
        self.assertFalse(is_thermal_excluded_layer({"materiau": "GNT 0/31,5", "famille": "GNT/Sols", "fonction": "Fondation", "epaisseur": 15}))

    def test_legacy_machefer_text_still_excluded(self):
        self.assertTrue(is_thermal_excluded_layer({"materiau": "Mâchefer 0/40", "famille": "GNT/Sols", "epaisseur": 27}))

    def test_g9_stays_catalog_to_confirm_with_same_numbers(self):
        from app.services.alize_input_policy import is_qualified_normative
        from app.services.alize_material_catalog import NF_P98_086_2019_DOC_DEBT
        from app.services.alize_reglementaire import KS_RULESET_NF_P98_086

        self.assertEqual(
            NF_P98_086_2019_DOC_DEBT,
            "Qualification NF P98-086:2019 — Annexe D / E / G à réaliser dès disponibilité du document.",
        )
        self.assertEqual(KS_RULESET_NF_P98_086["doc_debt"], NF_P98_086_2019_DOC_DEBT)
        self.assertEqual(KS_RULESET_NF_P98_086["status"], "verified_against_NF_P98_086_2019_C2")
        row = infer_thermal_layers([{"materiau": "GB4", "epaisseur": 9}])[0]
        self.assertEqual(row["rho_d"]["value"], 2350.0)
        self.assertEqual(row["lambda_u"]["value"], 1.9)
        self.assertEqual(row["lambda_f"]["value"], 1.9)
        self.assertEqual(row["w_pct"]["value"], 1.0)
        self.assertEqual(row["rho_d"]["source_type"], "catalog")
        self.assertEqual(row["rho_d"]["status"], "to_confirm")
        self.assertFalse(is_qualified_normative(row["rho_d"]))
        self.assertNotIn(row["rho_d"]["status"], {"normative", "verified"})


if __name__ == "__main__":
    unittest.main()

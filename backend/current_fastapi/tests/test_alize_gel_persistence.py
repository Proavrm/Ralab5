"""Gouvernance gel : merge, hint ≠ input, référence explicite, stale, pas de riom_gel()."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from app.services.alize_gel import (
    apply_gel_document_reference,
    gel_input_signature,
    mark_gel_results_stale,
    merge_gel_json,
    persistable_gel_inputs,
    run_gel_payload,
    suggest_hn_m_from_layers,
)
from app.services.traced_value import traced


SERVICES_DIR = Path(__file__).resolve().parents[1] / "app"
PRODUCT_FILES = (
    SERVICES_DIR / "services" / "alize_gel.py",
    SERVICES_DIR / "services" / "alize_mecanique.py",
    SERVICES_DIR / "services" / "alize_reglementaire.py",
    SERVICES_DIR / "services" / "alize_alerts.py",
    SERVICES_DIR / "services" / "alize_input_policy.py",
    SERVICES_DIR / "repositories" / "calculs_repository.py",
)


class GelMergeAutosaveTests(unittest.TestCase):
    def test_a_rich_gel_plus_one_flag_keeps_all_keys(self):
        rich = {
            "ir": traced(115, "°C.j", source_type="document_reference", source_reference="Note RIOM"),
            "an": traced(12, "(°C.j)^0.5 / m", source_type="user_input"),
            "hn_m": traced(0.52, "m", source_type="document_reference"),
            "qg": traced(0, "(°C.j)^0.5", source_type="user_input"),
            "qm": traced(0, "(°C.j)^0.5", source_type="user_input"),
            "ia_etude": traced(116.9, "°C.j", source_type="external_calculation"),
            "thermal_layers_mode": "user_input",
            "thermal_layers": [{"materiau": "BBME3", "epaisseur_m": 0.05}],
            "sol_a_assumed": True,
            "assimilate_sol_a": True,
            "methode_conformite_retenue": "simplifiee",
            "planche": {"tete_notes": "garder"},
            "Qng": {"value": 5.234},
            "conforme": None,
        }
        patch = {
            "sol_a_assumed": False,
            "assimilate_sol_a": False,
            "methode_conformite_retenue": "simplifiee",
            "conforme": None,
        }
        merged = merge_gel_json(rich, patch)
        self.assertAlmostEqual(merged["ir"]["value"], 115)
        self.assertAlmostEqual(merged["an"]["value"], 12)
        self.assertAlmostEqual(merged["hn_m"]["value"], 0.52)
        self.assertEqual(merged["qg"]["value"], 0)
        self.assertEqual(merged["qm"]["value"], 0)
        self.assertAlmostEqual(merged["ia_etude"]["value"], 116.9)
        self.assertEqual(merged["thermal_layers"][0]["materiau"], "BBME3")
        self.assertEqual(merged["planche"]["tete_notes"], "garder")
        self.assertFalse(merged["sol_a_assumed"])
        self.assertNotIn("Qng", merged)
        self.assertNotIn("conforme", merged)


class GelHintNotPersistedTests(unittest.TestCase):
    def test_b_hn_absent_machefer_27_is_hint_only(self):
        layers = [
            {"materiau": "BBME3", "epaisseur": 5},
            {"materiau": "GNT", "epaisseur": 15},
            {"materiau": "Mâchefer", "epaisseur": 27, "module": 270},
        ]
        hint = suggest_hn_m_from_layers(layers)
        self.assertIsNotNone(hint)
        self.assertAlmostEqual(hint["value"], 0.27)
        self.assertEqual(hint["kind"], "placeholder_hint")
        self.assertIn("0.27", hint["label"])

        out = run_gel_payload({"sol_a_assumed": True, "an": 12}, layers)
        self.assertFalse(out["ok"])
        self.assertNotIn("hn_m", out["gel"])
        self.assertIsNone(out["input_snapshot"]["hn_m"])
        self.assertAlmostEqual(out["results"]["hn_hint"]["value"], 0.27)
        self.assertFalse(out["input_snapshot"]["hn_hint"]["used_as_input"])
        persisted = persistable_gel_inputs(out["gel"])
        self.assertNotIn("hn_m", persisted)
        self.assertNotIn("Qng", persisted)


class GelDocumentReferenceTests(unittest.TestCase):
    def test_c_explicit_document_reference_copies_and_traces(self):
        existing = {"sol_a_assumed": True, "methode_conformite_retenue": "simplifiee"}
        applied = apply_gel_document_reference(
            existing,
            {
                "ir": 115,
                "an": 12,
                "hn_m": 0.52,
                "qg": 0,
                "qm": 0,
                "ia_etude": 116.9,
            },
            source_type="document_reference",
            source_reference="NT RIOM — modèle thermique numérique",
        )
        self.assertEqual(applied["source_type"], "document_reference")
        self.assertEqual(applied["source_reference"], "NT RIOM — modèle thermique numérique")
        self.assertAlmostEqual(applied["an"]["value"], 12)
        self.assertAlmostEqual(applied["hn_m"]["value"], 0.52)
        self.assertEqual(applied["an"]["source_type"], "document_reference")
        self.assertEqual(applied["ia_etude"]["source_type"], "document_reference")
        self.assertTrue(applied["sol_a_assumed"])

        out = run_gel_payload(applied, [
            {"materiau": "BBME3", "epaisseur": 5},
            {"materiau": "GNT", "epaisseur": 15},
            {"materiau": "Mâchefer", "epaisseur": 52},
        ])
        self.assertTrue(out["ok"])
        self.assertEqual(out["input_snapshot"]["source_type"], "document_reference")
        self.assertAlmostEqual(out["input_snapshot"]["an"], 12)
        self.assertAlmostEqual(out["input_snapshot"]["hn_m"], 0.52)
        self.assertAlmostEqual(out["results"]["IA_simplifiee"]["value"], 98.50, delta=0.01)
        self.assertAlmostEqual(applied["ia_etude"]["value"], 116.9)
        self.assertNotAlmostEqual(out["results"]["IA_simplifiee"]["value"], 116.9, delta=1.0)


class GelStaleTests(unittest.TestCase):
    def test_d_changing_input_marks_previous_result_stale(self):
        gel = {
            "an": 12,
            "hn_m": 0.52,
            "qg": 0,
            "qm": 0,
        }
        out = run_gel_payload(gel, None)
        results = {"gel": out["results"]}
        self.assertEqual(results["gel"]["result_status"], "current")
        changed = {**gel, "an": 10}
        stale = mark_gel_results_stale(results, changed)
        self.assertEqual(stale["gel"]["result_status"], "stale")
        self.assertNotEqual(gel_input_signature(gel), gel_input_signature(changed))


class NoSilentRiomGelTests(unittest.TestCase):
    def test_e_product_engine_does_not_read_riom_gel(self):
        for path in PRODUCT_FILES:
            src = path.read_text(encoding="utf-8")
            self.assertNotIn("riom_gel", src, msg=str(path))
            self.assertNotIn("alize_riom_case", src, msg=str(path))
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("alize_riom_case"):
                    self.fail(f"{path} importe alize_riom_case")
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "riom_gel":
                    self.fail(f"{path} appelle riom_gel()")


if __name__ == "__main__":
    unittest.main()

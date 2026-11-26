"""Sélection explicite du moteur. L'absence de mode reste le chemin historique."""

from __future__ import annotations

import unittest

from app.services.alize_gel import (
    G10_METHOD_VERSION,
    H9_METHOD_VERSION,
    resolve_gel_mode,
    resolve_simplified_method,
    run_gel_payload,
)


LAYERS = [
    {"materiau": "BBME3", "epaisseur": 5},
    {"materiau": "GNT", "epaisseur": 15},
]
GEL = {"an": 12, "hn_m": 0.52, "qg": 0, "qm": 0, "ir": 115, "sol_a_assumed": True}


def _solved(solver_id: str) -> dict:
    return {
        "status": "calculated",
        "engine_version": "ralab-frost-stefan-1",
        "solver_id": solver_id,
        "implementation_version": "ralab-frost-stefan-1",
        "scenario": "6.2.2" if solver_id.endswith("2019") else "historique_palier_1c",
        "phase_change_model": "enthalpie",
        "ia_c_j": 116.0,
        "temps_j": 16.0,
        "zgel_m": 0.2,
        "is_c_j": 74.0,
        "dt_days": 0.005,
        "dz_fine_m": 0.005,
        "fine_depth_m": 4.0,
        "n_nodes": 20,
        "qualification_status": "etude",
    }


class GelModeTests(unittest.TestCase):
    def test_absence_de_mode_reste_historique(self):
        self.assertEqual(resolve_gel_mode({}), "rejeu_historique")
        self.assertEqual(resolve_simplified_method({}, "rejeu_historique"), G10_METHOD_VERSION)

    def test_mode_2019_selectionne_h9(self):
        self.assertEqual(resolve_gel_mode({"mode_gel": "numerique_2019"}), "numerique_2019")
        self.assertEqual(
            resolve_simplified_method({"mode_gel": "numerique_2019"}, "numerique_2019"),
            H9_METHOD_VERSION,
        )

    def test_calcul_sans_mode_n_appelle_pas_2019(self):
        calls = {"2019": 0, "historique": 0}

        def historique(*_args, **_kwargs):
            calls["historique"] += 1
            return _solved("propagate_frost")

        def chemin_2019(*_args, **_kwargs):
            calls["2019"] += 1
            return _solved("propagate_frost_2019")

        import app.services.frost_normative_2019 as normative
        import app.services.frost_thermal_solver as historique_module

        original_h = historique_module.propagate_frost
        original_n = normative.propagate_frost_2019
        historique_module.propagate_frost = historique
        normative.propagate_frost_2019 = chemin_2019
        try:
            out = run_gel_payload(GEL, LAYERS)
        finally:
            historique_module.propagate_frost = original_h
            normative.propagate_frost_2019 = original_n
        self.assertEqual(calls["historique"], 1)
        self.assertEqual(calls["2019"], 0)
        self.assertEqual(out["results"]["alize_1d"]["solver_id"], "propagate_frost")
        self.assertEqual(out["results"]["moteur"]["methode_simplifiee"], G10_METHOD_VERSION)
        self.assertIn("pas qualifié conforme", out["results"]["alize_1d"]["qualification_limite"])
        self.assertTrue(any("Tableau G.9" in warning for warning in out["warnings"]))
        self.assertFalse(any("D.16" in warning for warning in out["warnings"]))

    def test_calcul_2019_est_explicite(self):
        calls = {"2019": 0}

        def chemin_2019(*_args, **_kwargs):
            calls["2019"] += 1
            return _solved("propagate_frost_2019")

        import app.services.frost_normative_2019 as normative

        original = normative.propagate_frost_2019
        normative.propagate_frost_2019 = chemin_2019
        try:
            out = run_gel_payload({**GEL, "mode_gel": "numerique_2019"}, LAYERS)
        finally:
            normative.propagate_frost_2019 = original
        self.assertEqual(calls["2019"], 1)
        self.assertEqual(out["results"]["alize_1d"]["solver_id"], "propagate_frost_2019")
        self.assertEqual(out["results"]["moteur"]["qualification_status"], "etude")
        self.assertEqual(out["results"]["moteur"]["methode_simplifiee"], H9_METHOD_VERSION)
        self.assertIn("H.9", out["results"]["simplifie"]["methode"])
        self.assertTrue(any("D.16" in warning for warning in out["warnings"]))
        self.assertFalse(any("G.9" in warning for warning in out["warnings"]))

    def test_h9_seul_n_execute_pas_le_solveur(self):
        def interdit(*_args, **_kwargs):
            raise AssertionError("aucun solveur numérique")

        import app.services.frost_normative_2019 as normative
        import app.services.frost_thermal_solver as historique_module

        original_h = historique_module.propagate_frost
        original_n = normative.propagate_frost_2019
        historique_module.propagate_frost = interdit
        normative.propagate_frost_2019 = interdit
        try:
            out = run_gel_payload({**GEL, "mode_gel": "simplifie_h9"}, LAYERS)
        finally:
            historique_module.propagate_frost = original_h
            normative.propagate_frost_2019 = original_n
        self.assertEqual(out["results"]["alize_1d"]["status"], "non_demande")
        self.assertIn("H.9", out["results"]["simplifie"]["methode"])

    def test_qpf_nul_n_utilise_pas_le_critere_relatif(self):
        qng = 12.0 * 0.52 ** 2 / (0.52 + 0.10)
        out = run_gel_payload({**GEL, "qg": 0, "qm": -qng}, LAYERS)
        control = out["results"]["alize_1d"]["qpf_control"]
        self.assertEqual(control["kind"], "qpf_quasi_nul")
        self.assertIsNone(control["relative"])

    def test_precision_qpf_sans_reference_nest_pas_declaree(self):
        from app.services.frost_postprocess import assess_qpf_precision

        bare = assess_qpf_precision()
        self.assertFalse(bare["precision_0_5_pct_demontree"])
        self.assertIsNone(bare["erreur_reference"])
        gap = assess_qpf_precision(coarse=1.0, fine=1.004)
        self.assertFalse(gap["precision_0_5_pct_demontree"])
        self.assertEqual(gap["ecart_discretisation"]["kind"], "relatif")
        self.assertEqual(gap["erreur_numerique_estimee"]["kind"], "non_estimee_par_le_seul_ecart")
        shown = assess_qpf_precision(reference=10.0, candidate=10.04)
        self.assertTrue(shown["precision_0_5_pct_demontree"])

    def test_alerte_sol_a_cite_d16_en_2019_et_g9_en_archive(self):
        from app.services.alize_alerts import build_alize_alerts

        courant = build_alize_alerts(gel={"sol_a_assumed": True, "mode_gel": "numerique_2019"})
        archive = build_alize_alerts(gel={"sol_a_assumed": True, "mode_gel": "rejeu_historique"})
        self.assertIn("D.16", courant[0]["message"])
        self.assertNotIn("G.9", courant[0]["message"])
        self.assertIn("G.9", archive[0]["message"])

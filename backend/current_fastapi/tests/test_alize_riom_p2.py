"""Non-régression — cas de qualification RIOM P2 (voirie lourde).

Les valeurs de référence vérifient le moteur. En cas d'écart, le test échoue :
on n'ajuste pas les formules pour coller aux chiffres.
CAM = 0 n'est pas un cas métier (non testé).
"""

from __future__ import annotations

import unittest

from app.services.alize_gel import compute_qng, infer_thermal_layers, run_gel_payload
from app.services.alize_mecanique import compute_mecanical_strains, fr_load_radius_m, resolve_charge, run_complet_payload
from app.services.alize_reglementaire import compute_eps_z_adm, compute_ne, compute_npl, material_params, resolve_platform_young_e
from app.services.alize_riom_case import (
    RIOM_SENSITIVITY_REF,
    RIOM_TRAFFIC,
    riom_gel,
    riom_layers,
    riom_params,
    riom_platform,
)
from app.services.alize_sensibilite import run_sensibilite_payload
from app.services.alize_validation import validate_alize_inputs


class RiomTrafficTests(unittest.TestCase):
    def test_npl_ne(self):
        npl = compute_npl(
            mja_pl=RIOM_TRAFFIC["mja_pl"],
            croissance_pct=RIOM_TRAFFIC["croissance_pct"],
            duree_ans=RIOM_TRAFFIC["duree_ans"],
        )
        self.assertEqual(npl, 365000.0)
        ne = compute_ne(npl=npl, cam=RIOM_TRAFFIC["cam"])
        self.assertEqual(ne, 365000.0)

    def test_eps_z_adm(self):
        va = compute_eps_z_adm(ne=365000.0)
        self.assertEqual(va["unite"], "µdéf")
        self.assertAlmostEqual(va["valeur_admissible"], 698.8, delta=0.05)
        self.assertEqual(va["details"]["A"], 12000.0)
        self.assertEqual(va["details"]["b"], -0.222)

    def test_cam_absent(self):
        self.assertIsNone(compute_ne(npl=365000.0, cam=None))

    def test_duree_nulle(self):
        self.assertIsNone(compute_npl(mja_pl=50, croissance_pct=0, duree_ans=0))


class RiomMecaniqueTests(unittest.TestCase):
    def test_charge_jumelage(self):
        self.assertAlmostEqual(fr_load_radius_m(), 0.125, places=3)

    def test_ez_eeq_150(self):
        mech = compute_mecanical_strains(
            layers=riom_layers(eeq_mpa=150),
            platform=riom_platform(),
            params=riom_params(),
        )
        # RaLab ≈ 678,07 µdef ; référence ≈ 677,9 µdef ; tolérance ±1 µdef.
        # Ne pas recaler le solveur pour forcer la coïncidence.
        self.assertAlmostEqual(mech["epsZ_calc"], 677.9, delta=1.0)
        self.assertEqual(mech["stack"]["E_mpa"][-1], 30.0)
        self.assertEqual(mech["stack"]["H_mm"], [50.0, 150.0, 520.0])

    def test_ez_eeq_120(self):
        mech = compute_mecanical_strains(
            layers=riom_layers(eeq_mpa=120),
            platform=riom_platform(),
            params=riom_params(),
        )
        self.assertAlmostEqual(mech["epsZ_calc"], 730.6, delta=1.0)

    def test_sensitivity_table(self):
        for eeq, ref in RIOM_SENSITIVITY_REF.items():
            if eeq == 137.4:
                continue
            mech = compute_mecanical_strains(
                layers=riom_layers(eeq_mpa=eeq),
                platform=riom_platform(),
                params=riom_params(),
            )
            self.assertAlmostEqual(mech["epsZ_calc"], ref, delta=1.0, msg=f"Eeq={eeq}")

    def test_bonded_interfaces_no_virtual_layer(self):
        mech = compute_mecanical_strains(
            layers=riom_layers(eeq_mpa=150),
            platform=riom_platform(),
            params=riom_params(),
        )
        self.assertEqual(len(mech["stack"]["H_mm"]), 3)
        self.assertFalse(any("intercalaire mince" in w for w in mech.get("warnings") or []))


class RiomSensibiliteTests(unittest.TestCase):
    def test_seuil_eeq(self):
        va = compute_eps_z_adm(ne=365000.0)["valeur_admissible"]
        out = run_sensibilite_payload(
            layers=riom_layers(eeq_mpa=150),
            platform=riom_platform(),
            params=riom_params(),
            ez_adm=va,
        )
        self.assertTrue(out["ok"])
        eeq_min = out["sensibilite"]["eeq_min"]["Eeq_min_mpa"]
        self.assertIsNotNone(eeq_min)
        self.assertAlmostEqual(eeq_min, 137.4, delta=1.0)


def _gres(out):
    return out.get("results") or {}


class RiomGelTests(unittest.TestCase):
    def test_qng(self):
        qng = compute_qng(an=12.0, hn_m=0.52)
        self.assertAlmostEqual(qng["value"], 5.234, delta=0.002)
        self.assertEqual(qng["unit"], "(°C.j)^0.5")

    def test_gel_payload_qpf_and_ia_not_forced(self):
        out = run_gel_payload(riom_gel(), riom_layers())
        self.assertTrue(out["ok"])
        gel = out["gel"]
        res = _gres(out)
        self.assertNotIn("Qng", gel)
        self.assertAlmostEqual(res["Qng"]["value"], 5.234, delta=0.002)
        self.assertAlmostEqual(res["QPF"]["value"], 5.234, delta=0.002)
        ia_simpl = res["IA_calculee"]["value"]
        # Méthode simplifiée NF ≠ 116,9 (modèle numérique). On documente l'écart, on ne recale pas.
        self.assertNotAlmostEqual(ia_simpl, 116.9, delta=1.0)
        self.assertAlmostEqual(gel["ia_etude"]["value"], 116.9, delta=0.05)
        self.assertIsNone(res.get("conforme"))
        self.assertIsNone(gel.get("methode_conformite_retenue"))
        self.assertEqual(res["verdict_externe"]["avis"], "FAVORABLE")
        self.assertEqual(res["verdict_simplifie_ralab"]["avis"], "DEFAVORABLE")
        self.assertAlmostEqual(res["IA_calculee"]["value"], 57.96, delta=2.0)
        self.assertIn("Écart de méthode", res["ecart_methode"]["message"])
        self.assertIn("pas de GEL CONFORME", res.get("conclusion") or "")

    def test_ia_etude_gt_ir(self):
        out = run_gel_payload(riom_gel())
        res = _gres(out)
        self.assertGreater(res["verdict_externe"]["IA"]["value"], res["IR"]["value"])
        self.assertEqual(res["verdict_externe"]["avis"], "FAVORABLE")

    def test_qg_explicit_zero_no_warning(self):
        out = run_gel_payload(riom_gel(), riom_layers())
        self.assertFalse(any("Qg non renseigné" in w for w in out["warnings"]))
        self.assertFalse(any("Qm non renseigné" in w for w in out["warnings"]))

    def test_thermal_inferred_from_structure(self):
        gel = {k: v for k, v in riom_gel().items() if k != "thermal_layers"}
        with_layers = run_gel_payload(gel, riom_layers())
        without = run_gel_payload(gel, None)
        self.assertTrue(with_layers["ok"])
        ia_layers = _gres(with_layers)["IA_calculee"]["value"]
        it_bare = _gres(without)["simplifie"]["It"]["value"]
        # Sans couches : IS = It ≈ 27,4. Avec BB+GNT G.9 : IA simplifiée ≈ 58.
        self.assertAlmostEqual(it_bare, 27.4, delta=0.2)
        self.assertAlmostEqual(ia_layers, 57.96, delta=2.0)
        self.assertGreater(ia_layers, _gres(without)["IA_calculee"]["value"])
        self.assertTrue(any(l.get("inferred") for l in _gres(with_layers)["thermal_layers"]))
        self.assertNotIn("thermal_layers", with_layers["gel"])
        self.assertTrue(any("Tableau G.9" in w for w in with_layers["warnings"]))


class RiomValidationTests(unittest.TestCase):
    def test_epaisseur_negative(self):
        layers = riom_layers()
        layers[1]["epaisseur"] = -15
        errors = validate_alize_inputs(layers=layers, traffic=RIOM_TRAFFIC, platform=riom_platform())
        self.assertTrue(any("négative" in e for e in errors))

    def test_module_nul(self):
        layers = riom_layers()
        layers[2]["module"] = 0
        errors = validate_alize_inputs(layers=layers, traffic=RIOM_TRAFFIC)
        self.assertTrue(any("nul" in e for e in errors))

    def test_module_manquant(self):
        layers = riom_layers()
        layers[2]["module"] = None
        errors = validate_alize_inputs(layers=layers, traffic=RIOM_TRAFFIC)
        self.assertTrue(any("manquant" in e for e in errors))

    def test_duree_nulle_input(self):
        errors = validate_alize_inputs(layers=riom_layers(), traffic={**RIOM_TRAFFIC, "duree_ans": 0})
        self.assertTrue(any("Durée" in e for e in errors))

    def test_cam_absent(self):
        traffic = {**RIOM_TRAFFIC, "cam": None}
        errors = validate_alize_inputs(layers=riom_layers(), traffic=traffic)
        self.assertTrue(any("CAM absent" in e for e in errors))

    def test_unite_inconnue(self):
        layers = riom_layers()
        layers[0]["unite"] = "pouce"
        errors = validate_alize_inputs(layers=layers, traffic=RIOM_TRAFFIC)
        self.assertTrue(any("Unité" in e for e in errors))

    def test_complet_rejects_missing_module(self):
        layers = riom_layers()
        layers[2]["module"] = None
        params = riom_params()
        params["sensibilite"] = {**params["sensibilite"], "eeq_retenu_mpa": None}
        out = run_complet_payload(
            traffic=RIOM_TRAFFIC,
            platform=riom_platform(),
            params=params,
            layers=layers,
            gel=riom_gel(),
        )
        self.assertFalse(out["ok"])


class RiomCompletTests(unittest.TestCase):
    def test_complet_riom_150(self):
        out = run_complet_payload(
            traffic=RIOM_TRAFFIC,
            platform=riom_platform(),
            params=riom_params(),
            layers=riom_layers(eeq_mpa=150),
            gel=riom_gel(),
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        self.assertEqual(out["traffic"]["npl_calcule"], 365000)
        self.assertEqual(out["traffic"]["ne_calcule"], 365000)
        self.assertAlmostEqual(out["results"]["epsZ_adm"], 698.8, delta=0.05)
        self.assertAlmostEqual(out["results"]["epsZ_calc"], 677.9, delta=1.0)
        self.assertLess(out["results"]["taux_ez_pct"], 100)
        self.assertIn("sensibilite", out["results"])
        self.assertAlmostEqual(out["results"]["gel"]["Qng"]["value"], 5.234, delta=0.002)
        self.assertNotIn("Qng", out["gel"])
        self.assertAlmostEqual(out["params"]["input_snapshot"]["gel"]["an"], 12)
        self.assertAlmostEqual(out["params"]["input_snapshot"]["gel"]["hn_m"], 0.52)
        codes = {a["code"] for a in out["results"].get("alerts") or []}
        self.assertIn("machefer_eeq_unmeasured", codes)
        self.assertIn("an_hypothesis", codes)

    def test_complet_applies_eeq_retenu(self):
        out = run_complet_payload(
            traffic=RIOM_TRAFFIC,
            platform=riom_platform(),
            params=riom_params(),
            layers=riom_layers(eeq_mpa=200),
            gel=riom_gel(),
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        self.assertAlmostEqual(out["results"]["epsZ_calc"], 677.9, delta=1.0)


class HardcodeRefusalTests(unittest.TestCase):
    def test_platform_without_e_raises(self):
        with self.assertRaises(ValueError) as ctx:
            resolve_platform_young_e({})
        self.assertIn("50", str(ctx.exception))

    def test_ev2_alone_does_not_auto_double(self):
        with self.assertRaises(ValueError) as ctx:
            resolve_platform_young_e({"ev2": 30, "module_source": "auto"})
        self.assertIn("2×EV2", str(ctx.exception))

    def test_from_ev2_explicit_ok(self):
        out = resolve_platform_young_e({"ev2": 30, "module_source": "from_ev2"})
        self.assertAlmostEqual(out["E"], 60.0)

    def test_autre_charge_no_fr_fallback(self):
        with self.assertRaises(ValueError) as ctx:
            resolve_charge({"charge_type": "autre_jumelage"})
        self.assertIn("0,662", str(ctx.exception))

    def test_jumelage_fr_uses_nf(self):
        charge = resolve_charge({"charge_type": "jumelage_fr"})
        self.assertEqual(charge["pression_mpa"], 0.662)
        self.assertEqual(charge["origin"], "NF P98-086 jumelage FR")

    def test_unknown_material_no_e10_7000(self):
        conf = material_params("XYZ_inconnu", {})
        self.assertFalse(conf.get("_fatigue_complete"))
        self.assertIsNone(conf.get("e10"))
        self.assertIsNone(conf.get("e_theta"))
        self.assertNotEqual(conf.get("e10"), 7000)

    def test_unknown_thermal_not_bb_default(self):
        layers = [
            {"materiau": "Grave lateritique", "famille": "GNT/Sols", "epaisseur": 20},
            {"materiau": "Mâchefer 0/40", "epaisseur": 52},
        ]
        thermal = infer_thermal_layers(layers)
        unknown = [l for l in thermal if l.get("g9_unknown")]
        self.assertTrue(unknown)
        self.assertIsNone(unknown[0].get("rho_d"))


class NormativeHardeningTests(unittest.TestCase):
    def test_a_arase_not_replaced_by_pf2qs(self):
        out = resolve_platform_young_e({
            "arase": {"module": 30, "module_source": "explicit"},
            "module_pf": 30,
            "module_source": "explicit",
            "plateforme": {"classe_visee": "PF2qs", "ev2_objectif": 80},
            "classe_visee": "PF2qs",
        })
        self.assertAlmostEqual(out["E"], 30.0)
        self.assertFalse(out.get("used_catalogue"))
        self.assertEqual(out.get("classe_visee"), "PF2qs")
        self.assertTrue(any("80" in w for w in out.get("warnings") or []))

    def test_b_pf2_catalogue_accepted(self):
        out = resolve_platform_young_e({"classe": "PF2", "module_source": "catalogue_accepte"})
        self.assertAlmostEqual(out["E"], 50.0)
        self.assertTrue(out.get("used_catalogue"))
        self.assertIn("catalogue", out.get("origin") or "")

    def test_c_machefer_no_auto_gnt_f1(self):
        from app.services.alize_granular import build_granular_sublayers, is_gnt_family, is_machefer_layer

        mac = {"materiau": "Mâchefer 0/40", "famille": "GNT/Sols", "epaisseur": 52, "module": 150}
        self.assertTrue(is_machefer_layer(mac))
        self.assertFalse(is_gnt_family(mac))
        built = build_granular_sublayers(
            epaisseur_cm=52, e_support=30, material_family="MACHEFER", materiau="Mâchefer 0/40"
        )
        self.assertFalse(built.get("applied"))
        self.assertIsNone(built.get("normative_model"))
        self.assertTrue(any("mâchefer" in w.lower() or "machefer" in w.lower() for w in built.get("warnings") or []))
        incomplete = build_granular_sublayers(
            epaisseur_cm=52,
            e_support=30,
            material_family="MACHEFER",
            materiau="Mâchefer 0/40",
            assimilation={"accepted": True, "normative_model": "GNT_F1"},
        )
        self.assertFalse(incomplete.get("applied"))
        justified = build_granular_sublayers(
            epaisseur_cm=52,
            e_support=30,
            material_family="MACHEFER",
            materiau="Mâchefer 0/40",
            assimilation={
                "accepted": True,
                "normative_model": "GNT_F1",
                "justification": "Planche d'essai — module assimilé au modèle GNT F.1",
                "source": "Note interne RIOM",
                "status": "justified_assimilation",
            },
        )
        self.assertTrue(justified.get("applied"))
        self.assertEqual(justified.get("normative_model"), "GNT_F1")

    def test_d_gnt_sublayers_f1(self):
        from app.services.alize_granular import build_granular_sublayers

        built = build_granular_sublayers(
            epaisseur_cm=40, e_support=50, k=3, emax=360, material_family="GNT", materiau="GNT 0/31,5"
        )
        self.assertTrue(built.get("applied"))
        subs = built["sublayers"]
        self.assertEqual(len(subs), 2)
        self.assertAlmostEqual(subs[-1]["epaisseur_cm"], 25)
        self.assertAlmostEqual(subs[-1]["module"]["value"], 150.0)
        self.assertAlmostEqual(subs[0]["module"]["value"], 360.0)

    def test_e_legacy_90_270_kept(self):
        from app.services.alize_granular import detect_legacy_granular_machefer

        layers = [
            {"materiau": "Mâchefer", "epaisseur": 15, "module": 270},
            {"materiau": "Mâchefer", "epaisseur": 25, "module": 90},
        ]
        legacy = detect_legacy_granular_machefer(layers)
        self.assertIsNotNone(legacy)
        self.assertEqual(legacy["model_status"], "legacy")
        self.assertEqual(len(legacy["layers"]), 2)

    def test_f_eeq_homogene_riom_unchanged(self):
        mech = compute_mecanical_strains(
            layers=riom_layers(eeq_mpa=150),
            platform=riom_platform(),
            params=riom_params(),
        )
        self.assertAlmostEqual(mech["epsZ_calc"], 677.9, delta=1.0)
        self.assertEqual(mech["stack"]["H_mm"], [50.0, 150.0, 520.0])
        self.assertEqual(mech["stack"]["E_mpa"][-1], 30.0)

    def test_g_unknown_material_no_invented_fatigue(self):
        from app.services.alize_reglementaire import compute_eps_t_adm

        conf = material_params("XYZ_inconnu", {"module": 5000})
        self.assertFalse(conf.get("_fatigue_complete"))
        with self.assertRaises(ValueError) as ctx:
            compute_eps_t_adm(
                ne=365000, materiau="XYZ_inconnu", layer={"module": 5000, "epaisseur": 10},
                risque_pct=5, platform_classe="PF2",
            )
        self.assertIn("NON CALCULABLE", str(ctx.exception))

    def test_h_bbme_roulement_no_fatigue(self):
        from app.services.alize_reglementaire import run_reglementaire_payload

        out = run_reglementaire_payload(
            traffic=RIOM_TRAFFIC,
            platform=riom_platform(),
            params=riom_params(),
            layers=riom_layers(eeq_mpa=150),
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        crits = [c["critere"] for c in out["criteria"]]
        self.assertNotIn("fatigue_epsilonT", crits)
        self.assertTrue(any("roulement" in w.lower() or "εt" in w.lower() or "et " in w.lower() for w in out["warnings"]))

    def test_i_gb_assise_fatigue_activable(self):
        from app.services.alize_reglementaire import fatigue_role_applies, run_reglementaire_payload

        layer = {
            "materiau": "GB3",
            "famille": "bitumineux",
            "fonction": "Assise",
            "fonction_structurale": "assise",
            "epaisseur": 12,
            "module": 9000,
            "assise": True,
        }
        self.assertTrue(fatigue_role_applies(layer))
        out = run_reglementaire_payload(
            traffic=RIOM_TRAFFIC,
            platform={
                "classe": "PF2",
                "module_source": "catalogue_accepte",
                "plateforme": {"classe_plateforme": "PF2"},
            },
            params={
                **riom_params(),
                "materiaux": {
                    "GB3": {"eps6": 100, "b": -0.2, "kc": 1.3, "sn": 0.30, "e10": 9000, "e_theta": 9000},
                },
            },
            layers=[layer, {"materiau": "Arase", "famille": "arase", "fonction": "Arase", "module": 50}],
        )
        self.assertTrue(out["ok"], out.get("warnings"))
        self.assertTrue(any(c["critere"] == "fatigue_epsilonT" for c in out["criteria"]))

    def test_j_an_absent_no_auto_12(self):
        gel = {k: v for k, v in riom_gel().items() if k != "an"}
        out = run_gel_payload(gel, riom_layers())
        self.assertFalse(out["ok"])
        self.assertTrue(any("An" in w for w in out["warnings"]))

    def test_k_qg_absent_is_none(self):
        gel = {k: v for k, v in riom_gel().items() if k != "qg"}
        out = run_gel_payload(gel, riom_layers())
        self.assertTrue(out["ok"])
        self.assertIsNone(_gres(out)["Qg"])
        self.assertTrue(any("Qg inconnu" in w for w in out["warnings"]))

    def test_l_qg_explicit_zero(self):
        out = run_gel_payload(riom_gel(), riom_layers())
        self.assertEqual(_gres(out)["Qg"]["value"], 0)
        self.assertFalse(any("Qg inconnu" in w for w in out["warnings"]))

    def test_m_no_auto_sol_a(self):
        thermal = infer_thermal_layers(riom_layers())
        self.assertFalse(any(l.get("assumed_sol_a") or "sol a" in str(l.get("materiau") or "").lower() for l in thermal))

    def test_n_sol_a_opt_in(self):
        gel = {k: v for k, v in riom_gel().items() if k != "thermal_layers"}
        gel["sol_a_assumed"] = True
        out = run_gel_payload(gel, riom_layers())
        self.assertTrue(any(l.get("assumed_sol_a") for l in _gres(out)["thermal_layers"]))
        self.assertTrue(any("Sol A" in w for w in out["warnings"]))

    def test_o_ia_etude_not_ralab_calculated(self):
        out = run_gel_payload(riom_gel(), riom_layers())
        ia_etude = out["gel"]["ia_etude"]
        self.assertAlmostEqual(ia_etude["value"], 116.9, delta=0.05)
        self.assertNotEqual(ia_etude.get("source_type"), "calculated")
        self.assertIn(ia_etude.get("source_type"), {"document", "external_calculation"})

    def test_p_ia_simplifiee_calculated(self):
        out = run_gel_payload(riom_gel(), riom_layers())
        ia = _gres(out)["IA_simplifiee"]
        self.assertEqual(ia.get("source_type"), "calculated")
        self.assertEqual(ia.get("calculated_by"), "RaLab")
        self.assertNotEqual(ia.get("source_type"), "calculated_by_ralab")
        self.assertAlmostEqual(ia["value"], 57.96, delta=2.0)
        self.assertNotAlmostEqual(ia["value"], 116.9, delta=1.0)
        self.assertIn("NF P98-086", _gres(out)["simplifie"]["methode"])
        self.assertEqual(_gres(out)["verdict_simplifie_ralab"].get("source_type"), "calculated")
        self.assertEqual(_gres(out)["verdict_simplifie_ralab"].get("calculated_by"), "RaLab")

    def test_ks_d2_from_e_without_baptizing_pf(self):
        from app.services.alize_reglementaire import ks_for_platform

        info = ks_for_platform(module_plateforme_calcul=30)
        self.assertAlmostEqual(info["ks"], 1.0 / 1.2)
        self.assertIn("E < 50", info["ks_rule"])
        self.assertIn("module_plateforme_calcul", info["ks_input"])
        self.assertEqual(info["ks_status"], "verified_against_NF_P98_086_2019_C2")
        self.assertIn("2019", info["ks_source"])
        self.assertEqual(info["ks_table"], "C.2")

    def test_ks_named_class_pf2qs(self):
        from app.services.alize_reglementaire import ks_for_platform

        info = ks_for_platform(classe_plateforme="PF2qs", module_plateforme_calcul=30)
        self.assertAlmostEqual(info["ks"], 1.0 / 1.065)
        self.assertIn("classe", info["ks_rule"])

    def test_ks_riom_not_from_arase_or_visee(self):
        from app.services.alize_reglementaire import run_reglementaire_payload

        out = run_reglementaire_payload(
            traffic=RIOM_TRAFFIC,
            platform=riom_platform(),
            params=riom_params(),
            layers=riom_layers(eeq_mpa=150),
        )
        ks = (out.get("params") or {}).get("ks") or {}
        self.assertIsNone(ks.get("ks"))
        self.assertIsNone(out["params"].get("module_plateforme_calcul"))
        self.assertEqual(out["params"].get("platform_classe_visee"), "PF2qs")
        self.assertIsNone(out["params"].get("classe_plateforme"))
        self.assertNotIn("E=30", str(ks.get("ks_input") or ""))
        mac = next(l for l in riom_layers() if str(l.get("material_family") or l.get("famille") or "").upper() == "MACHEFER")
        self.assertEqual(mac.get("material_family"), "MACHEFER")
        self.assertIsNone(mac.get("normative_model"))
        pf = riom_platform()
        self.assertEqual(pf["arase"]["E"], 30)
        self.assertEqual(pf["couche_de_forme"]["epaisseur_cm"], 52)
        self.assertEqual(pf["plateforme"]["tete_plateforme"], "sommet mâchefer")
        self.assertIsNone(pf["plateforme"]["classe_plateforme"])
        self.assertIsNone(pf["plateforme"]["module_plateforme_calcul"])
        self.assertIsNone(pf["plateforme"]["EV2_plateforme_mesure"])
        self.assertEqual(pf["plateforme"]["classe_plateforme_visee"], "PF2qs")
        self.assertEqual(pf["plateforme"]["EV2_objectif"], 80)
        self.assertNotIn("module_pf", pf)
        self.assertNotIn("classe_visee", pf)
        self.assertNotIn("ev2_objectif", pf)
        self.assertNotIn("classe_visee", pf["plateforme"])
        self.assertNotIn("ev2_objectif", pf["plateforme"])

    def test_visee_does_not_create_calcul_representation(self):
        from app.services.alize_reglementaire import extract_platform_levels, run_reglementaire_payload

        levels = extract_platform_levels(riom_platform())
        self.assertEqual(levels["classe_plateforme_visee"], "PF2qs")
        self.assertIsNone(levels["classe_plateforme"])
        self.assertIsNone(levels["module_plateforme_calcul"])
        out = run_reglementaire_payload(
            traffic=RIOM_TRAFFIC,
            platform=riom_platform(),
            params=riom_params(),
            layers=riom_layers(eeq_mpa=150),
        )
        self.assertIsNone(out["params"].get("classe_plateforme"))
        self.assertIsNone(out["params"].get("module_plateforme_calcul"))
        self.assertIsNone((out["params"].get("ks") or {}).get("ks"))

    def test_gel_methode_sans_justification_pas_de_verdict_global(self):
        gel = dict(riom_gel())
        gel["methode_conformite_retenue"] = "externe"
        gel["methode_conformite_justification"] = ""
        out = run_gel_payload(gel, riom_layers())
        self.assertIsNone(_gres(out).get("conforme"))
        self.assertTrue(any("justification" in w.lower() for w in out["warnings"]))

    def test_gel_methode_justifiee_autorise_verdict_global(self):
        gel = dict(riom_gel())
        gel["methode_conformite_retenue"] = "externe"
        gel["methode_conformite_justification"] = "Modèle thermique numérique retenu par l'étude RIOM."
        out = run_gel_payload(gel, riom_layers())
        self.assertTrue(_gres(out).get("conforme"))
        self.assertEqual(out["gel"].get("methode_conformite_retenue"), "externe")


if __name__ == "__main__":
    unittest.main()

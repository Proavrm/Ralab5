"""Un dossier fictif doit se calculer sans Kalmar et sans preset."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.models.calculs import AlizeLayerSchema, AlizePayloadUpdateSchema, CalculationCreateSchema
from app.repositories.calculs_repository import CalculsRepository
from app.services.alize_special_load import compute_special_load_strains, run_special_matrix_payload
from app.services import alize_special_load as engine
from app.services import alize_special_load_presets as presets

POINT = {
    "x_min": 0.0, "x_max": 0.0, "y_min": 0.0, "y_max": 0.0,
    "step_x": 1.0, "step_y": 1.0,
}


def _wheel(index, x_m, y_m, force_kn, pressure_mpa):
    return {
        "id": f"T{index}",
        "x_m": x_m,
        "y_m": y_m,
        "force_kn": force_kn,
        "pressure_mpa": pressure_mpa,
    }


def _layer(ordre, name, thickness, modulus, family, role):
    layer = {
        "ordre": ordre,
        "materiau": name,
        "famille": family,
        "fonction": role,
        "epaisseur": thickness,
        "unite": "cm",
        "module": modulus,
        "poisson": 0.35,
        "interface_inf": "collé",
    }
    if family == "GNT":
        layer["meta"] = {"module_statut": "hypothese"}
    return layer


def _platform(modulus=100.0):
    return {
        "support_designation": "Support saisi",
        "module_source": "explicit",
        "poisson": 0.35,
        "arase": {"E": modulus, "module": modulus, "module_source": "explicit"},
        "plateforme": {"type_support": "autre", "module_plateforme_calcul": modulus},
    }


def _vehicle_a():
    layers = [
        _layer(1, "TEST BITUME A", 7, 9000, "bitumineux", "Roulement"),
        _layer(2, "TEST BITUME B", 11, 13000, "bitumineux", "Assise"),
        _layer(3, "TEST GRANULAIRE", 15, 180, "GNT", "Réglage"),
    ]
    wheels = [
        _wheel(1, -1.0, 0.0, 100, 0.8),
        _wheel(2, 0.0, 1.5, 150, 0.9),
        _wheel(3, 1.2, 3.0, 80, 0.7),
    ]
    grid = {
        "x_min": -1.0, "x_max": 1.2, "y_min": 0.0, "y_max": 3.0,
        "step_x": 2.2, "step_y": 3.0,
    }
    return layers, wheels, grid


class NewDossierTests(unittest.TestCase):
    def test_fictional_vehicle_without_preset(self):
        source = Path(engine.__file__).read_text(encoding="utf-8")
        self.assertNotIn("kalmar", source.lower())
        self.assertNotIn("loire", source.lower())
        self.assertNotIn("15808", source)
        layers, wheels, grid = _vehicle_a()
        out = compute_special_load_strains(
            layers=layers,
            platform=_platform(),
            wheels=wheels,
            grid=grid,
            refine=False,
        )
        self.assertTrue(out["ok"])
        self.assertEqual(out["n_wheels"], 3)
        self.assertEqual(out["stack"]["n_couches_finies"], 3)
        self.assertEqual(out["stack"]["H_mm"][:3], [70.0, 110.0, 150.0])
        self.assertEqual(out["stack"]["materiaux"][:3], ["TEST BITUME A", "TEST BITUME B", "TEST GRANULAIRE"])
        self.assertEqual(out["stack"]["E_mpa"][:4], [9000.0, 13000.0, 180.0, 100.0])
        self.assertFalse(out["reglementaire"])
        self.assertGreater(out["eps_t"]["udef"], 0)
        self.assertGreater(out["eps_z"]["udef"], 0)
        print(
            "DOSSIER_FICTIF",
            "eps_t", out["eps_t"]["udef"], "x", out["eps_t"]["x_m"], "y", out["eps_t"]["y_m"],
            "eps_z", out["eps_z"]["udef"], "xz", out["eps_z"]["x_m"], "yz", out["eps_z"]["y_m"],
            "roues", out["n_wheels"], "H", out["stack"]["H_mm"],
        )

    def test_engine_ignores_presets(self):
        def _boom():
            raise AssertionError("le moteur ne doit pas lire les presets")
        original = presets.kalmar_cases
        presets.kalmar_cases = _boom
        try:
            layers, wheels, _grid = _vehicle_a()
            out = compute_special_load_strains(
                layers=layers[:1],
                platform=_platform(),
                wheels=wheels[:1],
                grid=POINT,
            )
            self.assertEqual(out["n_wheels"], 1)
        finally:
            presets.kalmar_cases = original


class WheelCountTests(unittest.TestCase):
    def test_one_to_eight_wheels(self):
        layers = [_layer(1, "TEST BITUME A", 8, 10000, "bitumineux", "Assise")]
        for count in (1, 2, 3, 4, 6, 8):
            wheels = [_wheel(i + 1, i * 0.4, (i % 3) * 0.5, 50 + i, 0.6) for i in range(count)]
            out = compute_special_load_strains(
                layers=layers, platform=_platform(), wheels=wheels, grid=POINT,
            )
            self.assertEqual(out["n_wheels"], count, count)
            self.assertGreater(out["eps_t"]["udef"], 0)


class StructureCountTests(unittest.TestCase):
    def test_two_to_five_layers_stay_distinct(self):
        names = ["TEST BITUME A", "TEST BITUME B", "TEST BITUME C", "TEST BITUME D", "TEST GRANULAIRE"]
        families = ["bitumineux", "bitumineux", "bitumineux", "bitumineux", "GNT"]
        wheel = [_wheel(1, 0, 0, 90, 0.8)]
        for count in (2, 3, 4, 5):
            layers = [
                _layer(i + 1, names[i], 4 + i, 2000 + 1000 * i, families[i], "Assise")
                for i in range(count)
            ]
            out = compute_special_load_strains(
                layers=layers, platform=_platform(80), wheels=wheel, grid=POINT,
            )
            self.assertEqual(out["stack"]["n_couches_finies"], count)
            self.assertEqual(len(out["stack"]["H_mm"]), count)
            self.assertEqual(len(set(out["stack"]["H_mm"])), count)


class GenericMatrixTests(unittest.TestCase):
    def test_unequal_thickness_variants(self):
        layers = [
            _layer(1, "TEST BITUME A", 10, 9000, "bitumineux", "Roulement"),
            _layer(2, "TEST BITUME B", 10, 12000, "bitumineux", "Assise"),
        ]
        params = {
            "charge_type": "charge_speciale",
            "special_load": {"wheels": [_wheel(1, 0, 0, 80, 0.7)]},
            "special_grid": POINT,
        }
        out = run_special_matrix_payload(
            layers=layers,
            platform=_platform(),
            params=params,
            variants=[[6, 14], [7, 13], [8, 12]],
        )
        self.assertEqual([row["epaisseurs_cm"] for row in out["rows"]], [[6, 14], [7, 13], [8, 12]])
        self.assertEqual(out["rows"][0]["H_mm"][:2], [60.0, 140.0])
        self.assertEqual(out["rows"][2]["n_couches_finies"], 2)


class PersistenceTests(unittest.TestCase):
    def test_save_reload_recalculate(self):
        layers, wheels, grid = _vehicle_a()
        params = {
            "charge_type": "charge_speciale",
            "special_load": {
                "scenario_label": "TEST VEHICLE A",
                "wheels": wheels,
                "commentaire": "engin fictif",
            },
            "special_grid": grid,
        }
        platform = _platform()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            db = Path(folder) / "genericite.db"
            repo = CalculsRepository(db)
            with repo._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO affaires_rst (reference, client, chantier, date_ouverture)
                    VALUES ('2026-RA-TEST', 'Client test', 'Chantier test', '2026-01-01')
                    """
                )
                affaire_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
                conn.execute(
                    """
                    INSERT INTO demandes (
                        reference, annee, labo_code, numero, affaire_rst_id, date_reception
                    ) VALUES ('2026-SP-DTEST', 2026, 'SP', 1, ?, '2026-01-01')
                    """,
                    (affaire_id,),
                )
                demande_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
            created = repo.create(CalculationCreateSchema(
                type_calcul="alize",
                nom_calcul="TEST VEHICLE A",
                demande_id=demande_id,
            ))
            repo.update_alize(
                created.id,
                AlizePayloadUpdateSchema(
                    layers=[AlizeLayerSchema(**layer) for layer in layers],
                    platform=platform,
                    params=params,
                ),
                user_name="test",
            )
            first = repo.run_special_load(created.id, user_name="test")
            stored = first.alize["results"]["special_load"]
            reloaded = CalculsRepository(db).get(created.id)
            self.assertEqual(reloaded.alize["params"]["special_load"]["wheels"], wheels)
            self.assertEqual(reloaded.alize["params"]["special_grid"], grid)
            self.assertEqual(reloaded.alize["layers"][0]["materiau"], "TEST BITUME A")
            self.assertEqual(reloaded.alize["layers"][2]["module"], 180)
            self.assertEqual(reloaded.alize["platform"]["poisson"], 0.35)
            second = CalculsRepository(db).run_special_load(created.id, user_name="test")
            again = second.alize["results"]["special_load"]
            self.assertEqual(again["eps_t"]["udef"], stored["eps_t"]["udef"])
            self.assertEqual(again["eps_z"]["udef"], stored["eps_z"]["udef"])
            self.assertEqual(again["eps_t"]["x_m"], stored["eps_t"]["x_m"])
            self.assertEqual(again["eps_t"]["y_m"], stored["eps_t"]["y_m"])
            blob = json.dumps(reloaded.alize["params"])
            self.assertIn("TEST VEHICLE A", blob)
            self.assertNotIn("Kalmar", blob)

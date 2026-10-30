"""Le calcul porte la demande choisie et l'affaire de cette demande."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.models.calculs import CalculationCreateSchema, CalculationUpdateSchema
from app.repositories.calculs_repository import CalculsRepository, _strip_calcul_id


def _seed(conn, *, affaire_ref: str, demande_ref: str) -> tuple[int, int]:
    conn.execute(
        """
        INSERT INTO affaires_rst (reference, client, chantier, date_ouverture)
        VALUES (?, 'Client', 'Chantier', '2026-01-01')
        """,
        (affaire_ref,),
    )
    affaire_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    conn.execute(
        """
        INSERT INTO demandes (
            reference, annee, labo_code, numero, affaire_rst_id, date_reception
        ) VALUES (?, 2026, 'SP', 1, ?, '2026-01-01')
        """,
        (demande_ref, affaire_id),
    )
    demande_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    return affaire_id, demande_id


class CalculDemandeAffaireTests(unittest.TestCase):
    def test_create_without_demande_is_refused(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            repo = CalculsRepository(Path(folder) / "liens.db")
            with self.assertRaises(ValueError):
                repo.create(CalculationCreateSchema(type_calcul="alize", nom_calcul="sans demande"))

    def test_create_writes_the_demande_affaire(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            repo = CalculsRepository(Path(folder) / "liens.db")
            with repo._connect() as conn:
                affaire_a, demande_a = _seed(conn, affaire_ref="2026-RA-A", demande_ref="2026-SP-DA")
                affaire_b, _demande_b = _seed(conn, affaire_ref="2026-RA-B", demande_ref="2026-SP-DB")
            created = repo.create(CalculationCreateSchema(
                type_calcul="alize",
                nom_calcul="lié",
                demande_id=demande_a,
                affaire_rst_id=affaire_b,
            ))
            self.assertEqual(created.demande_id, demande_a)
            self.assertEqual(created.affaire_rst_id, affaire_a)
            self.assertEqual(created.affaire_ref, "2026-RA-A")

    def test_update_keeps_the_affaire_of_the_demande(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            repo = CalculsRepository(Path(folder) / "liens.db")
            with repo._connect() as conn:
                affaire_a, demande_a = _seed(conn, affaire_ref="2026-RA-A", demande_ref="2026-SP-DA")
                affaire_b, demande_b = _seed(conn, affaire_ref="2026-RA-B", demande_ref="2026-SP-DB")
            created = repo.create(CalculationCreateSchema(
                type_calcul="alize",
                nom_calcul="lié",
                demande_id=demande_a,
            ))
            cleared = repo.update(
                created.id,
                CalculationUpdateSchema(affaire_rst_id=None, nom_calcul="toujours lié"),
            )
            self.assertEqual(cleared.affaire_rst_id, affaire_a)
            self.assertEqual(cleared.demande_id, demande_a)
            moved = repo.update(
                created.id,
                CalculationUpdateSchema(demande_id=demande_b, affaire_rst_id=affaire_a),
            )
            self.assertEqual(moved.demande_id, demande_b)
            self.assertEqual(moved.affaire_rst_id, affaire_b)
            self.assertNotEqual(moved.affaire_rst_id, affaire_a)

    def test_delete_removes_the_calculation_and_its_number_from_the_avis(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            repo = CalculsRepository(Path(folder) / "liens.db")
            with repo._connect() as conn:
                _affaire_id, demande_id = _seed(conn, affaire_ref="2026-RA-A", demande_ref="2026-SP-DA")
            created = repo.create(CalculationCreateSchema(
                type_calcul="alize",
                nom_calcul="à supprimer",
                demande_id=demande_id,
            ))
            with repo._connect() as conn:
                conn.execute(
                    "INSERT INTO avis_templates (code, label) VALUES ('AV-TEST', 'Avis test')"
                )
                template_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
                conn.execute(
                    """
                    INSERT INTO avis_instances (
                        demande_id, template_id, reference,
                        linked_calcul_ids_json, contents_json
                    ) VALUES (?, ?, 'AV-1', ?, ?)
                    """,
                    (
                        demande_id,
                        template_id,
                        json.dumps([created.id, 999]),
                        json.dumps({
                            "section": {
                                "fiches": {"content": {"calcul_ids": [created.id, 7]}},
                            },
                        }),
                    ),
                )
            self.assertTrue(repo.delete(created.id))
            self.assertIsNone(repo.get(created.id))
            self.assertFalse(repo.delete(created.id))
            with repo._connect() as conn:
                row = conn.execute(
                    "SELECT linked_calcul_ids_json, contents_json FROM avis_instances"
                ).fetchone()
            self.assertEqual(json.loads(row["linked_calcul_ids_json"]), [999])
            contents = json.loads(row["contents_json"])
            self.assertEqual(contents["section"]["fiches"]["content"]["calcul_ids"], [7])
            node = {"calcul_ids": ["12", 12]}
            self.assertTrue(_strip_calcul_id(node, 12))
            self.assertEqual(node["calcul_ids"], [])

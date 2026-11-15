"""Le calcul porte la demande choisie et l'affaire de cette demande."""

from __future__ import annotations

import json

from app.core.domain_connection import open_domain, use_bound_connection
from app.models.calculs import CalculationCreateSchema, CalculationUpdateSchema
from app.repositories.calculs_repository import CalculsRepository, _strip_calcul_id


def _postgres(monkeypatch):
    from tests.postgres_isolation import activate_disposable_postgres

    activate_disposable_postgres(monkeypatch)


def _seed(conn, *, affaire_ref: str, demande_ref: str) -> tuple[int, int]:
    conn.execute(
        """
        INSERT INTO affaires_rst (reference, client, chantier, date_ouverture)
        VALUES (?, 'Client', 'Chantier', '2026-01-01')
        """,
        (affaire_ref,),
    )
    affaire_id = int(conn.execute("SELECT lastval()").fetchone()[0])
    conn.execute(
        """
        INSERT INTO demandes (
            reference, annee, labo_code, numero, affaire_rst_id, date_reception
        ) VALUES (?, 2026, 'SP', 1, ?, '2026-01-01')
        """,
        (demande_ref, affaire_id),
    )
    demande_id = int(conn.execute("SELECT lastval()").fetchone()[0])
    return affaire_id, demande_id


def test_create_without_demande_is_refused(monkeypatch):
    _postgres(monkeypatch)
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            repo = CalculsRepository()
            try:
                repo.create(CalculationCreateSchema(type_calcul="alize", nom_calcul="sans demande"))
            except ValueError:
                return
            raise AssertionError("expected ValueError")
    finally:
        core.close()


def test_create_writes_the_demande_affaire(monkeypatch):
    _postgres(monkeypatch)
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            repo = CalculsRepository()
            affaire_a, demande_a = _seed(core, affaire_ref="2026-RA-ZZCA", demande_ref="2026-SP-ZZDA")
            affaire_b, _demande_b = _seed(core, affaire_ref="2026-RA-ZZCB", demande_ref="2026-SP-ZZDB")
            created = repo.create(CalculationCreateSchema(
                type_calcul="alize",
                nom_calcul="lié",
                demande_id=demande_a,
                affaire_rst_id=affaire_b,
            ))
            assert created.demande_id == demande_a
            assert created.affaire_rst_id == affaire_a
            assert created.affaire_ref == "2026-RA-ZZCA"
    finally:
        core.close()


def test_update_keeps_the_affaire_of_the_demande(monkeypatch):
    _postgres(monkeypatch)
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            repo = CalculsRepository()
            affaire_a, demande_a = _seed(core, affaire_ref="2026-RA-ZZUA", demande_ref="2026-SP-ZZUA")
            affaire_b, demande_b = _seed(core, affaire_ref="2026-RA-ZZUB", demande_ref="2026-SP-ZZUB")
            created = repo.create(CalculationCreateSchema(
                type_calcul="alize",
                nom_calcul="lié",
                demande_id=demande_a,
            ))
            cleared = repo.update(
                created.id,
                CalculationUpdateSchema(affaire_rst_id=None, nom_calcul="toujours lié"),
            )
            assert cleared.affaire_rst_id == affaire_a
            assert cleared.demande_id == demande_a
            moved = repo.update(
                created.id,
                CalculationUpdateSchema(demande_id=demande_b, affaire_rst_id=affaire_a),
            )
            assert moved.demande_id == demande_b
            assert moved.affaire_rst_id == affaire_b
            assert moved.affaire_rst_id != affaire_a
    finally:
        core.close()


def test_delete_removes_the_calculation_and_its_number_from_the_avis(monkeypatch):
    _postgres(monkeypatch)
    core = open_domain("core", rollback=True)
    try:
        with use_bound_connection(core):
            repo = CalculsRepository()
            _affaire_id, demande_id = _seed(core, affaire_ref="2026-RA-ZZDA", demande_ref="2026-SP-ZZDD")
            created = repo.create(CalculationCreateSchema(
                type_calcul="alize",
                nom_calcul="à supprimer",
                demande_id=demande_id,
            ))
            core.execute(
                "INSERT INTO avis_templates (code, label) VALUES ('AV-ZZTEST', 'Avis test')"
            )
            template_id = int(core.execute("SELECT lastval()").fetchone()[0])
            core.execute(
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
            assert repo.delete(created.id) is True
            assert repo.get(created.id) is None
            assert repo.delete(created.id) is False
            row = core.execute(
                "SELECT linked_calcul_ids_json, contents_json FROM avis_instances WHERE reference = 'AV-1'"
            ).fetchone()
            assert json.loads(row["linked_calcul_ids_json"]) == [999]
            contents = json.loads(row["contents_json"])
            assert contents["section"]["fiches"]["content"]["calcul_ids"] == [7]
            node = {"calcul_ids": ["12", 12]}
            assert _strip_calcul_id(node, 12) is True
            assert node["calcul_ids"] == []
    finally:
        core.close()

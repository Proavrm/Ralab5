"""Competências, segurança restante, demandes legado e referenciais.

As escritas ficam numa transação revertida. As sequências avançadas são
repostas, porque o PostgreSQL não as reverte.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import date
from pathlib import Path

import psycopg
import pytest
from psycopg.errors import NotNullViolation

from app.core.domain_connection import DatabaseIntegrityError, open_domain, translate_sql, use_bound_connection
from app.core.postgres_engine import get_engine
from app.models.demande import DemandeRecord
from app.repositories.competency_repository import CompetencyRepository
from app.repositories.demandes_repository import DemandesRepository
from app.repositories.dst_repository import DstRepository
from app.repositories.reference_affaires_repository import ReferenceAffairesRepository
from app.repositories.reference_etudes_repository import ReferenceEtudesRepository
from app.repositories.security_repository import SecurityRepository
from app.services.reference_sources_service import ReferenceSourcesService
from app.services.source_prefill_service import SourcePrefillService

BACKEND = Path(__file__).resolve().parents[1]
SCHEMAS = ["core", "qsse", "security", "reference"]


def _reset_engine() -> None:
    try:
        get_engine("test").dispose()
    except Exception:
        pass
    get_engine.cache_clear()


def _postgres(monkeypatch):
    from tests.postgres_isolation import activate_disposable_postgres

    activate_disposable_postgres(monkeypatch)
    _reset_engine()


def _url() -> str:
    return os.environ["RALAB_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)


def _sequences() -> dict[tuple[str, str], int | None]:
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        rows = connection.execute(
            """
            SELECT schemaname, sequencename, last_value
            FROM pg_sequences
            WHERE schemaname = ANY(%s)
            """,
            (SCHEMAS,),
        )
        return {(schema, name): value for schema, name, value in rows}


def _restore_sequences(before: dict[tuple[str, str], int | None]) -> None:
    with psycopg.connect(_url()) as connection:
        for (schema, name), value in before.items():
            if value is None:
                continue
            current = connection.execute(
                """
                SELECT last_value
                FROM pg_sequences
                WHERE schemaname = %s AND sequencename = %s
                """,
                (schema, name),
            ).fetchone()
            if current and current[0] != value:
                connection.execute("SELECT setval(%s::regclass, %s, true)", (f"{schema}.{name}", int(value)))
        connection.commit()


def _counts() -> dict[str, int]:
    queries = {
        "users": "SELECT COUNT(*) FROM security.users",
        "permissions": "SELECT COUNT(*) FROM security.permissions",
        "role_permissions": "SELECT COUNT(*) FROM security.role_permissions",
        "overrides": "SELECT COUNT(*) FROM security.user_authorization_overrides",
        "grants": "SELECT COUNT(*) FROM security.post_authorization_grants",
        "catalog": "SELECT COUNT(*) FROM security.competency_catalog",
        "assessments": "SELECT COUNT(*) FROM security.user_competency_assessments",
        "levels": "SELECT COUNT(*) FROM security.competency_levels",
        "demandes": "SELECT COUNT(*) FROM reference.demandes",
        "affaires": "SELECT COUNT(*) FROM reference.affaires",
        "etudes": "SELECT COUNT(*) FROM reference.etudes",
        "dst": "SELECT COUNT(*) FROM reference.dst",
        "sync": "SELECT COUNT(*) FROM reference.reference_sync_state",
        "orphan_templates": """
            SELECT COUNT(*)
            FROM core.qualite_metrology_check_item AS item
            LEFT JOIN core.qualite_metrology_check_template AS template
              ON template.id = item.template_id
            WHERE template.id IS NULL
        """,
        "orphan_documents": """
            SELECT COUNT(*)
            FROM core.qualite_norme_document_familles AS link
            LEFT JOIN core.qualite_norme_documents AS document
              ON document.id = link.document_id
            WHERE document.id IS NULL
        """,
    }
    with psycopg.connect(_url()) as connection:
        connection.execute("SET default_transaction_read_only = on")
        return {name: int(connection.execute(sql).fetchone()[0]) for name, sql in queries.items()}


def test_like_stays_unchanged_and_null_errors_remain_visible(monkeypatch):
    translated, _ = translate_sql("SELECT reference FROM demandes WHERE reference LIKE ?")
    assert "LIKE" in translated
    assert "ILIKE" not in translated
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("base de testes PostgreSQL não configurada")
    _postgres(monkeypatch)
    with open_domain("security", rollback=True) as connection:
        connection.execute("CREATE TABLE zz_sql_semantic (id integer PRIMARY KEY, name text NOT NULL UNIQUE)")
        connection.execute("INSERT INTO zz_sql_semantic (id, name) VALUES (1, 'A')")
        connection.execute("INSERT OR IGNORE INTO zz_sql_semantic (id, name) VALUES (1, 'B')")
        kept = connection.execute("SELECT name FROM zz_sql_semantic").fetchall()
        assert [row["name"] for row in kept] == ["A"]
        with pytest.raises((NotNullViolation, DatabaseIntegrityError)):
            connection.execute("INSERT OR IGNORE INTO zz_sql_semantic (id, name) VALUES (2, NULL)")


def test_competency_security_demandes_and_references_round_trip(monkeypatch):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("base de testes PostgreSQL não configurada")
    _postgres(monkeypatch)
    before = _counts()
    sequences = _sequences()
    try:
        competency = CompetencyRepository()
        security = SecurityRepository()
        catalog_ids = {row["competency_id"] for row in competency.list_catalog(include_inactive=True)}
        level_codes = {row["level_code"] for row in competency.list_levels()}
        emails = {row["email"] for row in security.list_all_users()}
        permission_codes = {row["permission_code"] for row in security.list_permissions()}
        demandes = DemandesRepository()
        demande_ids = {row.uid for row in demandes.all()}
        affaire_ids = {row["id"] for row in ReferenceAffairesRepository().all(limit=5000)}
        etude_ids = {row["row_id"] for row in ReferenceEtudesRepository().list_rows(limit=5000)}
        dst = DstRepository()
        dst_count = dst.count()
        sync_affaires = ReferenceSourcesService()._get_sync_state("affaires")
        sync_etudes = ReferenceSourcesService()._get_sync_state("etudes")
        prefill = SourcePrefillService()
        numeric_affaire = next((value for value in affaire_ids if str(value).isdigit()), None)
        etude_id = next(iter(etude_ids))
        prefill_etude = prefill._get_etude_by_id(etude_id)
        prefill_affaire = prefill._get_affaire_nge_by_id(int(numeric_affaire)) if numeric_affaire else None

        from tests.postgres_isolation import sqlite_copy_dir

        copy = sqlite_copy_dir()

        def _sqlite_values(name: str, sql: str):
            connection = sqlite3.connect(f"file:{(copy / name).as_posix()}?mode=ro", uri=True)
            try:
                return {row[0] for row in connection.execute(sql)}
            finally:
                connection.close()

        def _sqlite_one(name: str, sql: str, params=()):
            connection = sqlite3.connect(f"file:{(copy / name).as_posix()}?mode=ro", uri=True)
            try:
                return connection.execute(sql, params).fetchone()
            finally:
                connection.close()

        assert catalog_ids == _sqlite_values("security.db", "SELECT competency_id FROM competency_catalog")
        assert level_codes == _sqlite_values("security.db", "SELECT level_code FROM competency_levels")
        assert emails == _sqlite_values("security.db", "SELECT email FROM users")
        assert permission_codes == _sqlite_values("security.db", "SELECT permission_code FROM permissions")
        assert demande_ids == _sqlite_values("demandes.db", "SELECT id FROM demandes")
        assert affaire_ids == _sqlite_values("affaires.db", "SELECT id FROM affaires")
        assert etude_ids == _sqlite_values("etudes.db", "SELECT id FROM etudes")
        assert dst_count == int(_sqlite_one("dst.db", "SELECT COUNT(*) FROM dst")[0])
        sqlite_sync_affaires = _sqlite_one(
            "reference_sync.db",
            "SELECT file_hash FROM reference_sync_state WHERE source_type = ?",
            ("affaires",),
        )
        sqlite_sync_etudes = _sqlite_one(
            "reference_sync.db",
            "SELECT last_row_count FROM reference_sync_state WHERE source_type = ?",
            ("etudes",),
        )
        assert sync_affaires["file_hash"] == sqlite_sync_affaires[0]
        assert sync_etudes["last_row_count"] == sqlite_sync_etudes[0]
        sqlite_etude = _sqlite_one("etudes.db", "SELECT \"nAffaire\" FROM etudes WHERE id = ?", (etude_id,))
        assert prefill_etude["nAffaire"] == sqlite_etude[0]
        if numeric_affaire:
            sqlite_affaire = _sqlite_one(
                "affaires.db",
                'SELECT "n°affaire" FROM affaires WHERE id = ?',
                (int(numeric_affaire),),
            )
            assert prefill_affaire["n°affaire"] == sqlite_affaire[0]

        _reset_engine()
        with pytest.raises(FileNotFoundError, match="Aucun fichier"):
            ReferenceSourcesService().apply_update("affaires", source_path=BACKEND / "missing-reference-14c.xlsx")

        sample = security.get_user_by_email(next(iter(emails)))
        role_code = sample["role_code"]
        original_permissions = security.get_permissions_for_role(role_code)
        dst_row = dst.fetch_all(limit=1)[0]
        dst_column = "Cadre de la demande"
        original_dst = dst_row.data[dst_column]
        with open_domain("security", rollback=True) as connection:
            with use_bound_connection(connection):
                security.upsert_user("zz-beta@nge.fr", "Beta PostgreSQL", role_code, sample["service_code"], True)
                security.set_user_active("zz-beta@nge.fr", False)
                inactive = security.get_user_by_email("zz-beta@nge.fr")
                assert inactive["is_active"] == 0
                security.upsert_permission("zz.beta", "Permission temporaire")
                security.replace_role_permissions(role_code, ["zz.beta"])
                assert security.get_permissions_for_role(role_code) == ["zz.beta"]
                security.replace_user_authorization_overrides("zz-beta@nge.fr", [("qualite", "voir", False)])
                overrides = security.list_user_authorization_overrides("zz-beta@nge.fr")
                assert [(row["module_code"], row["action_code"], row["allowed"]) for row in overrides] == [("qualite", "voir", 0)]
                security.clear_user_presence("zz-beta@nge.fr")
                grant_count = connection.execute("SELECT COUNT(*) FROM post_authorization_grants").fetchone()[0]
                security.clear_post_authorizations()
                assert connection.execute("SELECT COUNT(*) FROM post_authorization_grants").fetchone()[0] == 0
                connection.execute("SELECT 1")
                assert grant_count >= 0

                created_id = competency.upsert_catalog_entry(
                    source_key="zz-beta-competency",
                    domain="Beta",
                    context_type="test",
                    label="Competence temporaire",
                )
                competency.update_rst_code(created_id, "zz")
                updated = competency.get_competency(created_id)
                assert updated["rst_code"] == "ZZ"
                assessment_id = competency.create_assessment(
                    user_email="zz-beta@nge.fr",
                    competency_id=created_id,
                    level_code="N1",
                    assessed_at="2026-11-11T00:00:00+00:00",
                    notes="beta-pg-test",
                )
                current = competency.list_user_current_assessments("zz-beta@nge.fr")
                assert assessment_id in {row["assessment_id"] for row in current}
                assert competency.delete_assessment("zz-beta@nge.fr", assessment_id) is True
                deactivated = competency.deactivate_missing_catalog_entries({"zz-beta-competency"})
                assert deactivated >= 1
                assert competency.get_competency(created_id)["is_active"] == 1
                assert competency.get_competency(next(iter(catalog_ids)))["is_active"] == 0

        with open_domain("reference", rollback=True) as connection:
            with use_bound_connection(connection):
                record = demandes.add(
                    DemandeRecord(
                        uid=0,
                        reference_base="ZZ-BETA",
                        reference="ZZ-BETA",
                        affaire="",
                        titre="Temporaire",
                        client="",
                        chantier="",
                        numero_dst="",
                        nature="",
                        statut="À qualifier",
                        demandeur="",
                        service="",
                        laboratoire="",
                        date_demande=date(2026, 11, 11),
                        echeance=None,
                        priorite="Normale",
                        description="",
                        observations="",
                    )
                )
                assert record.reference_base == "ZZ-BETA"
                assert record.uid > 0
                changed = demandes.update(record.uid, {"titre": "Temporaire modifié"})
                assert changed.titre == "Temporaire modifié"
                assert demandes.delete(record.uid) is True
                assert demandes.get_by_uid(record.uid) is None

                service = ReferenceSourcesService()
                service._upsert_sync_state(
                    source_type="zz-beta",
                    file_path="zz-beta",
                    file_mtime=None,
                    file_hash="zz",
                    last_import_status="test",
                    last_message="beta-pg-test",
                    last_row_count=0,
                    last_sheet_count=0,
                    ignored_sheet_names=[],
                    backup_path="",
                )
                assert service._get_sync_state("zz-beta")["last_message"] == "beta-pg-test"
                connection.execute("DELETE FROM reference_sync_state WHERE source_type = ?", ("zz-beta",))
                assert service._get_sync_state("zz-beta") is None

                connection.execute("INSERT INTO affaires (id) VALUES (?)", ("zz-beta",))
                connection.execute('UPDATE affaires SET "libellé" = ? WHERE id = ?', ("beta-pg-test", "zz-beta"))
                assert connection.execute('SELECT "libellé" FROM affaires WHERE id = ?', ("zz-beta",)).fetchone()[0] == "beta-pg-test"
                connection.execute("DELETE FROM affaires WHERE id = ?", ("zz-beta",))

                connection.execute('INSERT INTO etudes (id, "nAffaire") VALUES (?, ?)', (-1, "ZZ-BETA"))
                connection.execute('UPDATE etudes SET "nomAffaire" = ? WHERE id = ?', ("beta-pg-test", -1))
                assert connection.execute('SELECT "nomAffaire" FROM etudes WHERE id = ?', (-1,)).fetchone()[0] == "beta-pg-test"
                connection.execute("DELETE FROM etudes WHERE id = ?", (-1,))

                changed_dst = dst.update_by_id(dst_row.row_id, {dst_column: "beta-pg-test"})
                assert changed_dst.data[dst_column] == "beta-pg-test"

        assert dst.get_by_id(dst_row.row_id).data[dst_column] == original_dst
        assert security.get_permissions_for_role(role_code) == original_permissions
        assert security.get_user_by_email("zz-beta@nge.fr") is None
        assert before == _counts()
    finally:
        _restore_sequences(sequences)
        assert _sequences() == sequences

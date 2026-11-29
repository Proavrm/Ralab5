"""Migration 0005 sur une copie de ralab5_beta. N'écrit jamais dans la base locale de travail."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import psycopg
import pytest

BACKEND = Path(__file__).resolve().parents[1]
SOURCE_DATABASE = "ralab5_beta"
TARGET_DATABASE = "ralab5_beta_tmp_qsse0005"
BUSINESS_TABLES = (
    "qsse_records",
    "qsse_documents",
    "qsse_rex_drafts",
    "qsse_import_runs",
    "qsse_meetings",
    "qsse_analysis_documents",
)


def _env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (BACKEND / ".env.postgres").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _connect(values: dict[str, str], database: str):
    if database == SOURCE_DATABASE:
        user = values["POSTGRES_USER"]
        password = values["POSTGRES_PASSWORD"]
    else:
        user = values["POSTGRES_SUPERUSER"]
        password = values["POSTGRES_SUPER_PASSWORD"]
    return psycopg.connect(
        host=values["POSTGRES_HOST"],
        port=int(values["POSTGRES_PORT"]),
        user=user,
        password=password,
        dbname=database,
        autocommit=True,
    )


def _snapshot(connection) -> dict[str, object]:
    current = connection.execute("SELECT current_database()").fetchone()[0]
    if current == SOURCE_DATABASE:
        raise RuntimeError("Instantané refusé sur la base de travail.")
    snapshot: dict[str, object] = {"database": current}
    for table in BUSINESS_TABLES:
        snapshot[f"{table}_count"] = connection.execute(f"SELECT count(*) FROM qsse.{table}").fetchone()[0]
    snapshot["records_digest"] = connection.execute(
        """
        SELECT md5(coalesce(string_agg(row_md5, '' ORDER BY id), ''))
        FROM (
            SELECT id, md5(concat_ws('|',
                id::text, source_file, source_year::text, source_mode, sheet_name, sheet_kind,
                row_index::text, register_code, record_kind, agency, entity, person, site, theme,
                title, description, cause, treatment, corrective_action, action_label, pilot,
                status, severity, date_event, date_closed, date_saisie, amount_text,
                amount_value::text, document_reference, metrics_json, raw_json, row_hash,
                imported_at, updated_at
            )) AS row_md5
            FROM qsse.qsse_records
        ) rows
        """
    ).fetchone()[0]
    snapshot["documents_digest"] = connection.execute(
        """
        SELECT md5(coalesce(string_agg(row_md5, '' ORDER BY id), ''))
        FROM (
            SELECT id, md5(concat_ws('|',
                id::text, qsse_record_id::text, stored_name, original_name, content_type,
                file_size::text, created_at, updated_at
            )) AS row_md5
            FROM qsse.qsse_documents
        ) rows
        """
    ).fetchone()[0]
    snapshot["drafts_digest"] = connection.execute(
        """
        SELECT md5(coalesce(string_agg(row_md5, '' ORDER BY id), ''))
        FROM (
            SELECT id, md5(concat_ws('|',
                id::text, qsse_record_id::text, provider, prompt_version, status,
                confidence_score::text, source_payload_json, draft_json, generated_at,
                reviewed_at, approved_at, created_at, updated_at
            )) AS row_md5
            FROM qsse.qsse_rex_drafts
        ) rows
        """
    ).fetchone()[0]
    return snapshot


def _checked_database(database: str) -> str:
    if (
        not database.startswith("ralab5_beta_tmp_")
        or database in {"ralab5_beta", "ralab5_beta_test", "postgres"}
        or any(character not in "abcdefghijklmnopqrstuvwxyz0123456789_" for character in database)
    ):
        raise RuntimeError(database)
    return database


def _recreate_target(values: dict[str, str], database: str = TARGET_DATABASE) -> None:
    database = _checked_database(database)
    with _connect(values, "postgres") as connection:
        if connection.execute("SELECT current_database()").fetchone()[0] != "postgres":
            raise RuntimeError("Connexion de maintenance inattendue.")
        connection.execute(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = %s AND pid <> pg_backend_pid()
            """,
            (database,),
        )
        connection.execute(f'DROP DATABASE IF EXISTS "{database}"')
        connection.execute(
            f'CREATE DATABASE "{database}" OWNER {values["POSTGRES_USER"]}'
        )


def _restore_source(values: dict[str, str], dump_path: Path, database: str = TARGET_DATABASE) -> None:
    database = _checked_database(database)
    env = os.environ.copy()
    env["PGPASSWORD"] = values["POSTGRES_SUPER_PASSWORD"]
    binary = Path(values["POSTGRES_BIN"])
    dump = subprocess.run(
        [
            str(binary / "pg_dump.exe"),
            "-h", values["POSTGRES_HOST"],
            "-p", values["POSTGRES_PORT"],
            "-U", values["POSTGRES_SUPERUSER"],
            "-d", SOURCE_DATABASE,
            "-Fc",
            "-f", str(dump_path),
        ],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if dump.returncode != 0:
        raise RuntimeError((dump.stderr or "")[-2000:])
    restore = subprocess.run(
        [
            str(binary / "pg_restore.exe"),
            "-h", values["POSTGRES_HOST"],
            "-p", values["POSTGRES_PORT"],
            "-U", values["POSTGRES_SUPERUSER"],
            "-d", database,
            str(dump_path),
        ],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if restore.returncode != 0 and "FATAL" in (restore.stderr or ""):
        raise RuntimeError((restore.stderr or "")[-2000:])
    with _connect(values, database) as connection:
        restored = connection.execute("SELECT count(*) FROM qsse.qsse_records").fetchone()[0]
    if restored == 0:
        raise RuntimeError((restore.stderr or "Restauration vide")[-2000:])


def _alembic(values: dict[str, str], command: str, revision: str, database: str = TARGET_DATABASE) -> None:
    database = _checked_database(database)
    env = os.environ.copy()
    env["RALAB_DATABASE_URL"] = (
        "postgresql+psycopg://"
        f'{values["POSTGRES_USER"]}:{values["POSTGRES_PASSWORD"]}'
        f'@{values["POSTGRES_HOST"]}:{values["POSTGRES_PORT"]}/{database}'
    )
    if not env["RALAB_DATABASE_URL"].endswith("/" + database):
        raise RuntimeError("Alembic n'est pas pointé vers la copie jetable.")
    completed = subprocess.run(
        [str(BACKEND / ".venv" / "Scripts" / "alembic.exe"), command, revision],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(((completed.stdout or "") + (completed.stderr or ""))[-4000:])


def _source_guard(values: dict[str, str]) -> tuple[str, int]:
    with _connect(values, SOURCE_DATABASE) as connection:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        count = connection.execute("SELECT count(*) FROM qsse.qsse_records").fetchone()[0]
    return str(version), int(count)


@pytest.fixture(scope="module")
def migrated_copy(tmp_path_factory):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("PostgreSQL local non configuré")
    values = _env()
    before_version, before_count = _source_guard(values)
    _recreate_target(values)
    dump_path = tmp_path_factory.mktemp("qsse0005") / "beta.dump"
    try:
        _restore_source(values, dump_path)
        _alembic(values, "downgrade", "0004_equipment_life")
        with _connect(values, TARGET_DATABASE) as connection:
            before = _snapshot(connection)
        _alembic(values, "upgrade", "0005_qsse_fnc_identity")
        with _connect(values, TARGET_DATABASE) as connection:
            after = _snapshot(connection)
        yield values, before, after
    finally:
        after_version, after_count = _source_guard(values)
        if after_version != before_version or after_count != before_count:
            raise RuntimeError("La base de travail a changé pendant le test de migration.")
        with _connect(values, "postgres") as connection:
            connection.execute(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = %s AND pid <> pg_backend_pid()
                """,
                (TARGET_DATABASE,),
            )
            connection.execute(f'DROP DATABASE IF EXISTS "{TARGET_DATABASE}"')


def test_migration_keeps_existing_qsse_rows(migrated_copy):
    _values, before, after = migrated_copy
    assert before["database"] == TARGET_DATABASE
    assert int(before["qsse_records_count"]) > 0
    for table in BUSINESS_TABLES:
        assert after[f"{table}_count"] == before[f"{table}_count"]
    assert after["records_digest"] == before["records_digest"]
    assert after["documents_digest"] == before["documents_digest"]
    assert after["drafts_digest"] == before["drafts_digest"]


def test_new_structure_does_not_claim_unique_business_keys(migrated_copy):
    values, _before, _after = migrated_copy
    with _connect(values, TARGET_DATABASE) as connection:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        unique_business = connection.execute(
            """
            SELECT indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = 'qsse'
              AND indexdef ILIKE '%%unique%%'
              AND (
                    indexdef ILIKE '%%reference_norm%%'
                    OR indexdef ILIKE '%%content_fingerprint%%'
              )
            """
        ).fetchall()
        candidate_indexes = connection.execute(
            """
            SELECT indexname
            FROM pg_indexes
            WHERE schemaname = 'qsse'
              AND indexname IN (
                    'idx_qsse_fnc_identity_reference',
                    'idx_qsse_fnc_identity_fingerprint'
              )
            ORDER BY indexname
            """
        ).fetchall()
        document_delete = connection.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conname = 'fk_qsse_documents_0'
              AND connamespace = 'qsse'::regnamespace
            """
        ).fetchone()[0]
        draft_delete = connection.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conname = 'fk_qsse_rex_drafts_0'
              AND connamespace = 'qsse'::regnamespace
            """
        ).fetchone()[0]
        identities = connection.execute("SELECT count(*) FROM qsse.qsse_fnc_identity").fetchone()[0]
        overrides = connection.execute("SELECT count(*) FROM qsse.qsse_field_override").fetchone()[0]
        linked = connection.execute(
            "SELECT count(*) FROM qsse.qsse_records WHERE identity_id IS NOT NULL"
        ).fetchone()[0]
        divergent = connection.execute(
            """
            SELECT count(*)
            FROM qsse.qsse_record_effective
            WHERE effective_date_event IS DISTINCT FROM date_event
               OR effective_date_saisie IS DISTINCT FROM date_saisie
               OR effective_date_closed IS DISTINCT FROM date_closed
               OR effective_title IS DISTINCT FROM title
               OR effective_cause IS DISTINCT FROM cause
               OR effective_treatment IS DISTINCT FROM treatment
               OR effective_status IS DISTINCT FROM status
               OR effective_severity IS DISTINCT FROM severity
               OR effective_agency IS DISTINCT FROM agency
               OR effective_site IS DISTINCT FROM site
               OR effective_document_reference IS DISTINCT FROM document_reference
               OR effective_amount_value IS DISTINCT FROM amount_value
            """
        ).fetchone()[0]
    assert version == "0005_qsse_fnc_identity"
    assert unique_business == []
    assert [row[0] for row in candidate_indexes] == [
        "idx_qsse_fnc_identity_fingerprint",
        "idx_qsse_fnc_identity_reference",
    ]
    assert "ON DELETE RESTRICT" in document_delete
    assert "ON DELETE RESTRICT" in draft_delete
    assert identities == 0
    assert overrides == 0
    assert linked == 0
    assert divergent == 0


def test_downgrade_stops_when_an_identity_exists(migrated_copy):
    values, _before, _after = migrated_copy
    with _connect(values, TARGET_DATABASE) as connection:
        connection.execute(
            """
            INSERT INTO qsse.qsse_fnc_identity (register_code, link_status)
            VALUES ('FNC', 'needs_review')
            """
        )
    with pytest.raises(RuntimeError, match="Downgrade 0005 refusé"):
        _alembic(values, "downgrade", "0004_equipment_life")
    with _connect(values, TARGET_DATABASE) as connection:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        remaining = connection.execute("SELECT count(*) FROM qsse.qsse_fnc_identity").fetchone()[0]
        connection.execute("DELETE FROM qsse.qsse_fnc_identity")
    assert version == "0005_qsse_fnc_identity"
    assert remaining == 1


def test_downgrade_restores_cascade_without_losing_rows(migrated_copy):
    values, before, _after = migrated_copy
    _alembic(values, "downgrade", "0004_equipment_life")
    with _connect(values, TARGET_DATABASE) as connection:
        restored = _snapshot(connection)
        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        document_delete = connection.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conname = 'fk_qsse_documents_0'
              AND connamespace = 'qsse'::regnamespace
            """
        ).fetchone()[0]
        identity_table = connection.execute("SELECT to_regclass('qsse.qsse_fnc_identity')").fetchone()[0]
    assert version == "0004_equipment_life"
    assert "ON DELETE CASCADE" in document_delete
    assert identity_table is None
    for table in BUSINESS_TABLES:
        assert restored[f"{table}_count"] == before[f"{table}_count"]
    assert restored["records_digest"] == before["records_digest"]
    assert restored["documents_digest"] == before["documents_digest"]
    assert restored["drafts_digest"] == before["drafts_digest"]
    _alembic(values, "upgrade", "0005_qsse_fnc_identity")

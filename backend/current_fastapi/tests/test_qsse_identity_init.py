"""Initialise les identités QSSE sur une copie et vérifie la lecture effective.

N'écrit jamais dans ralab5_beta. Ne lance pas l'import sur les données existantes.
"""
from __future__ import annotations

import asyncio
import io
import os
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile
from openpyxl import Workbook

from app.services.qsse_identity_service import initialize_existing_identities, propose_import_match
from app.services.qsse_import_service import QsseImportService, WorkbookSource
from tests.test_qsse_identity_migration import (
    _alembic,
    _connect,
    _env,
    _recreate_target,
    _restore_source,
    _snapshot,
    _source_guard,
    BACKEND,
    SOURCE_DATABASE,
)

TARGET_DATABASE = "ralab5_beta_tmp_qsse_init"
CORRECTED_DATE = "2098-02-15"


def _statuses(connection) -> list[tuple[str, int]]:
    return [
        (str(row[0]), int(row[1]))
        for row in connection.execute(
            """
            SELECT status, count(*)
            FROM qsse.qsse_rex_drafts
            GROUP BY status
            ORDER BY status
            """
        ).fetchall()
    ]


def _app_url(values: dict[str, str]) -> str:
    return (
        "postgresql+psycopg://"
        f'{values["POSTGRES_USER"]}:{values["POSTGRES_PASSWORD"]}'
        f'@{values["POSTGRES_HOST"]}:{values["POSTGRES_PORT"]}/{TARGET_DATABASE}'
    )


@pytest.fixture(scope="module")
def initialized_copy(tmp_path_factory):
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("PostgreSQL local non configuré")
    values = _env()
    before_version, before_count = _source_guard(values)
    _recreate_target(values, TARGET_DATABASE)
    dump_path = tmp_path_factory.mktemp("qsse-init") / "beta.dump"
    previous = {
        key: os.environ.get(key)
        for key in (
            "RALAB_DB_ENGINE",
            "RALAB_DB_PURPOSE",
            "RALAB_TEST_DATABASE_URL",
            "RALAB_ALLOW_DEV_DATABASE",
            "RALAB_ALLOW_PERSISTENT_TEST_DATABASE",
        )
    }
    from app.core.database import connect_qsse_db
    from app.core.postgres_engine import get_engine

    try:
        _restore_source(values, dump_path, TARGET_DATABASE)
        _alembic(values, "downgrade", "0004_equipment_life", TARGET_DATABASE)
        _alembic(values, "upgrade", "0005_qsse_fnc_identity", TARGET_DATABASE)
        with _connect(values, TARGET_DATABASE) as connection:
            before = _snapshot(connection)
            statuses_before = _statuses(connection)
        os.environ["RALAB_DB_ENGINE"] = "postgres"
        os.environ["RALAB_DB_PURPOSE"] = "test"
        os.environ["RALAB_TEST_DATABASE_URL"] = _app_url(values)
        os.environ.pop("RALAB_ALLOW_DEV_DATABASE", None)
        os.environ.pop("RALAB_ALLOW_PERSISTENT_TEST_DATABASE", None)
        get_engine.cache_clear()
        with connect_qsse_db() as conn:
            opened = str(conn.execute("SELECT current_database()").fetchone()[0])
            if opened != TARGET_DATABASE:
                raise RuntimeError(f"La connexion applicative a ouvert {opened}.")
            summary = initialize_existing_identities(conn)
        with _connect(values, TARGET_DATABASE) as connection:
            after = _snapshot(connection)
            statuses_after = _statuses(connection)
        yield values, before, after, summary, statuses_before, statuses_after
    finally:
        try:
            get_engine("test").dispose()
        except Exception:
            pass
        get_engine.cache_clear()
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        after_version, after_count = _source_guard(values)
        if after_version != before_version or after_count != before_count:
            raise RuntimeError("La base de travail a changé pendant l'initialisation.")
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


def test_initialization_refuses_the_work_database():
    if not (BACKEND / ".env.postgres").exists():
        pytest.skip("PostgreSQL local non configuré")
    values = _env()
    before = _source_guard(values)
    with _connect(values, SOURCE_DATABASE) as connection:
        connection.execute("SET default_transaction_read_only = on")
        with pytest.raises(RuntimeError, match="Initialisation refusée"):
            initialize_existing_identities(connection)
    assert _source_guard(values) == before


def test_existing_events_receive_one_identity_and_effective_reads(initialized_copy, tmp_path: Path):
    values, before, after, summary, statuses_before, statuses_after = initialized_copy
    assert summary["database"] == TARGET_DATABASE
    assert summary["events"] == 2572
    assert summary["identities_created"] == 2572
    assert summary["records_linked"] == 2572
    assert summary["documents_linked"] == 1
    assert summary["drafts_linked"] == 168
    assert summary["indicator_identities"] == 0
    assert before["qsse_records_count"] == 3435
    assert after["qsse_documents_count"] == 1
    assert after["qsse_rex_drafts_count"] == 168
    for table in (
        "qsse_records",
        "qsse_documents",
        "qsse_rex_drafts",
        "qsse_import_runs",
        "qsse_meetings",
        "qsse_analysis_documents",
    ):
        assert after[f"{table}_count"] == before[f"{table}_count"]
    assert after["records_digest"] == before["records_digest"]
    assert after["documents_digest"] == before["documents_digest"]
    assert after["drafts_digest"] == before["drafts_digest"]
    assert statuses_after == statuses_before
    assert statuses_after == [("draft", 15), ("reviewed", 153)]

    from app.core.database import connect_qsse_db

    with connect_qsse_db() as conn:
        second = initialize_existing_identities(conn)
    assert second["identities_created"] == 0
    assert second["records_linked"] == 0
    assert second["documents_linked"] == 0
    assert second["drafts_linked"] == 0
    assert second["identities_after"] == 2572

    with connect_qsse_db() as conn:
        repeated = conn.execute(
            """
            SELECT register_code, reference_norm, count(*) AS n
            FROM qsse_fnc_identity
            WHERE reference_norm <> ''
            GROUP BY register_code, reference_norm
            HAVING count(*) > 1
            ORDER BY count(*) DESC, reference_norm
            LIMIT 1
            """
        ).fetchone()
        same_records = conn.execute(
            """
            SELECT count(*)
            FROM qsse_records
            WHERE record_kind = 'event'
              AND lower(regexp_replace(btrim(coalesce(document_reference, '')), '\\s+', ' ', 'g'))
                  = ?
              AND register_code = ?
            """,
            (repeated["reference_norm"], repeated["register_code"]),
        ).fetchone()[0]
        empty_fnc = conn.execute(
            """
            SELECT count(*)
            FROM qsse_records
            WHERE register_code = 'FNC'
              AND record_kind = 'event'
              AND btrim(coalesce(document_reference, '')) = ''
            """
        ).fetchone()[0]
        empty_identified = conn.execute(
            """
            SELECT count(*)
            FROM qsse_records r
            JOIN qsse_fnc_identity i ON i.id = r.identity_id
            WHERE r.register_code = 'FNC'
              AND r.record_kind = 'event'
              AND btrim(coalesce(r.document_reference, '')) = ''
            """
        ).fetchone()[0]
        indicator_links = conn.execute(
            """
            SELECT count(*)
            FROM qsse_records
            WHERE record_kind <> 'event' AND identity_id IS NOT NULL
            """
        ).fetchone()[0]
        distinct_keys = conn.execute(
            "SELECT count(DISTINCT stable_key) FROM qsse_fnc_identity"
        ).fetchone()[0]
        document = conn.execute(
            """
            SELECT d.id, d.qsse_record_id, d.identity_id AS document_identity,
                   d.stored_name, d.file_size, r.identity_id AS record_identity
            FROM qsse_documents d
            JOIN qsse_records r ON r.id = d.qsse_record_id
            """
        ).fetchone()
        drafts_without_identity = conn.execute(
            "SELECT count(*) FROM qsse_rex_drafts WHERE identity_id IS NULL"
        ).fetchone()[0]
        proposal = propose_import_match(
            conn,
            register_code=repeated["register_code"],
            document_reference=repeated["reference_norm"],
        )
        missing = propose_import_match(conn, register_code="FNC", document_reference="")
        identities_during_match = conn.execute("SELECT count(*) FROM qsse_fnc_identity").fetchone()[0]
        conn.execute(
            """
            UPDATE qsse_fnc_identity
            SET content_fingerprint = 'candidat-test-phase2'
            WHERE id IN (SELECT id FROM qsse_fnc_identity ORDER BY id LIMIT 1)
            """
        )
        single_fingerprint = propose_import_match(
            conn,
            register_code=conn.execute(
                """
                SELECT register_code FROM qsse_fnc_identity
                WHERE content_fingerprint = 'candidat-test-phase2'
                """
            ).fetchone()[0],
            content_fingerprint="candidat-test-phase2",
        )

    assert int(repeated["n"]) > 1
    assert int(same_records) == int(repeated["n"])
    assert int(empty_fnc) > 0
    assert int(empty_identified) == int(empty_fnc)
    assert int(indicator_links) == 0
    assert int(distinct_keys) == 2572
    assert int(document["document_identity"]) == int(document["record_identity"])
    assert int(document["file_size"] or 0) > 0
    assert str(document["stored_name"])
    assert int(drafts_without_identity) == 0
    assert proposal["decision"] == "ambiguous_reference"
    assert proposal["requires_confirmation"] is True
    assert len(proposal["identity_ids"]) == int(repeated["n"])
    assert missing["decision"] == "unmatched"
    assert missing["requires_confirmation"] is True
    assert single_fingerprint["decision"] == "fingerprint_candidate"
    assert single_fingerprint["requires_confirmation"] is True
    assert len(single_fingerprint["identity_ids"]) == 1
    assert int(identities_during_match) == 2572

    from api.qualite import (
        QsseRecordCellUpdateSchema,
        _fnc_presentation_rows,
        qsse_analysis_stats,
        qsse_records,
        qsse_refresh_live,
        QSSE_LIVE_WORKBOOK_ROOT,
    )
    from app.services.qsse_rex_draft_service import QsseRexDraftService

    with connect_qsse_db() as conn:
        chosen = conn.execute(
            """
            SELECT id, date_event, title
            FROM qsse_records
            WHERE register_code = 'FNC'
              AND record_kind = 'event'
              AND identity_id IS NOT NULL
              AND btrim(coalesce(date_event, '')) ~ '^[0-9]{4}-'
              AND substring(btrim(date_event) from 1 for 4) <> '2098'
              AND length(btrim(coalesce(title, ''))) >= 12
              AND strpos(title, '%') = 0
              AND strpos(title, '_') = 0
              AND NOT EXISTS (
                  SELECT 1 FROM qsse_rex_drafts d WHERE d.qsse_record_id = qsse_records.id
              )
              AND (
                  SELECT count(*)
                  FROM qsse_records other
                  WHERE other.record_kind = 'event'
                    AND lower(other.title) = lower(qsse_records.title)
              ) = 1
            ORDER BY id
            LIMIT 1
            """
        ).fetchone()
    assert chosen is not None
    record_id = int(chosen["id"])
    original_date = str(chosen["date_event"])
    original_year = int(original_date[:4])
    title = str(chosen["title"])
    stats_before_old = qsse_analysis_stats(year=original_year)["fnc"]["total"]
    stats_before_new = qsse_analysis_stats(year=2098)["fnc"]["total"]
    quarter_before = {
        item["quarter"]: item["total"]
        for item in qsse_analysis_stats(year=2098)["fnc"]["by_quarter"]
    }.get("2098-Q1", 0)

    from api.qualite import update_qsse_record_cell

    updated = update_qsse_record_cell(
        record_id,
        QsseRecordCellUpdateSchema(field="date_event", value=CORRECTED_DATE),
    )
    assert updated["ok"] is True

    with connect_qsse_db() as conn:
        stored = conn.execute(
            "SELECT date_event FROM qsse_records WHERE id = ?",
            (record_id,),
        ).fetchone()
        effective = conn.execute(
            "SELECT effective_date_event FROM qsse_record_effective WHERE id = ?",
            (record_id,),
        ).fetchone()
        override = conn.execute(
            """
            SELECT value_text, excel_value_at_edit
            FROM qsse_field_override o
            JOIN qsse_records r ON r.identity_id = o.identity_id
            WHERE r.id = ? AND o.field_name = 'date_event'
            """,
            (record_id,),
        ).fetchone()
        register_rows = qsse_records(
            year=None,
            include_backlog=True,
            register_code="FNC",
            search=title,
            limit=20,
        )
        presentation_new = _fnc_presentation_rows(conn, 2098)
        presentation_old = _fnc_presentation_rows(conn, original_year)
        rex_row = QsseRexDraftService()._record_row(conn, record_id)
    register_item = next(item for item in register_rows["items"] if int(item["id"]) == record_id)
    stats_after_old = qsse_analysis_stats(year=original_year)["fnc"]["total"]
    stats_new = qsse_analysis_stats(year=2098)
    quarter_after = {
        item["quarter"]: item["total"] for item in stats_new["fnc"]["by_quarter"]
    }.get("2098-Q1", 0)

    assert str(stored["date_event"]) == original_date
    assert str(effective["effective_date_event"]) == CORRECTED_DATE
    assert str(override["value_text"]) == CORRECTED_DATE
    assert str(override["excel_value_at_edit"]) == original_date
    assert str(register_item["date_event"]) == CORRECTED_DATE
    assert str(rex_row["date_event"]) == CORRECTED_DATE
    assert record_id in {int(row["id"]) for row in presentation_new}
    assert record_id not in {int(row["id"]) for row in presentation_old}
    assert stats_after_old == stats_before_old - 1
    assert stats_new["fnc"]["total"] == stats_before_new + 1
    assert quarter_after == quarter_before + 1

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Registre FNC"
    sheet["A3"] = "Evenement qui ne doit pas entrer"
    workbook_path = tmp_path / "zz-phase2-import.xlsx"
    workbook.save(workbook_path)
    with pytest.raises(RuntimeError, match="Réimport par suppression bloqué"):
        QsseImportService().import_sources(
            [WorkbookSource(path=workbook_path, source_year=2098, source_mode="live")],
            replace_existing=True,
        )
    with pytest.raises(HTTPException) as blocked:
        asyncio.run(
            qsse_refresh_live(
                file=UploadFile(file=io.BytesIO(b"ne-pas-ecrire"), filename="zz-phase2.xlsx"),
                year=2098,
                replace_existing=True,
            )
        )
    assert blocked.value.status_code == 409
    assert not (QSSE_LIVE_WORKBOOK_ROOT / "2098" / "zz-phase2.xlsx").exists()

    with _connect(values, TARGET_DATABASE) as connection:
        final = _snapshot(connection)
        final_statuses = _statuses(connection)
    assert final["records_digest"] == before["records_digest"]
    assert final["documents_digest"] == before["documents_digest"]
    assert final["drafts_digest"] == before["drafts_digest"]
    assert final["qsse_records_count"] == before["qsse_records_count"]
    assert final_statuses == statuses_before
